# saga/tests_comparativa_comisiones.py
import io
from datetime import date
from decimal import Decimal

import openpyxl
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APITestCase

from .comparativa_comisiones import clave_fianza, clave_sistema
from .metas_views import ESTATUS_EXCLUIDOS
from .models import ComisionMovimiento, ComisionRamo, Estatus, Movimiento, RamoFianza, TipoFianza, Tramite

LIBERTY = 1
ENCABEZADOS = ['Fiado', 'No. Fianza', 'No. Inclusion', 'Tipo', 'Mov.', 'Tipo Tarifa', 'Tarifa', 'Prima Total', '% Comisión',
               '% Pagar', '% Desc.', 'Comisión', 'Com. X Canc.', 'Gtos. Exp.', 'Comisión P.P.', 'Tipo Bono',
               'Bono X Tarifario', 'Com Total', 'Estatus']


def excel(renglones, nombre='4501_Agente.xlsx'):
    """Imita el estado de cuenta: filas en blanco arriba, columna A vacía, encabezado en la fila 4 y bloque de totales al final."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.cell(row=3, column=2, value='Agente: 4501-Rene Bilse Gonzalez - No. Agente: 4501')
    for j, h in enumerate(ENCABEZADOS, start=2):
        ws.cell(row=4, column=j, value=h)
    for i, (fiado, fianza, inclusion, mov, prima, total) in enumerate(renglones, start=5):
        for col, v in {2: fiado, 3: fianza, 4: inclusion, 6: mov, 9: prima, 19: total}.items():
            ws.cell(row=i, column=col, value=v)
    fin = 5 + len(renglones) + 1
    ws.cell(row=fin, column=18, value='COMISIONES')
    ws.cell(row=fin, column=19, value=999999)   # bloque de totales: no debe leerse como trámite
    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile(nombre, buf.getvalue(),
                              content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


class ClavesTests(APITestCase):
    def test_clave_de_archivo_y_del_sistema(self):
        self.assertEqual(clave_fianza(2566030, 9008), '2566030-9008')
        self.assertEqual(clave_fianza(2812052, 0), '2812052')
        self.assertEqual(clave_fianza(2812052.0, None), '2812052')
        self.assertEqual(clave_fianza('2812052 ', '0'), '2812052')
        self.assertEqual(clave_fianza(None, 5), '')
        self.assertEqual(clave_sistema(' 2566030 - 9008 '), '2566030-9008')
        self.assertEqual(clave_sistema('2812052-0'), '2812052')
        self.assertEqual(clave_sistema(None), '')


class ComparativaTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.staff = User.objects.create_user('staff', password='x', is_staff=True)
        cls.normal = User.objects.create_user('normal', password='x')
        cls.exp = Movimiento.objects.create(nombre='TEST EXPEDICIÓN')
        cls.estatus = Estatus.objects.create(nombre='ESTATUS TEST')
        while cls.estatus.id in ESTATUS_EXCLUIDOS:
            cls.estatus = Estatus.objects.create(nombre=f'ESTATUS TEST {cls.estatus.id}')
        cls.ramo = RamoFianza.objects.create(nombre='TEST Administrativas')
        cls.tipo = TipoFianza.objects.create(ramo=cls.ramo, nombre='TEST Obra')
        cr = ComisionRamo.objects.create(afianzadora_id=LIBERTY, afianzadora_nombre='LIBERTY', ramo=cls.ramo)
        ComisionMovimiento.objects.create(comision_ramo=cr, movimiento=cls.exp, porcentaje_comision=Decimal('35'),
                                          aplica_gasto_expedicion=False)
        cls.n = 0

    def tramite(self, numero, prima, pago, **extra):
        type(self).n += 1
        datos = dict(folio=f'CM-{self.n:04d}', fecha=pago or date(2026, 3, 1), fecha_termino=date(2026, 3, 1), fecha_pago=pago,
                     afianzadora_id=LIBERTY, afianzadora_nombre='LIBERTY', movimiento=self.exp, estatus=self.estatus,
                     tipo_fianza=self.tipo, prima_inicial=Decimal(str(prima)), prima_futura=Decimal('0'),
                     numero_fianza=numero, cliente_nombre=f'CLIENTE {numero}')
        datos.update(extra)
        return Tramite.objects.create(**datos)

    def comparar(self, *archivos, desde='2026-03-01', hasta='2026-03-31', usuario=None, **extra):
        self.client.force_authenticate(usuario or self.staff)
        datos = {'fecha_inicio': desde, 'fecha_fin': hasta, 'archivos': list(archivos), **extra}
        return self.client.post(reverse('saga:reporte-comisiones-comparar'), datos, format='multipart')

    def test_compara_por_numero_de_fianza_con_inclusion(self):
        self.tramite('2566030-9008', 2600, date(2026, 3, 10))                 # coincide (910)
        self.tramite('2812052', 1000, date(2026, 3, 11))                      # coincide, pero el importe difiere (350 vs 400)
        self.tramite('1111111', 500, date(2026, 3, 12))                       # sobra en el sistema
        r = self.comparar(excel([
            ('LUIS ORTEGA', 2566030, 9008, 'Expedición', 2600, 910),
            ('MESDIT', 2812052, 0, 'Expedición', 1000, 400),
            ('CONSTRUDISEÑOS', 2791475, 0, 'Expedición', 2500, 875),          # falta en el sistema
        ]))
        self.assertEqual(r.status_code, 200, r.data)
        res = r.data['resumen']
        self.assertEqual((res['coinciden'], res['con_diferencia'], res['faltan_en_sistema'], res['sobran_en_sistema']), (2, 1, 1, 1))
        self.assertEqual(res['comision_total_archivo'], 2185.0)                # el bloque de totales no se cuenta
        faltan = r.data['faltan_en_sistema'][0]
        self.assertEqual((faltan['numero_fianza'], faltan['fiado'], faltan['comision_total_archivo']), ('2791475', 'CONSTRUDISEÑOS', 875.0))
        self.assertIn('No existe en el sistema', faltan['motivo'])
        self.assertEqual([s['numero_fianza'] for s in r.data['sobran_en_sistema']], ['1111111'])
        coincidencias = {c['numero_fianza']: c for c in r.data['coinciden']}
        self.assertFalse(coincidencias['2566030-9008']['difiere'])
        self.assertTrue(coincidencias['2812052']['difiere'])
        self.assertEqual(coincidencias['2812052']['diferencia'], -50.0)       # sistema 350 - archivo 400

    def test_un_numero_sin_inclusion_no_coincide_con_otro_con_inclusion(self):
        self.tramite('2566030-9008', 2600, date(2026, 3, 10))
        r = self.comparar(excel([('X', 2566030, 0, 'Expedición', 2600, 910)]))
        self.assertEqual((r.data['resumen']['coinciden'], r.data['resumen']['faltan_en_sistema'], r.data['resumen']['sobran_en_sistema']), (0, 1, 1))

    def test_explica_por_que_falta_algo_que_si_existe(self):
        self.tramite('3000001', 1000, None)                                   # sin fecha de pago
        self.tramite('3000002', 1000, date(2026, 5, 2))                       # pagado fuera del periodo
        r = self.comparar(excel([
            ('A', 3000001, 0, 'Expedición', 1000, 350),
            ('B', 3000002, 0, 'Expedición', 1000, 350),
        ]))
        motivos = {f['numero_fianza']: f['motivo'] for f in r.data['faltan_en_sistema']}
        self.assertIn('no tiene fecha de pago', motivos['3000001'])
        self.assertIn('02/05/2026', motivos['3000002'])

    def test_varios_archivos_y_renglones_repetidos(self):
        self.tramite('2639905', 2600, date(2026, 3, 10))
        self.tramite('2812926', 2600, date(2026, 3, 11))
        r = self.comparar(
            excel([('DISAAB', 2639905, 0, 'Anulación', 2600, -910), ('DISAAB', 2639905, 0, 'Prórroga', 2600, 910)], 'a.xlsx'),
            excel([('ENRIQUE', 2812926, 0, 'Expedición', 2600, 910)], 'b.xlsx'),
        )
        self.assertEqual([a['nombre'] for a in r.data['archivos']], ['a.xlsx', 'b.xlsx'])
        coincidencias = {c['numero_fianza']: c for c in r.data['coinciden']}
        self.assertEqual(coincidencias['2639905']['renglones_archivo'], 2)
        self.assertTrue(coincidencias['2639905']['difiere'])                   # 910 en sistema vs 0 neto en archivo
        self.assertFalse(coincidencias['2812926']['difiere'])

    def test_validaciones_y_permisos(self):
        self.assertEqual(self.comparar().status_code, 400)                                           # sin archivos
        malo = SimpleUploadedFile('x.xlsx', b'no es un excel', content_type='application/octet-stream')
        self.assertEqual(self.comparar(malo).status_code, 400)
        sin_columna = openpyxl.Workbook()
        sin_columna.active.cell(row=1, column=1, value='nada')
        buf = io.BytesIO(); sin_columna.save(buf)
        self.assertEqual(self.comparar(SimpleUploadedFile('y.xlsx', buf.getvalue())).status_code, 400)
        self.assertEqual(self.comparar(excel([('A', 1, 0, 'E', 1, 1)]), desde='2026-04-01', hasta='2026-03-01').status_code, 400)
        self.assertEqual(self.comparar(excel([('A', 1, 0, 'E', 1, 1)]), usuario=self.normal).status_code, 403)
        self.client.force_authenticate(None)
        self.assertIn(self.client.post(reverse('saga:reporte-comisiones-comparar'), {}, format='multipart').status_code, (401, 403))
