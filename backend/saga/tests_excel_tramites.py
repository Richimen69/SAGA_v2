# saga/tests_excel_tramites.py
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.test import override_settings
from rest_framework.test import APITestCase

from .dashboard_fianzas import ESTATUS_COMPROMISO_PAGO, construir_dashboard
from .excel_tramites import filas_excel, prima_para_excel
from .metas_views import ESTATUS_EXCLUIDOS, MOVIMIENTOS_ANULACION, MOVIMIENTOS_VENTA
from .models import Estatus, Movimiento, RamoFianza, TipoFianza, Tramite

ANULACION = MOVIMIENTOS_ANULACION[0]
HOY = date(2026, 10, 21)
COLUMNAS = ['Folio', 'Fecha de término', 'Fianza', 'Cliente', 'Beneficiario', 'Afianzadora',
            'Prima total', 'Movimiento', 'Estatus Pago', 'Estatus']


class ExcelYAnulacionesTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.mov, _ = Movimiento.objects.get_or_create(id=MOVIMIENTOS_VENTA[0], defaults={'nombre': 'EXPEDICIÓN TEST'})
        cls.mov_anul, _ = Movimiento.objects.get_or_create(id=ANULACION, defaults={'nombre': 'ANULACIÓN TEST'})
        cls.mov_fuera, _ = Movimiento.objects.get_or_create(id=99, defaults={'nombre': 'MOV TEST FUERA'})
        cls.estatus = Estatus.objects.create(nombre='ESTATUS TEST')
        while cls.estatus.id in ESTATUS_EXCLUIDOS or cls.estatus.id == ESTATUS_COMPROMISO_PAGO:
            cls.estatus = Estatus.objects.create(nombre=f'ESTATUS TEST {cls.estatus.id}')
        cls.estatus_excluido, _ = Estatus.objects.get_or_create(id=ESTATUS_EXCLUIDOS[0], defaults={'nombre': 'EXCLUIDO TEST'})
        cls.ramo = RamoFianza.objects.create(nombre='TEST Ramo')
        cls.tipo = TipoFianza.objects.create(ramo=cls.ramo, nombre='TEST Tipo')
        cls.n = 0

    def setUp(self):
        # El dashboard lee la meta general de la BD legacy: aquí siempre se simula, nunca se toca el MySQL real
        patcher = patch('saga.dashboard_fianzas.get_afianzadoras', return_value=[])
        self.legacy = patcher.start()
        self.addCleanup(patcher.stop)

    def tramite(self, prima, fecha_termino, mov=None, afianzadora='ASERTA', afi_id=1, **extra):
        type(self).n += 1
        datos = dict(
            folio=f'TE-{self.n:04d}', fecha=fecha_termino, fecha_termino=fecha_termino,
            afianzadora_id=afi_id, afianzadora_nombre=afianzadora, movimiento=mov or self.mov,
            estatus=self.estatus, tipo_fianza=self.tipo, estatus_pago='PAGADA',
            prima_inicial=Decimal(str(prima)), prima_futura=Decimal('0'),
        )
        datos.update(extra)
        return Tramite.objects.create(**datos)

    # ---------- la anulación aparece en el Excel, pero con prima 0 ----------
    def test_la_anulacion_aparece_en_el_excel_con_prima_cero(self):
        self.tramite(1000, date(2026, 3, 5))
        anulacion = self.tramite(4500, date(2026, 3, 9), mov=self.mov_anul)
        filas = {f['Folio']: f for f in filas_excel('2026-01-01', '2026-12-31')}

        self.assertIn(anulacion.folio, filas)                                  # sigue en el listado
        self.assertEqual(filas[anulacion.folio]['Prima total'], 0.0)            # pero vale 0
        self.assertEqual(filas[anulacion.folio]['Movimiento'], self.mov_anul.nombre)
        self.assertEqual(sum(f['Prima total'] for f in filas.values()), 1000.0) # la suma no la incluye

    def test_prima_para_excel(self):
        self.assertEqual(prima_para_excel(ANULACION, Decimal('4500.00')), 0.0)
        self.assertEqual(prima_para_excel(MOVIMIENTOS_VENTA[0], Decimal('4500.50')), 4500.5)
        self.assertEqual(prima_para_excel(MOVIMIENTOS_VENTA[0], None), 0.0)

    def test_estructura_de_las_filas(self):
        self.tramite(250.5, date(2026, 3, 5), estatus_pago=None, numero_fianza='3661-05549-5',
                     beneficiario_nombre='MUNICIPIO', cliente_nombre='CLIENTE UNO')
        fila = filas_excel('2026-01-01', '2026-12-31')[0]
        self.assertEqual(list(fila), COLUMNAS)
        self.assertEqual((fila['Fecha de término'], fila['Prima total'], fila['Fianza']), ('2026-03-05', 250.5, '3661-05549-5'))
        self.assertEqual(fila['Estatus Pago'], '')           # antes salía el texto "None"
        self.assertEqual(fila['Estatus'], self.estatus.nombre)

    # ---------- los filtros siguen siendo los mismos ----------
    def test_filtros_del_excel(self):
        self.tramite(100, date(2026, 3, 5))                                            # entra
        self.tramite(200, date(2026, 3, 6), mov=self.mov_fuera)                         # movimiento que no es venta
        self.tramite(300, date(2026, 3, 7), estatus=self.estatus_excluido)              # estatus excluido
        self.tramite(400, date(2026, 3, 8), programa_proveedores=True)                  # programa de proveedores
        self.tramite(500, date(2025, 3, 8))                                             # otro año
        self.tramite(600, date(2026, 3, 9), afianzadora='LIBERTY', afi_id=2)            # otra afianzadora
        todas = filas_excel('2026-01-01', '2026-12-31')
        self.assertEqual(sorted(f['Prima total'] for f in todas), [100.0, 600.0])
        solo_aserta = filas_excel('2026-01-01', '2026-12-31', 'ASERTA')
        self.assertEqual([f['Prima total'] for f in solo_aserta], [100.0])

    def test_rango_de_fechas_y_anio_por_defecto(self):
        self.tramite(10, date(2026, 2, 28))
        self.tramite(20, date(2026, 3, 1))
        self.tramite(30, date(2026, 6, 30))
        self.tramite(40, date(2026, 7, 1))
        rango = filas_excel('2026-03-01', '2026-06-30')
        self.assertEqual(sorted(f['Prima total'] for f in rango), [20.0, 30.0])
        sin_rango = filas_excel(hoy=HOY)       # sin fechas: el año en curso
        self.assertEqual(sum(f['Prima total'] for f in sin_rango), 100.0)

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP'])
    def test_los_agentes_ignorados_tampoco_salen_en_el_excel(self):
        self.tramite(100, date(2026, 3, 5), agente_nombre='RBG')
        self.tramite(900, date(2026, 3, 6), agente_nombre='RBG-PP')
        self.assertEqual([f['Prima total'] for f in filas_excel('2026-01-01', '2026-12-31')], [100.0])

    # ---------- la anulación no impacta en NINGUNA cifra del dashboard ----------
    def test_la_anulacion_no_impacta_en_el_dashboard(self):
        from .models import MetaConversion, MetaConversionRamo
        term, _ = Estatus.objects.get_or_create(id=ESTATUS_COMPROMISO_PAGO, defaults={'nombre': 'TERMINADO/COMPROMISO TEST'})
        m = MetaConversion.objects.create(afianzadora_id=1, afianzadora_nombre='ASERTA', anio=2026, meta_conversion=Decimal('10000'))
        MetaConversionRamo.objects.create(meta=m, ramo=self.ramo, porcentaje=Decimal('100'))

        normal = self.tramite(1000, date(2026, 3, 5), estatus=term, estatus_pago='NO PAGADA')
        anul = self.tramite(4500, date(2026, 3, 9), mov=self.mov_anul, estatus=term, estatus_pago='NO PAGADA')

        d = construir_dashboard(2026, None, HOY)
        self.assertTrue(self.legacy.called)   # se usó el simulacro, no la BD real
        self.assertEqual(d['ventas']['total_prima'], 1000.0)
        self.assertEqual(d['ventas']['total_tramites'], 1)
        self.assertEqual(d['convencion']['por_afianzadora'][0]['avance'], 1000.0)
        self.assertEqual(d['periodo']['total_prima'], 1000.0)
        self.assertEqual(d['periodo']['total_tramites'], 1)
        self.assertEqual(d['periodo']['resumen_afianzadoras'][0]['venta'], 1000.0)
        self.assertEqual(d['tramites_analizados'], 1)
        self.assertEqual((d['cobranza']['monto_total'], d['cobranza']['total_tramites']), (1000.0, 1))
        self.assertEqual(d['compromisos']['abiertos'], 1)          # la anulación (estatus 18, NO PAGADA) no cuenta
        self.assertEqual(d['compromisos']['monto_abierto'], 1000.0)

    # ---------- el Excel y el dashboard siempre suman lo mismo ----------
    def test_el_total_del_excel_cuadra_con_el_total_del_dashboard(self):
        self.tramite(1000, date(2026, 3, 5))
        self.tramite(2500.75, date(2026, 4, 9))
        self.tramite(4500, date(2026, 3, 9), mov=self.mov_anul)              # anulación: en el Excel con 0
        self.tramite(300, date(2026, 5, 1), programa_proveedores=True)       # fuera de ambos
        d = construir_dashboard(2026, 1, HOY, date(2026, 3, 1), date(2026, 4, 30))
        excel = filas_excel('2026-03-01', '2026-04-30', 'ASERTA')
        self.assertEqual(len(excel), 3)                                      # la anulación sí se lista
        self.assertEqual(round(sum(f['Prima total'] for f in excel), 2), d['periodo']['total_prima'])
        self.assertEqual(d['periodo']['total_prima'], 3500.75)