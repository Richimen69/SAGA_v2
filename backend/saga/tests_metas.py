# saga/tests_metas.py
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .metas_views import ESTATUS_EXCLUIDOS, MOVIMIENTOS_VENTA
from .models import (
    Estatus, MetaConversion, MetaConversionRamo, Movimiento,
    RamoFianza, TipoFianza, Tramite,
)

BASE = '/api/metas-conversion/'
PATCH_LEGACY = 'saga.metas_serializers.get_afianzadora_by_id'


class MetasConversionTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_user('admin', password='x', is_staff=True)
        cls.normal = User.objects.create_user('normal', password='x')

        # Las migraciones pueden haber sembrado catálogos: no se fuerzan IDs de
        # ramos/estatus, y los movimientos se reutilizan si ya existen.
        cls.mov, _ = Movimiento.objects.get_or_create(id=MOVIMIENTOS_VENTA[0], defaults={'nombre': 'MOV TEST VENTA'})
        cls.mov_fuera, _ = Movimiento.objects.get_or_create(id=99, defaults={'nombre': 'MOV TEST FUERA'})

        cls.estatus = Estatus.objects.create(nombre='ESTATUS TEST')
        while cls.estatus.id in ESTATUS_EXCLUIDOS:  # que no caiga en un estatus excluido
            cls.estatus = Estatus.objects.create(nombre=f'ESTATUS TEST {cls.estatus.id}')

        # claves 1, 2, 5, 6 son etiquetas de los tests (como en la imagen), no IDs reales
        cls.ramos = {n: RamoFianza.objects.create(nombre=f'TEST Ramo {n}') for n in (1, 2, 5, 6)}
        cls.tipos = {n: TipoFianza.objects.create(ramo=r, nombre=f'TEST Tipo {n}') for n, r in cls.ramos.items()}
        cls.contador = 0

    def _tramite(self, afi, ramo, prima, **extra):
        type(self).contador += 1
        datos = dict(
            folio=f'TEST-{self.contador:04d}', fecha=date(2026, 1, 10), fecha_termino=date(2026, 3, 1),
            afianzadora_id=afi, movimiento=self.mov, estatus=self.estatus,
            tipo_fianza=self.tipos[ramo] if ramo else None,
            prima_inicial=Decimal(prima), prima_futura=Decimal('0'),
        )
        datos.update(extra)
        return Tramite.objects.create(**datos)

    def _meta(self, afi, nombre, meta, ramos):
        m = MetaConversion.objects.create(
            afianzadora_id=afi, afianzadora_nombre=nombre, anio=2026, meta_conversion=Decimal(meta)
        )
        for ramo, pct in ramos:
            MetaConversionRamo.objects.create(meta=m, ramo=self.ramos[ramo], porcentaje=Decimal(pct))
        return m

    def _avance(self, **params):
        self.client.force_authenticate(self.normal)
        query = '&'.join(f'{k}={v}' for k, v in {'anio': 2026, **params}.items())
        r = self.client.get(f'{BASE}avance/?{query}')
        self.assertEqual(r.status_code, 200, r.data)
        return {a['afianzadora_id']: a for a in r.data['afianzadoras']}

    # ---------- cálculo ----------
    def test_avance_ejemplo_de_la_imagen(self):
        self._meta(1, 'Afianzadora 1', '6000000', [(1, '100'), (2, '20')])
        self._meta(2, 'Afianzadora 2', '3000000', [(5, '70'), (6, '100')])
        for afi, ramo in [(1, 1), (1, 2), (2, 5), (2, 6)]:
            self._tramite(afi, ramo, '2000')

        por_afi = self._avance()

        self.assertEqual(por_afi[1]['total_aceptado'], 2400.0)
        self.assertEqual(por_afi[2]['total_aceptado'], 3400.0)
        self.assertEqual(por_afi[1]['faltante'], 6000000 - 2400)
        self.assertEqual(por_afi[2]['faltante'], 3000000 - 3400)
        desglose = {r['ramo']: r for r in por_afi[1]['ramos']}
        self.assertEqual(desglose[self.ramos[2].id]['prima'], 2000.0)
        self.assertEqual(desglose[self.ramos[2].id]['prima_aceptada'], 400.0)

    def test_no_cuentan_tramites_fuera_de_reglas(self):
        self._meta(1, 'Afianzadora 1', '1000', [(1, '100')])
        self._tramite(1, 1, '100')                                          # cuenta
        self._tramite(1, 1, '500', movimiento=self.mov_fuera)               # movimiento fuera de lista
        self._tramite(1, 1, '500', programa_proveedores=True)               # programa proveedores
        self._tramite(1, 1, '500', fecha_termino=date(2025, 12, 31))        # otro año
        self._tramite(1, 5, '500')                                          # ramo no configurado
        self._tramite(2, 1, '500')                                          # otra afianzadora

        por_afi = self._avance()
        self.assertEqual(por_afi[1]['total_aceptado'], 100.0)

    def test_tramite_sin_tipo_fianza_se_reporta_aparte(self):
        self._meta(1, 'Afianzadora 1', '1000', [(1, '100')])
        self._tramite(1, 1, '100')
        self._tramite(1, None, '300')

        por_afi = self._avance()
        self.assertEqual(por_afi[1]['total_aceptado'], 100.0)
        self.assertEqual(por_afi[1]['prima_sin_ramo'], 300.0)

    def test_avance_filtra_por_afianzadora_y_valida_params(self):
        self._meta(1, 'A1', '1000', [(1, '100')])
        self._meta(2, 'A2', '1000', [(5, '100')])
        self.assertEqual(list(self._avance(afianzadora_id=2).keys()), [2])

        self.client.force_authenticate(self.normal)
        self.assertEqual(self.client.get(BASE + 'avance/?anio=abc').status_code, 400)
        self.assertEqual(self.client.get(BASE + 'avance/?afianzadora_id=abc').status_code, 400)

    # ---------- catálogo de afianzadoras ----------
    def test_catalogo_marca_cuales_estan_configuradas(self):
        self._meta(1, 'A1', '1000', [(1, '100'), (2, '50')])
        legacy = [
            {'id': 1, 'nombre': 'A1', 'meta_general': 5000, 'estatus': '1'},
            {'id': 2, 'nombre': 'A2', 'meta_general': None, 'estatus': '1'},
        ]
        self.client.force_authenticate(self.normal)
        with patch('saga.metas_views.get_afianzadoras', return_value=legacy):
            r = self.client.get(BASE + 'afianzadoras/?anio=2026')
        self.assertEqual(r.status_code, 200)
        a1, a2 = r.data['afianzadoras']
        self.assertTrue(a1['configurada'])
        self.assertEqual(a1['total_ramos'], 2)
        self.assertEqual(a1['meta_general'], 5000.0)
        self.assertFalse(a2['configurada'])
        self.assertEqual(a2['meta_general'], 0.0)

    def test_catalogo_devuelve_503_si_legacy_no_responde(self):
        self.client.force_authenticate(self.normal)
        with patch('saga.metas_views.get_afianzadoras', side_effect=RuntimeError('boom')):
            r = self.client.get(BASE + 'afianzadoras/')
        self.assertEqual(r.status_code, 503)

    # ---------- guardado ----------
    def _payload(self, **extra):
        data = {
            'afianzadora_id': 1, 'anio': 2026, 'meta_conversion': '6000000',
            'ramos': [{'ramo': self.ramos[1].id, 'porcentaje': '100'},
                      {'ramo': self.ramos[2].id, 'porcentaje': '20'}],
        }
        data.update(extra)
        return data

    def test_crear_meta_con_ramos(self):
        self.client.force_authenticate(self.admin)
        with patch(PATCH_LEGACY, return_value={'id': 1, 'nombre': 'Afianzadora 1', 'meta_general': 1}):
            r = self.client.post(BASE, self._payload(), format='json')
        self.assertEqual(r.status_code, 201, r.data)
        meta = MetaConversion.objects.get()
        self.assertEqual(meta.afianzadora_nombre, 'Afianzadora 1')
        self.assertEqual(meta.creado_por, 'admin')
        self.assertEqual(meta.ramos.count(), 2)

    def test_validaciones_al_crear(self):
        self.client.force_authenticate(self.admin)
        legacy_ok = {'id': 1, 'nombre': 'A1', 'meta_general': 1}
        casos = {
            'ramo repetido': self._payload(ramos=[{'ramo': self.ramos[1].id, 'porcentaje': '10'}, {'ramo': self.ramos[1].id, 'porcentaje': '20'}]),
            'porcentaje > 100': self._payload(ramos=[{'ramo': self.ramos[1].id, 'porcentaje': '150'}]),
            'porcentaje 0': self._payload(ramos=[{'ramo': self.ramos[1].id, 'porcentaje': '0'}]),
            'sin ramos': self._payload(ramos=[]),
            'meta negativa': self._payload(meta_conversion='-5'),
            'ramo inexistente': self._payload(ramos=[{'ramo': RamoFianza.objects.order_by('-id').first().id + 1000, 'porcentaje': '10'}]),
        }
        for nombre, payload in casos.items():
            with self.subTest(nombre), patch(PATCH_LEGACY, return_value=legacy_ok):
                r = self.client.post(BASE, payload, format='json')
                self.assertEqual(r.status_code, 400, r.data)
        self.assertEqual(MetaConversion.objects.count(), 0)

    def test_afianzadora_inexistente_en_legacy(self):
        self.client.force_authenticate(self.admin)
        with patch(PATCH_LEGACY, return_value=None):
            r = self.client.post(BASE, self._payload(), format='json')
        self.assertEqual(r.status_code, 400)

    def test_no_se_puede_duplicar_afianzadora_y_anio(self):
        self._meta(1, 'A1', '1000', [(1, '100')])
        self.client.force_authenticate(self.admin)
        with patch(PATCH_LEGACY, return_value={'id': 1, 'nombre': 'A1', 'meta_general': 1}):
            r = self.client.post(BASE, self._payload(), format='json')
        self.assertEqual(r.status_code, 400, r.data)

    def test_actualizar_reemplaza_ramos(self):
        meta = self._meta(1, 'A1', '1000', [(1, '100'), (2, '20')])
        self.client.force_authenticate(self.admin)
        payload = self._payload(meta_conversion='2000', ramos=[{'ramo': self.ramos[5].id, 'porcentaje': '70'}])
        r = self.client.put(f'{BASE}{meta.id}/', payload, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        meta.refresh_from_db()
        self.assertEqual(meta.meta_conversion, Decimal('2000'))
        self.assertEqual(list(meta.ramos.values_list('ramo_id', 'porcentaje')), [(self.ramos[5].id, Decimal('70'))])

    def test_no_se_puede_cambiar_afianzadora_al_actualizar(self):
        meta = self._meta(1, 'A1', '1000', [(1, '100')])
        self.client.force_authenticate(self.admin)
        r = self.client.put(f'{BASE}{meta.id}/', self._payload(afianzadora_id=2), format='json')
        self.assertEqual(r.status_code, 400)

    # ---------- permisos ----------
    def test_usuario_normal_consulta_pero_no_escribe(self):
        meta = self._meta(1, 'A1', '1000', [(1, '100')])
        self.client.force_authenticate(self.normal)
        self.assertEqual(self.client.get(BASE).status_code, 200)
        self.assertEqual(self.client.post(BASE, self._payload(), format='json').status_code, 403)
        self.assertEqual(self.client.delete(f'{BASE}{meta.id}/').status_code, 403)

    def test_sin_autenticar_no_accede(self):
        self.assertIn(self.client.get(BASE).status_code, (401, 403))