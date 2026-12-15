# saga/tests_comisiones.py
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from .comisiones import reporte_comisiones
from .metas_views import ESTATUS_EXCLUIDOS, MOVIMIENTOS_VENTA
from .models import (
    ComisionMovimiento, ComisionRamo, Estatus, GastoExpedicion, Movimiento,
    RamoFianza, TipoFianza, Tramite,
)

LIBERTY, ASERTA = 1, 2
SIN_PAGO = object()   # el reporte filtra por fecha_pago: por omisión el trámite se pagó el mismo día que terminó
PATCH_LEGACY = 'saga.comisiones_serializers.get_afianzadora_by_id'
PATCH_LISTA = 'saga.comisiones_views.get_afianzadoras'


def legacy(afi_id, nombre):
    return {'id': afi_id, 'nombre': nombre, 'meta_general': 1, 'estatus': '1'}


class ComisionesTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.staff = User.objects.create_user('staff', password='x', is_staff=True)
        cls.normal = User.objects.create_user('normal', password='x')

        cls.exp = Movimiento.objects.create(nombre='TEST EXPEDICIÓN')
        cls.renov = Movimiento.objects.create(nombre='TEST RENOVACIÓN')
        cls.cancel = Movimiento.objects.create(nombre='TEST CANCELACIÓN DE FIANZA')
        cls.venta, _ = Movimiento.objects.get_or_create(id=MOVIMIENTOS_VENTA[0], defaults={'nombre': 'MOV TEST VENTA'})
        cls.estatus = Estatus.objects.create(nombre='ESTATUS TEST')
        while cls.estatus.id in ESTATUS_EXCLUIDOS:
            cls.estatus = Estatus.objects.create(nombre=f'ESTATUS TEST {cls.estatus.id}')

        cls.admin = RamoFianza.objects.create(nombre='TEST Administrativas')
        cls.credito = RamoFianza.objects.create(nombre='TEST Crédito')
        cls.t_admin = TipoFianza.objects.create(ramo=cls.admin, nombre='TEST Obra')
        cls.t_credito = TipoFianza.objects.create(ramo=cls.credito, nombre='TEST Crédito')
        cls.n = 0

    # ---------- helpers ----------
    def tramite(self, prima, termino, pago=SIN_PAGO, mov=None, tipo=None, afi=LIBERTY, **extra):
        type(self).n += 1
        if pago is SIN_PAGO:
            pago = termino
        datos = dict(
            folio=f'TC-{self.n:04d}', fecha=termino, fecha_termino=termino, fecha_pago=pago,
            afianzadora_id=afi, afianzadora_nombre='LIBERTY' if afi == LIBERTY else 'ASERTA',
            movimiento=mov or self.exp, estatus=self.estatus,
            tipo_fianza=self.t_admin if tipo is None else tipo,
            prima_inicial=Decimal(str(prima)), prima_futura=Decimal('0'),
        )
        datos.update(extra)
        return Tramite.objects.create(**datos)

    def gasto(self, afi=LIBERTY, monto=2750, pct=50):
        return GastoExpedicion.objects.create(
            afianzadora_id=afi, afianzadora_nombre='LIBERTY' if afi == LIBERTY else 'ASERTA',
            monto=Decimal(str(monto)), porcentaje_comision=Decimal(str(pct)))

    def comision(self, ramo, movs, afi=LIBERTY):
        """movs: [(movimiento, %comisión, % pronto pago o None[, aplica gasto de expedición])]"""
        cr = ComisionRamo.objects.create(
            afianzadora_id=afi, afianzadora_nombre='LIBERTY' if afi == LIBERTY else 'ASERTA', ramo=ramo)
        for item in movs:
            mov, pct, pp = item[:3]
            aplica = item[3] if len(item) > 3 else True
            desc = item[4] if len(item) > 4 else None
            ComisionMovimiento.objects.create(
                comision_ramo=cr, movimiento=mov, porcentaje_comision=Decimal(str(pct)),
                aplica_gasto_expedicion=aplica,
                descuento_programa_proveedores=None if desc is None else Decimal(str(desc)),
                pronto_pago=pp is not None, porcentaje_pronto_pago=None if pp is None else Decimal(str(pp)))
        return cr

    def reporte(self, desde=date(2026, 1, 1), hasta=date(2026, 12, 31), afi=None, detalle=False):
        return reporte_comisiones(desde, hasta, afi, detalle)

    # ======================= REPORTE =======================
    def test_ejemplo_del_reporte(self):
        """Administrativos | Expedición | Prima 26,880 | comisión 9,408 | gastos 1,375 | PP 537.60 | total 11,320.60"""
        self.gasto(monto=2750, pct=50)
        self.comision(self.admin, [(self.exp, 35, 2)])
        self.tramite(26880, date(2026, 3, 10), pago=date(2026, 3, 15))      # pagó a los 5 días

        r = self.reporte()
        self.assertEqual(len(r['filas']), 1)
        f = r['filas'][0]
        self.assertEqual((f['ramo_nombre'], f['movimiento_nombre']), ('TEST Administrativas', 'TEST EXPEDICIÓN'))
        self.assertEqual(f['prima_total'], Decimal('26880.00'))
        self.assertEqual(f['comision'], Decimal('9408.00'))
        self.assertEqual(f['gasto_expedicion'], Decimal('1375.00'))
        self.assertEqual(f['comision_pronto_pago'], Decimal('537.60'))
        self.assertEqual(f['comision_total'], Decimal('11320.60'))
        self.assertEqual(r['totales']['comision_total'], Decimal('11320.60'))

    def test_con_el_gasto_de_2500_del_catalogo_el_gasto_de_expedicion_es_1250(self):
        self.gasto(monto=2500, pct=50)
        self.comision(self.admin, [(self.exp, 35, 2)])
        self.tramite(26880, date(2026, 3, 10), pago=date(2026, 3, 15))
        f = self.reporte()['filas'][0]
        self.assertEqual(f['gasto_expedicion'], Decimal('1250.00'))
        self.assertEqual(f['comision_total'], Decimal('11195.60'))

    def test_pronto_pago_aplica_solo_hasta_10_dias(self):
        self.comision(self.admin, [(self.exp, 0, 10)])
        termino = date(2026, 3, 10)
        self.tramite(1000, termino, pago=termino + timedelta(days=10))      # 10 días: aplica
        self.tramite(1000, termino, pago=termino + timedelta(days=11))      # 11 días: no
        self.tramite(1000, termino, pago=None)                              # sin fecha de pago: no entra al reporte
        self.tramite(1000, termino, pago=termino - timedelta(days=3))       # pagó antes de terminar: aplica
        f = self.reporte()['filas'][0]
        self.assertEqual(f['tramites'], 3)
        self.assertEqual(f['tramites_pronto_pago'], 2)
        self.assertEqual(f['comision_pronto_pago'], Decimal('200.00'))      # 2,000 × 10%

    def test_sin_pronto_pago_activo_no_se_calcula(self):
        self.comision(self.admin, [(self.exp, 35, None)])
        self.tramite(1000, date(2026, 3, 10), pago=date(2026, 3, 11))
        f = self.reporte()['filas'][0]
        self.assertEqual((f['comision_pronto_pago'], f['pronto_pago_activo'], f['tramites_pronto_pago']), (Decimal('0.00'), False, 0))

    def test_el_gasto_de_expedicion_se_cobra_por_tramite(self):
        self.gasto(monto=2500, pct=50)
        self.comision(self.admin, [(self.exp, 10, None)])
        for _ in range(3):
            self.tramite(1000, date(2026, 3, 10))
        f = self.reporte()['filas'][0]
        self.assertEqual(f['tramites'], 3)
        self.assertEqual(f['gasto_expedicion'], Decimal('3750.00'))          # 3 × 2,500 × 50%

    def test_redondeo_a_centavos_y_totales_cuadran_con_las_filas(self):
        self.gasto(monto=100, pct=33.33)
        self.comision(self.admin, [(self.exp, 33.33, None), (self.renov, 12.5, None)])
        self.tramite(100.10, date(2026, 3, 1))
        self.tramite(55.55, date(2026, 3, 2), mov=self.renov)
        r = self.reporte()
        for f in r['filas']:
            self.assertEqual(f['comision_total'], f['comision'] + f['gasto_expedicion'] + f['comision_pronto_pago'])
            self.assertEqual(f['comision'], f['comision'].quantize(Decimal('0.01')))
        self.assertEqual(r['filas'][0]['comision'], Decimal('33.36'))        # 100.10 × 33.33% = 33.363
        for campo in ('prima_total', 'comision', 'gasto_expedicion', 'comision_total'):
            self.assertEqual(r['totales'][campo], sum(f[campo] for f in r['filas']))

    def test_varios_ramos_y_movimientos_en_filas_separadas(self):
        self.comision(self.admin, [(self.exp, 35, None), (self.renov, 20, None)])
        self.comision(self.credito, [(self.exp, 10, None)])
        self.tramite(1000, date(2026, 3, 1))                                  # admin / exp
        self.tramite(2000, date(2026, 3, 2), mov=self.renov)                  # admin / renov
        self.tramite(3000, date(2026, 3, 3), tipo=self.t_credito)             # crédito / exp
        filas = {(f['ramo_nombre'], f['movimiento_nombre']): f for f in self.reporte()['filas']}
        self.assertEqual(filas[('TEST Administrativas', 'TEST EXPEDICIÓN')]['comision'], Decimal('350.00'))
        self.assertEqual(filas[('TEST Administrativas', 'TEST RENOVACIÓN')]['comision'], Decimal('400.00'))
        self.assertEqual(filas[('TEST Crédito', 'TEST EXPEDICIÓN')]['comision'], Decimal('300.00'))

    def test_filtro_por_periodo(self):
        self.comision(self.admin, [(self.exp, 10, None)])
        self.tramite(100, date(2026, 2, 28))                                  # antes
        self.tramite(200, date(2026, 3, 1))                                   # límite inicial
        self.tramite(300, date(2026, 3, 31))                                  # límite final
        self.tramite(400, date(2026, 4, 1))                                   # después
        f = self.reporte(date(2026, 3, 1), date(2026, 3, 31))['filas'][0]
        self.assertEqual((f['tramites'], f['prima_total']), (2, Decimal('500.00')))

    def test_cada_afianzadora_usa_su_propio_gasto_y_su_propia_parametrizacion(self):
        self.gasto(LIBERTY, 2500, 50)
        self.gasto(ASERTA, 1000, 20)
        self.comision(self.admin, [(self.exp, 35, None)], afi=LIBERTY)
        self.comision(self.admin, [(self.exp, 10, None)], afi=ASERTA)
        self.tramite(1000, date(2026, 3, 1), afi=LIBERTY)
        self.tramite(1000, date(2026, 3, 1), afi=ASERTA)
        todas = {f['afianzadora_id']: f for f in self.reporte()['filas']}
        self.assertEqual((todas[LIBERTY]['comision'], todas[LIBERTY]['gasto_expedicion']), (Decimal('350.00'), Decimal('1250.00')))
        self.assertEqual((todas[ASERTA]['comision'], todas[ASERTA]['gasto_expedicion']), (Decimal('100.00'), Decimal('200.00')))
        solo = self.reporte(afi=ASERTA)
        self.assertEqual([f['afianzadora_id'] for f in solo['filas']], [ASERTA])

    def test_afianzadora_sin_gasto_configurado_se_avisa(self):
        self.comision(self.admin, [(self.exp, 35, None)])
        self.tramite(1000, date(2026, 3, 1))
        r = self.reporte()
        self.assertEqual(r['filas'][0]['gasto_expedicion'], Decimal('0.00'))
        self.assertTrue(r['filas'][0]['gasto_sin_configurar'])
        self.assertEqual(r['afianzadoras_sin_gasto'], [{'id': LIBERTY, 'nombre': 'LIBERTY'}])

    def test_lo_que_no_esta_parametrizado_se_reporta_aparte(self):
        self.comision(self.admin, [(self.venta, 10, None)])
        self.tramite(1000, date(2026, 3, 1), mov=self.venta)                                   # entra
        self.tramite(200, date(2026, 3, 2), mov=self.venta, tipo=self.t_credito)               # ramo sin parametrizar
        self.tramite(300, date(2026, 3, 3), mov=self.venta, tipo=self.t_admin, afi=ASERTA)     # otra afianzadora sin parametrizar
        t_sin_tipo = self.tramite(400, date(2026, 3, 4), mov=self.venta)
        Tramite.objects.filter(pk=t_sin_tipo.pk).update(tipo_fianza=None)                       # sin tipo de fianza
        r = self.reporte()
        self.assertEqual(r['filas'][0]['prima_total'], Decimal('1000.00'))
        self.assertEqual(r['no_considerados'], {'tramites': 3, 'prima_total': 900.0})

    def test_reglas_de_venta_siguen_aplicando(self):
        self.comision(self.admin, [(self.exp, 10, None)])
        self.tramite(100, date(2026, 3, 1))                                                    # entra
        self.tramite(900, date(2026, 3, 2), programa_proveedores=True)                         # programa de proveedores
        excluido, _ = Estatus.objects.get_or_create(id=ESTATUS_EXCLUIDOS[0], defaults={'nombre': 'EXCLUIDO TEST'})
        self.tramite(900, date(2026, 3, 3), estatus=excluido)                                  # estatus excluido
        self.assertEqual(self.reporte()['filas'][0]['prima_total'], Decimal('100.00'))

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP'])
    def test_los_agentes_ignorados_no_entran_en_el_reporte(self):
        self.comision(self.admin, [(self.exp, 10, None)])
        self.tramite(100, date(2026, 3, 1), agente_nombre='RBG')
        self.tramite(900, date(2026, 3, 2), agente_nombre='RBG-PP')
        self.assertEqual(self.reporte()['filas'][0]['prima_total'], Decimal('100.00'))

    def test_sin_parametrizacion_el_reporte_sale_vacio(self):
        self.tramite(100, date(2026, 3, 1))
        r = self.reporte()
        self.assertEqual((r['filas'], r['totales']['comision_total']), ([], Decimal('0.00')))

    # ======================= GASTO DE EXPEDICIÓN: aplica o no por movimiento =======================
    def test_un_movimiento_puede_no_cobrar_gasto_de_expedicion(self):
        """Como en la hoja de cálculo: Expedición cobra $1,375 y Cancelación $0."""
        self.gasto(monto=2750, pct=50)
        self.comision(self.admin, [(self.exp, 35, None, True), (self.cancel, 5, None, False)])
        self.tramite(2400, date(2026, 3, 10), mov=self.exp)
        self.tramite(2640, date(2026, 3, 11), mov=self.cancel)
        filas = {f['movimiento_nombre']: f for f in self.reporte()['filas']}

        exp, canc = filas['TEST EXPEDICIÓN'], filas['TEST CANCELACIÓN DE FIANZA']
        self.assertEqual((exp['gasto_expedicion'], exp['aplica_gasto_expedicion']), (Decimal('1375.00'), True))
        self.assertEqual(exp['comision_total'], Decimal('2215.00'))                  # 840 + 1,375: igual que la hoja
        self.assertEqual((canc['gasto_expedicion'], canc['aplica_gasto_expedicion']), (Decimal('0.00'), False))
        self.assertEqual((canc['comision'], canc['comision_total']), (Decimal('132.00'), Decimal('132.00')))   # 2,640 × 5%

    def test_sin_gasto_en_el_catalogo_no_se_avisa_si_el_movimiento_no_lo_cobra(self):
        self.comision(self.admin, [(self.cancel, 5, None, False)])
        self.tramite(1000, date(2026, 3, 1), mov=self.cancel)
        r = self.reporte()
        self.assertFalse(r['filas'][0]['gasto_sin_configurar'])
        self.assertEqual(r['afianzadoras_sin_gasto'], [])

    def test_el_aviso_de_gasto_faltante_sigue_si_el_movimiento_si_lo_cobra(self):
        self.comision(self.admin, [(self.exp, 35, None, True), (self.cancel, 5, None, False)])
        self.tramite(1000, date(2026, 3, 1), mov=self.exp)
        self.tramite(1000, date(2026, 3, 1), mov=self.cancel)
        r = self.reporte()
        self.assertEqual({f['movimiento_nombre']: f['gasto_sin_configurar'] for f in r['filas']},
                         {'TEST EXPEDICIÓN': True, 'TEST CANCELACIÓN DE FIANZA': False})
        self.assertEqual(r['afianzadoras_sin_gasto'], [{'id': LIBERTY, 'nombre': 'LIBERTY'}])

    def test_el_interruptor_se_guarda_y_por_defecto_aplica(self):
        self.client.force_authenticate(self.staff)
        payload = self._payload(movimientos=[
            {'movimiento': self.exp.id, 'porcentaje_comision': '35'},                                        # sin indicarlo: aplica
            {'movimiento': self.cancel.id, 'porcentaje_comision': '5', 'aplica_gasto_expedicion': False},
        ])
        with patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'LIBERTY')):
            r = self.client.post(reverse('saga:comision-ramo-list'), payload, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        guardado = {m.movimiento_id: m.aplica_gasto_expedicion for m in ComisionMovimiento.objects.all()}
        self.assertEqual(guardado, {self.exp.id: True, self.cancel.id: False})
        self.assertEqual({m['movimiento']: m['aplica_gasto_expedicion'] for m in r.data['movimientos']},
                         {self.exp.id: True, self.cancel.id: False})

    # ======================= DETALLE TRÁMITE POR TRÁMITE =======================
    def test_el_detalle_lista_los_tramites_uno_por_uno(self):
        self.gasto(monto=2750, pct=50)
        self.comision(self.admin, [(self.exp, 35, 2), (self.cancel, 5, None, False)])
        t1 = self.tramite(26880, date(2026, 3, 10), pago=date(2026, 3, 15), cliente_nombre='CLIENTE UNO', numero_fianza='3661-05549-5')
        t2 = self.tramite(2400, date(2026, 3, 12), pago=date(2026, 4, 30))              # pagó tarde: sin pronto pago
        t3 = self.tramite(2640, date(2026, 3, 5), mov=self.cancel)

        detalle = self.reporte(detalle=True)['detalle']
        self.assertEqual([d['folio'] for d in detalle], [t3.folio, t1.folio, t2.folio])   # por fecha de pago

        d3, d1, d2 = detalle
        self.assertEqual((d1['cliente_nombre'], d1['ramo_nombre'], d1['tipo_fianza_nombre'], d1['movimiento_nombre']),
                         ('CLIENTE UNO', 'TEST Administrativas', 'TEST Obra', 'TEST EXPEDICIÓN'))
        self.assertEqual((d1['fecha_termino'], d1['fecha_pago']), ('2026-03-10', '2026-03-15'))
        self.assertEqual((d1['numero_fianza'], d3['numero_fianza']), ('3661-05549-5', ''))
        self.assertEqual((d1['prima_total'], d1['comision'], d1['gasto_expedicion'], d1['comision_pronto_pago'], d1['comision_total']),
                         (Decimal('26880.00'), Decimal('9408.00'), Decimal('1375.00'), Decimal('537.60'), Decimal('11320.60')))
        self.assertTrue(d1['pronto_pago'])
        self.assertEqual((d2['pronto_pago'], d2['comision_pronto_pago'], d2['comision_total']),
                         (False, Decimal('0.00'), Decimal('2215.00')))                      # 840 + 1,375
        self.assertEqual((d3['movimiento_nombre'], d3['aplica_gasto_expedicion'], d3['gasto_expedicion'], d3['comision_total']),
                         ('TEST CANCELACIÓN DE FIANZA', False, Decimal('0.00'), Decimal('132.00')))

    def test_detalle_y_resumen_siempre_cuadran_aunque_el_redondeo_por_tramite_difiera(self):
        self.comision(self.admin, [(self.exp, 10, None)])
        for _ in range(3):
            self.tramite(0.05, date(2026, 3, 1))          # 0.05 × 10% = 0.005 -> 0.01 por trámite (0.03 en total)
        r = self.reporte(detalle=True)
        self.assertEqual([d['comision'] for d in r['detalle']], [Decimal('0.01')] * 3)
        self.assertEqual(r['filas'][0]['comision'], Decimal('0.03'))
        for campo in ('prima_total', 'comision', 'gasto_expedicion', 'comision_pronto_pago', 'comision_total'):
            self.assertEqual(sum(d[campo] for d in r['detalle']), r['totales'][campo], campo)

    def test_el_detalle_suma_igual_que_el_resumen_en_un_caso_amplio(self):
        self.gasto(monto=1999.99, pct=37.5)
        self.comision(self.admin, [(self.exp, 33.33, 2.5), (self.renov, 12.5, None, False)])
        self.comision(self.credito, [(self.exp, 18.75, 1.25)])
        for i in range(25):
            self.tramite(1000 + i * 137.31, date(2026, 3, 1 + i % 28), pago=date(2026, 3, 1 + i % 28) + timedelta(days=i),
                         mov=self.exp if i % 3 else self.renov, tipo=self.t_admin if i % 2 else self.t_credito)
        r = self.reporte(detalle=True)
        self.assertEqual(len(r['detalle']), sum(f['tramites'] for f in r['filas']))
        for campo in ('prima_total', 'comision', 'gasto_expedicion', 'comision_pronto_pago', 'comision_total'):
            self.assertEqual(sum(d[campo] for d in r['detalle']), r['totales'][campo], campo)

    def test_sin_pedirlo_el_reporte_no_trae_detalle(self):
        self.comision(self.admin, [(self.exp, 10, None)])
        self.tramite(100, date(2026, 3, 1))
        self.assertNotIn('detalle', self.reporte())
        self.assertNotIn('detalle', self.reporte(detalle=False))

    def test_detalle_con_varias_afianzadoras_ordena_por_afianzadora_y_fecha(self):
        self.comision(self.admin, [(self.exp, 10, None)], afi=LIBERTY)
        self.comision(self.admin, [(self.exp, 10, None)], afi=ASERTA)
        a = self.tramite(100, date(2026, 3, 9), afi=ASERTA)
        b = self.tramite(100, date(2026, 3, 2), afi=LIBERTY)
        c = self.tramite(100, date(2026, 3, 1), afi=ASERTA)
        folios = [d['folio'] for d in self.reporte(detalle=True)['detalle']]
        self.assertEqual(folios, [c.folio, a.folio, b.folio])      # ASERTA (por fecha) y después LIBERTY

    # ======================= CATÁLOGO: GASTOS DE EXPEDICIÓN =======================
    def test_crear_gasto_de_expedicion(self):
        self.client.force_authenticate(self.staff)
        with patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'AFIANZADORA LIBERTY')):
            r = self.client.post(reverse('saga:gasto-expedicion-list'),
                                 {'afianzadora_id': LIBERTY, 'monto': '2500', 'porcentaje_comision': '50'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        g = GastoExpedicion.objects.get()
        self.assertEqual((g.afianzadora_nombre, g.monto, g.porcentaje_comision, g.creado_por),
                         ('AFIANZADORA LIBERTY', Decimal('2500'), Decimal('50'), 'staff'))

    def test_validaciones_del_gasto_de_expedicion(self):
        self.client.force_authenticate(self.staff)
        url = reverse('saga:gasto-expedicion-list')
        casos = {
            'monto negativo': {'afianzadora_id': LIBERTY, 'monto': '-1', 'porcentaje_comision': '50'},
            'porcentaje mayor a 100': {'afianzadora_id': LIBERTY, 'monto': '2500', 'porcentaje_comision': '150'},
            'sin porcentaje': {'afianzadora_id': LIBERTY, 'monto': '2500'},
        }
        for nombre, payload in casos.items():
            with self.subTest(nombre), patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'L')):
                self.assertEqual(self.client.post(url, payload, format='json').status_code, 400)
        with patch(PATCH_LEGACY, return_value=None):
            self.assertEqual(self.client.post(url, {'afianzadora_id': 99, 'monto': '1', 'porcentaje_comision': '1'}, format='json').status_code, 400)
        self.assertEqual(GastoExpedicion.objects.count(), 0)

    def test_una_afianzadora_no_puede_tener_dos_gastos(self):
        self.gasto()
        self.client.force_authenticate(self.staff)
        with patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'L')):
            r = self.client.post(reverse('saga:gasto-expedicion-list'),
                                 {'afianzadora_id': LIBERTY, 'monto': '1', 'porcentaje_comision': '1'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_editar_el_gasto_y_no_cambiar_de_afianzadora(self):
        g = self.gasto(monto=2500, pct=50)
        self.client.force_authenticate(self.staff)
        url = reverse('saga:gasto-expedicion-detail', args=[g.id])
        r = self.client.put(url, {'afianzadora_id': LIBERTY, 'monto': '3000', 'porcentaje_comision': '45'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        g.refresh_from_db()
        self.assertEqual((g.monto, g.porcentaje_comision), (Decimal('3000'), Decimal('45')))
        self.assertEqual(self.client.put(url, {'afianzadora_id': ASERTA, 'monto': '1', 'porcentaje_comision': '1'}, format='json').status_code, 400)

    def test_lista_de_afianzadoras_con_su_gasto(self):
        self.gasto(LIBERTY, 2500, 50)
        self.client.force_authenticate(self.staff)
        lista = [legacy(LIBERTY, 'LIBERTY'), legacy(ASERTA, 'ASERTA')]
        with patch(PATCH_LISTA, return_value=lista):
            r = self.client.get(reverse('saga:gasto-expedicion-afianzadoras'))
        liberty, aserta = r.data['afianzadoras']
        self.assertEqual((liberty['configurada'], liberty['monto'], liberty['porcentaje_comision']), (True, 2500.0, 50.0))
        self.assertEqual((aserta['configurada'], aserta['monto']), (False, None))
        with patch(PATCH_LISTA, side_effect=RuntimeError('legacy caída')):
            self.assertEqual(self.client.get(reverse('saga:gasto-expedicion-afianzadoras')).status_code, 503)

    # ======================= PARAMETRIZACIÓN DE COMISIONES =======================
    def _payload(self, **extra):
        data = {'afianzadora_id': LIBERTY, 'ramo': self.admin.id,
                'movimientos': [{'movimiento': self.exp.id, 'porcentaje_comision': '35',
                                 'pronto_pago': True, 'porcentaje_pronto_pago': '2'}]}
        data.update(extra)
        return data

    def test_crear_parametrizacion_y_ver_el_gasto_del_catalogo(self):
        self.gasto(LIBERTY, 2500, 50)
        self.client.force_authenticate(self.staff)
        with patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'LIBERTY')):
            r = self.client.post(reverse('saga:comision-ramo-list'), self._payload(), format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['gasto_expedicion'], {'monto': 2500.0, 'porcentaje_comision': 50.0})   # solo lectura, del catálogo
        mov = ComisionMovimiento.objects.get()
        self.assertEqual((mov.porcentaje_comision, mov.pronto_pago, mov.porcentaje_pronto_pago),
                         (Decimal('35'), True, Decimal('2')))

    def test_gasto_de_expedicion_no_se_puede_editar_desde_la_parametrizacion(self):
        self.gasto(LIBERTY, 2500, 50)
        self.client.force_authenticate(self.staff)
        payload = self._payload(gasto_expedicion={'monto': 1, 'porcentaje_comision': 1})
        with patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'LIBERTY')):
            r = self.client.post(reverse('saga:comision-ramo-list'), payload, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(GastoExpedicion.objects.get().monto, Decimal('2500'))

    def test_sin_gasto_en_el_catalogo_la_parametrizacion_lo_indica(self):
        self.client.force_authenticate(self.staff)
        with patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'LIBERTY')):
            r = self.client.post(reverse('saga:comision-ramo-list'), self._payload(), format='json')
        self.assertIsNone(r.data['gasto_expedicion'])

    def test_validaciones_de_la_parametrizacion(self):
        self.client.force_authenticate(self.staff)
        url = reverse('saga:comision-ramo-list')
        mov = lambda **kw: {'movimiento': self.exp.id, 'porcentaje_comision': '35', **kw}
        casos = {
            'pronto pago activo sin %': self._payload(movimientos=[mov(pronto_pago=True)]),
            'comisión mayor a 100': self._payload(movimientos=[mov(porcentaje_comision='101')]),
            'comisión negativa': self._payload(movimientos=[mov(porcentaje_comision='-1')]),
            'movimiento repetido': self._payload(movimientos=[mov(), mov()]),
            'sin movimientos': self._payload(movimientos=[]),
            'movimiento inexistente': self._payload(movimientos=[mov(movimiento=999999)]),
        }
        for nombre, payload in casos.items():
            with self.subTest(nombre), patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'L')):
                self.assertEqual(self.client.post(url, payload, format='json').status_code, 400, nombre)
        self.assertEqual(ComisionRamo.objects.count(), 0)

    def test_sin_pronto_pago_no_se_guarda_un_porcentaje_huerfano(self):
        self.client.force_authenticate(self.staff)
        payload = self._payload(movimientos=[{'movimiento': self.exp.id, 'porcentaje_comision': '35',
                                              'pronto_pago': False, 'porcentaje_pronto_pago': '9'}])
        with patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'L')):
            self.client.post(reverse('saga:comision-ramo-list'), payload, format='json')
        mov = ComisionMovimiento.objects.get()
        self.assertEqual((mov.pronto_pago, mov.porcentaje_pronto_pago), (False, None))

    def test_una_afianzadora_y_ramo_solo_se_parametrizan_una_vez(self):
        self.comision(self.admin, [(self.exp, 35, None)])
        self.client.force_authenticate(self.staff)
        with patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'L')):
            r = self.client.post(reverse('saga:comision-ramo-list'), self._payload(), format='json')
        self.assertEqual(r.status_code, 400, r.data)

    def test_actualizar_reemplaza_los_movimientos(self):
        cr = self.comision(self.admin, [(self.exp, 35, 2), (self.renov, 20, None)])
        self.client.force_authenticate(self.staff)
        payload = self._payload(movimientos=[{'movimiento': self.renov.id, 'porcentaje_comision': '25', 'pronto_pago': False}])
        r = self.client.put(reverse('saga:comision-ramo-detail', args=[cr.id]), payload, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(list(cr.movimientos.values_list('movimiento_id', 'porcentaje_comision')), [(self.renov.id, Decimal('25'))])

    def test_no_se_puede_cambiar_afianzadora_ni_ramo_al_actualizar(self):
        cr = self.comision(self.admin, [(self.exp, 35, None)])
        self.client.force_authenticate(self.staff)
        url = reverse('saga:comision-ramo-detail', args=[cr.id])
        self.assertEqual(self.client.put(url, self._payload(afianzadora_id=ASERTA), format='json').status_code, 400)
        self.assertEqual(self.client.put(url, self._payload(ramo=self.credito.id), format='json').status_code, 400)

    def test_filtrar_parametrizaciones_por_afianzadora_y_ramo(self):
        self.comision(self.admin, [(self.exp, 35, None)], afi=LIBERTY)
        self.comision(self.credito, [(self.exp, 10, None)], afi=LIBERTY)
        self.comision(self.admin, [(self.exp, 5, None)], afi=ASERTA)
        self.client.force_authenticate(self.staff)
        url = reverse('saga:comision-ramo-list')
        def ids(query):
            datos = self.client.get(url + query).data
            return [x['id'] for x in (datos['results'] if isinstance(datos, dict) else datos)]
        self.assertEqual(len(ids('')), 3)
        self.assertEqual(len(ids(f'?afianzadora_id={LIBERTY}')), 2)
        self.assertEqual(len(ids(f'?afianzadora_id={LIBERTY}&ramo={self.admin.id}')), 1)
        self.assertEqual(len(ids(f'?afianzadora_id={ASERTA}&ramo={self.credito.id}')), 0)

    # ======================= PERMISOS Y API =======================
    def test_solo_staff_accede(self):
        urls = [reverse('saga:gasto-expedicion-list'), reverse('saga:comision-ramo-list'), reverse('saga:reporte-comisiones')]
        self.client.force_authenticate(self.normal)
        for url in urls:
            with self.subTest(url):
                self.assertEqual(self.client.get(url).status_code, 403)
        anonimo = APIClient()   # cliente nuevo, sin sesión
        for url in urls:
            with self.subTest('anónimo ' + url):
                self.assertIn(anonimo.get(url).status_code, (401, 403))

    def test_api_del_reporte(self):
        self.gasto(monto=2750, pct=50)
        self.comision(self.admin, [(self.exp, 35, 2)])
        self.tramite(26880, date(2026, 3, 10), pago=date(2026, 3, 15))
        self.client.force_authenticate(self.staff)
        url = reverse('saga:reporte-comisiones')

        r = self.client.get(url + '?fecha_inicio=2026-03-01&fecha_fin=2026-03-31&afianzadora_id=1')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(set(r.data), {'desde', 'hasta', 'afianzadora_id', 'filas', 'totales', 'afianzadoras_sin_gasto',
                                       'no_considerados', 'dias_pronto_pago'})
        self.assertEqual(r.data['filas'][0]['comision_total'], 11320.6)
        self.assertEqual((r.data['totales']['comision_total'], r.data['dias_pronto_pago']), (11320.6, 10))

        for query in ['?fecha_inicio=2026-03-01', '?fecha_fin=2026-03-01', '?fecha_inicio=01/03/2026&fecha_fin=2026-03-31',
                      '?fecha_inicio=2026-04-01&fecha_fin=2026-03-01', '?afianzadora_id=abc']:
            with self.subTest(query):
                self.assertEqual(self.client.get(url + query).status_code, 400)
        self.assertEqual(self.client.get(url).status_code, 200)       # sin parámetros: año en curso

        sin = self.client.get(url + '?fecha_inicio=2026-03-01&fecha_fin=2026-03-31')
        self.assertNotIn('detalle', sin.data)
        con = self.client.get(url + '?fecha_inicio=2026-03-01&fecha_fin=2026-03-31&detalle=1')
        self.assertEqual(len(con.data['detalle']), 1)
        self.assertEqual((con.data['detalle'][0]['comision_total'], con.data['detalle'][0]['pronto_pago']), (11320.6, True))

    # ======================= PROGRAMA DE PROVEEDORES (agente RBG-PP) =======================
    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP'])
    def test_programa_de_proveedores_resta_un_porcentaje_de_la_comision(self):
        """2,600 × 35% = 910; − 70% = 273"""
        self.comision(self.admin, [(self.exp, 35, None, False, 70)])
        self.tramite(2600, date(2026, 3, 1), agente_nombre='RBG-PP')
        f = self.reporte()['filas'][0]
        self.assertEqual(f['comision'], Decimal('273.00'))
        self.assertEqual(f['descuento_proveedores'], Decimal('637.00'))
        self.assertEqual((f['tramites'], f['tramites_proveedores']), (1, 1))
        self.assertEqual(f['comision_total'], Decimal('273.00'))
        self.assertEqual(self.reporte()['totales']['descuento_proveedores'], Decimal('637.00'))

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP'])
    def test_sin_descuento_parametrizado_los_de_proveedores_siguen_fuera(self):
        self.comision(self.admin, [(self.exp, 35, None)])
        self.tramite(2600, date(2026, 3, 1), agente_nombre='RBG-PP')
        self.tramite(1000, date(2026, 3, 2), agente_nombre='RBG')
        f = self.reporte()['filas'][0]
        self.assertEqual((f['tramites'], f['tramites_proveedores'], f['prima_total']), (1, 0, Decimal('1000.00')))

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP'])
    def test_el_descuento_solo_toca_los_tramites_de_proveedores(self):
        self.comision(self.admin, [(self.exp, 35, None, False, 70)])
        self.tramite(1000, date(2026, 3, 1), agente_nombre='RBG')            # normal: 350
        self.tramite(2600, date(2026, 3, 2), agente_nombre='RBG-PP')         # proveedores: 273
        self.tramite(1000, date(2026, 3, 3), agente_nombre='rbg-pp ')        # mayúsculas y espacios: 105
        f = self.reporte()['filas'][0]
        self.assertEqual((f['tramites'], f['tramites_proveedores']), (3, 2))
        self.assertEqual(f['comision'], Decimal('728.00'))                  # 350 + 273 + 105
        self.assertEqual(f['descuento_proveedores'], Decimal('637.00') + Decimal('245.00'))

    def test_el_descuento_no_afecta_gasto_de_expedicion_ni_pronto_pago(self):
        self.gasto(monto=2500, pct=50)
        self.comision(self.admin, [(self.exp, 35, 2, True, 70)])
        self.tramite(2600, date(2026, 3, 10), pago=date(2026, 3, 12), agente_nombre='RBG-PP')
        f = self.reporte()['filas'][0]
        self.assertEqual(f['comision'], Decimal('273.00'))
        self.assertEqual(f['gasto_expedicion'], Decimal('1250.00'))
        self.assertEqual(f['comision_pronto_pago'], Decimal('52.00'))        # 2,600 × 2%
        self.assertEqual(f['comision_total'], Decimal('1575.00'))

    def test_descuento_de_cero_y_de_cien(self):
        self.comision(self.admin, [(self.exp, 35, None, False, 0), (self.renov, 35, None, False, 100)])
        self.tramite(1000, date(2026, 3, 1), agente_nombre='RBG-PP')
        self.tramite(1000, date(2026, 3, 1), agente_nombre='RBG-PP', mov=self.renov)
        filas = {f['movimiento_nombre']: f for f in self.reporte()['filas']}
        self.assertEqual(filas['TEST EXPEDICIÓN']['comision'], Decimal('350.00'))   # 0%: entra completo
        self.assertEqual(filas['TEST RENOVACIÓN']['comision'], Decimal('0.00'))     # 100%: no genera comisión

    def test_el_detalle_marca_los_tramites_de_proveedores(self):
        self.comision(self.admin, [(self.exp, 35, None, False, 70)])
        self.tramite(2600, date(2026, 3, 1), agente_nombre='RBG-PP')
        self.tramite(1000, date(2026, 3, 2))
        pv, normal = self.reporte(detalle=True)['detalle']
        self.assertEqual((pv['programa_proveedores'], pv['porcentaje_descuento_proveedores'], pv['descuento_proveedores'], pv['comision']),
                         (True, Decimal('70.00'), Decimal('637.00'), Decimal('273.00')))
        self.assertEqual((normal['programa_proveedores'], normal['porcentaje_descuento_proveedores'], normal['descuento_proveedores']),
                         (False, None, Decimal('0.00')))

    def test_el_descuento_se_guarda_por_la_api_y_se_valida(self):
        self.client.force_authenticate(self.staff)
        url = reverse('saga:comision-ramo-list')
        mov = {'movimiento': self.exp.id, 'porcentaje_comision': '35', 'descuento_programa_proveedores': '70'}
        with patch(PATCH_LEGACY, return_value=legacy(LIBERTY, 'LIBERTY')):
            r = self.client.post(url, self._payload(movimientos=[mov]), format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(ComisionMovimiento.objects.get().descuento_programa_proveedores, Decimal('70.00'))
        self.assertEqual(r.data['movimientos'][0]['descuento_programa_proveedores'], '70.00')
        with patch(PATCH_LEGACY, return_value=legacy(ASERTA, 'ASERTA')):
            malo = self.client.post(url, self._payload(afianzadora_id=ASERTA, movimientos=[{**mov, 'descuento_programa_proveedores': '120'}]), format='json')
        self.assertEqual(malo.status_code, 400)
