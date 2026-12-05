# saga/tests_dashboard_fianzas.py
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from .dashboard_fianzas import ESTATUS_COMPROMISO_PAGO, construir_dashboard, detalle_cobranza
from .metas_views import ESTATUS_EXCLUIDOS, MOVIMIENTOS_ANULACION, MOVIMIENTOS_VENTA
from .models import (
    Compromiso, Estatus, MetaConversion, MetaConversionTipo, Movimiento,
    RamoFianza, TipoFianza, Tramite,
)

HOY = date(2026, 10, 21)  # corte del mockup: día 294 del año, 71 días restantes
A, B = 1, 2


class DashboardFianzasTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user('u', password='x')
        cls.mov, _ = Movimiento.objects.get_or_create(id=MOVIMIENTOS_VENTA[0], defaults={'nombre': 'MOV TEST VENTA'})
        cls.mov_fuera, _ = Movimiento.objects.get_or_create(id=99, defaults={'nombre': 'MOV TEST FUERA'})
        cls.estatus = Estatus.objects.create(nombre='ESTATUS TEST')
        while cls.estatus.id in ESTATUS_EXCLUIDOS or cls.estatus.id == ESTATUS_COMPROMISO_PAGO:
            cls.estatus = Estatus.objects.create(nombre=f'ESTATUS TEST {cls.estatus.id}')
        cls.estatus_excluido, _ = Estatus.objects.get_or_create(id=ESTATUS_EXCLUIDOS[0], defaults={'nombre': 'EXCLUIDO TEST'})

        cls.r1 = RamoFianza.objects.create(nombre='TEST Ramo 1')
        cls.r2 = RamoFianza.objects.create(nombre='TEST Ramo 2')
        cls.t1 = TipoFianza.objects.create(ramo=cls.r1, nombre='TEST Tipo 1')
        cls.t2 = TipoFianza.objects.create(ramo=cls.r2, nombre='TEST Tipo 2')
        cls.n = 0

    def setUp(self):
        patcher = patch('saga.dashboard_fianzas.get_afianzadoras', return_value=[])
        self.legacy = patcher.start()
        self.addCleanup(patcher.stop)

    # ---------- helpers ----------
    def tramite(self, afi, prima, fecha_termino=None, fecha=None, estatus_pago='PAGADA',
                tipo=None, mov=None, estatus=None, cliente=None, proveedores=False):
        type(self).n += 1
        return Tramite.objects.create(
            folio=f'TD-{self.n:04d}',
            fecha=fecha or fecha_termino or date(2026, 1, 1),
            fecha_termino=fecha_termino,
            afianzadora_id=afi,
            movimiento=mov or self.mov,
            estatus=estatus or self.estatus,
            tipo_fianza=tipo,
            prima_inicial=Decimal(str(prima)), prima_futura=Decimal('0'),
            estatus_pago=estatus_pago,
            cliente_id=cliente, cliente_nombre=f'Cliente {cliente}' if cliente else None,
            programa_proveedores=proveedores,
        )

    def meta(self, afi, nombre, monto, tipos, anio=2026):
        """tipos: [(subramo = TipoFianza, % que se toma en cuenta)]"""
        m = MetaConversion.objects.create(
            afianzadora_id=afi, afianzadora_nombre=nombre, anio=anio, meta_conversion=Decimal(str(monto)))
        for tipo, pct in tipos:
            MetaConversionTipo.objects.create(meta=m, tipo_fianza=tipo, porcentaje=Decimal(str(pct)))
        return m

    def compromiso(self, tramite, vence, completado=False, creado=None):
        c = Compromiso.objects.create(
            tramite=tramite, nombre_persona='X', categoria='CLIENTES-BC',
            fecha_vencimiento=vence, completado=completado, creado_por='u')
        if creado:
            Compromiso.objects.filter(pk=c.pk).update(fecha_creacion=timezone.make_aware(creado))
        return c

    def dash(self, afi=None, anio=2026, hoy=HOY, desde=None, hasta=None):
        return construir_dashboard(anio, afi, hoy, desde, hasta)

    # ---------- ventas ----------
    def test_ventas_por_afianzadora_y_consolidado(self):
        self.tramite(A, 1000, date(2026, 1, 15))
        self.tramite(A, 500, date(2026, 2, 10))
        self.tramite(A, 0, date(2026, 3, 5))                 # sin prima
        self.tramite(B, 2000, date(2026, 6, 1))
        # no cuentan:
        self.tramite(A, 777, date(2026, 1, 20), mov=self.mov_fuera)
        self.tramite(A, 777, date(2026, 1, 21), estatus=self.estatus_excluido)
        self.tramite(A, 777, date(2026, 1, 22), proveedores=True)

        a = self.dash(A)['ventas']
        self.assertEqual(a['total_prima'], 1500.0)
        self.assertEqual(a['total_tramites'], 3)
        self.assertEqual(a['tramites_con_prima'], 2)
        self.assertEqual(len(a['mensual']), 12)
        self.assertEqual(a['mensual'][0], {'mes': 1, 'actual': 1000.0, 'anterior': 0.0, 'anterior_comparable': 0.0, 'variacion_pct': None})
        self.assertEqual(a['mensual'][1]['actual'], 500.0)

        todas = self.dash()['ventas']
        self.assertEqual(todas['total_prima'], 3500.0)
        self.assertEqual(todas['total_tramites'], 4)

        self.assertEqual(self.dash(B)['ventas']['total_prima'], 2000.0)

    def test_comparacion_con_mismo_periodo_del_anio_anterior(self):
        self.tramite(A, 1000, date(2026, 1, 15))
        self.tramite(A, 500, date(2026, 2, 10))
        self.tramite(A, 400, date(2025, 1, 10))
        self.tramite(A, 600, date(2025, 10, 15))     # antes del 21/oct/2025: entra
        self.tramite(A, 9999, date(2025, 11, 30))    # después del corte: no entra en la comparación

        v = self.dash(A)['ventas']
        self.assertEqual(v['anio_anterior']['total_prima'], 1000.0)
        self.assertEqual(v['anio_anterior']['variacion_pct'], 50.0)
        # pero la gráfica sí muestra el mes completo del año anterior
        self.assertEqual(v['mensual'][10]['anterior'], 9999.0)

    def test_variacion_vacia_si_no_hay_base_de_comparacion(self):
        self.tramite(A, 1000, date(2026, 1, 15))
        v = self.dash(A)['ventas']
        self.assertEqual(v['anio_anterior']['total_prima'], 0.0)
        self.assertIsNone(v['anio_anterior']['variacion_pct'])
        # año futuro: aún no hay periodo que comparar
        self.assertIsNone(self.dash(A, anio=2027)['ventas']['anio_anterior'])

    # ---------- variación por mes contra el año anterior ----------
    def test_variacion_de_cada_mes_contra_el_mismo_mes_del_anio_anterior(self):
        self.tramite(A, 1000, date(2025, 1, 10)); self.tramite(A, 1300, date(2026, 1, 10))     # +30%
        self.tramite(A, 1000, date(2025, 2, 10)); self.tramite(A, 700, date(2026, 2, 10))      # -30%
        self.tramite(A, 800, date(2025, 3, 10)); self.tramite(A, 800, date(2026, 3, 10))       # igual: 0%
        self.tramite(A, 0, date(2025, 4, 10)); self.tramite(A, 500, date(2026, 4, 10))         # el año anterior no vendió
        self.tramite(A, 400, date(2025, 6, 10))                                                # este año no ha vendido: -100%
        m = {x['mes']: x for x in self.dash(A)['ventas']['mensual']}
        self.assertEqual(m[1]['variacion_pct'], 30.0)
        self.assertEqual(m[2]['variacion_pct'], -30.0)
        self.assertEqual(m[3]['variacion_pct'], 0.0)
        self.assertIsNone(m[4]['variacion_pct'])                                   # no se puede dividir entre 0
        self.assertEqual(m[4]['anterior_comparable'], 0.0)                         # y se distingue de "no hay comparable"
        self.assertEqual(m[6]['variacion_pct'], -100.0)
        self.assertIsNone(m[5]['variacion_pct'])                                   # ninguno vendió nada
        self.assertEqual((m[1]['actual'], m[1]['anterior'], m[1]['anterior_comparable']), (1300.0, 1000.0, 1000.0))

    def test_el_mes_en_curso_se_compara_contra_los_mismos_dias_del_anio_anterior(self):
        """Hoy es 21/oct/2026: octubre de 2025 solo cuenta hasta el 21/oct/2025, no el mes completo."""
        self.tramite(A, 1000, date(2025, 10, 5))        # dentro del tramo
        self.tramite(A, 5000, date(2025, 10, 25))       # después del día 21: no entra en el comparable
        self.tramite(A, 1500, date(2026, 10, 10))
        m = {x['mes']: x for x in self.dash(A)['ventas']['mensual']}
        octubre = m[10]
        self.assertEqual(octubre['anterior'], 6000.0)                 # la barra gris sigue mostrando el mes completo
        self.assertEqual(octubre['anterior_comparable'], 1000.0)      # pero el % se calcula contra el mismo tramo
        self.assertEqual(octubre['variacion_pct'], 50.0)              # y no contra el mes entero (-75%)

    def test_el_dia_del_corte_cuenta_en_el_comparable(self):
        self.tramite(A, 1000, date(2025, 10, 21))       # el mismo día del corte
        self.tramite(A, 2000, date(2025, 10, 22))       # un día después
        self.tramite(A, 1000, date(2026, 10, 15))
        octubre = self.dash(A)['ventas']['mensual'][9]
        self.assertEqual((octubre['anterior_comparable'], octubre['variacion_pct']), (1000.0, 0.0))

    def test_los_meses_que_no_han_llegado_no_tienen_comparable(self):
        self.tramite(A, 700, date(2025, 11, 10)); self.tramite(A, 800, date(2025, 12, 10))
        m = {x['mes']: x for x in self.dash(A)['ventas']['mensual']}
        for mes in (11, 12):
            self.assertEqual(m[mes]['anterior'] > 0, True)                        # la barra gris del año pasado sí se dibuja
            self.assertIsNone(m[mes]['anterior_comparable'])                      # pero aún no hay con qué comparar
            self.assertIsNone(m[mes]['variacion_pct'])

    def test_un_anio_pasado_se_compara_completo_incluido_diciembre(self):
        self.tramite(A, 1000, date(2024, 12, 20)); self.tramite(A, 1500, date(2025, 12, 20))
        self.tramite(A, 1000, date(2024, 3, 5)); self.tramite(A, 500, date(2025, 3, 5))
        m = {x['mes']: x for x in self.dash(A, anio=2025)['ventas']['mensual']}
        self.assertEqual((m[12]['anterior_comparable'], m[12]['variacion_pct']), (1000.0, 50.0))
        self.assertEqual(m[3]['variacion_pct'], -50.0)
        self.assertTrue(all(x['anterior_comparable'] is not None for x in m.values()))      # los 12 meses son comparables

    def test_un_anio_futuro_no_tiene_comparable(self):
        self.tramite(A, 1000, date(2026, 5, 5))
        m = self.dash(A, anio=2027)['ventas']['mensual']
        self.assertTrue(all(x['anterior_comparable'] is None and x['variacion_pct'] is None for x in m))

    def test_el_total_del_anio_anterior_completo_viene_aparte_del_mismo_periodo(self):
        self.tramite(A, 1000, date(2025, 1, 10)); self.tramite(A, 600, date(2025, 10, 15))
        self.tramite(A, 9999, date(2025, 11, 30))                                  # después del corte
        self.tramite(A, 1600, date(2026, 3, 1))
        a = self.dash(A)['ventas']['anio_anterior']
        self.assertEqual(a['total_prima'], 1600.0)                                 # mismo periodo (al 21/oct)
        self.assertEqual(a['total_anio_completo'], 1000.0 + 600.0 + 9999.0)        # año completo de referencia
        self.assertEqual(a['variacion_pct'], 0.0)

    def test_la_variacion_mensual_respeta_la_afianzadora_y_la_anulacion(self):
        anulacion, _ = Movimiento.objects.get_or_create(id=MOVIMIENTOS_ANULACION[0], defaults={'nombre': 'ANULACIÓN TEST'})
        self.tramite(A, 1000, date(2025, 1, 10)); self.tramite(A, 1200, date(2026, 1, 10))
        self.tramite(A, 9000, date(2025, 1, 12), mov=anulacion)                    # la anulación no cuenta, ni el año pasado
        self.tramite(B, 5000, date(2025, 1, 10)); self.tramite(B, 1000, date(2026, 1, 10))
        self.assertEqual(self.dash(A)['ventas']['mensual'][0]['variacion_pct'], 20.0)
        self.assertEqual(self.dash(B)['ventas']['mensual'][0]['variacion_pct'], -80.0)
        self.assertEqual(self.dash()['ventas']['mensual'][0]['variacion_pct'], round((2200 - 6000) / 6000 * 100, 1))

    # ---------- convención ----------
    def test_convencion_con_las_cifras_del_mockup(self):
        self.meta(A, 'A', 12_000_000, [(self.t1, 100)])
        self.tramite(A, 6104491, date(2026, 1, 15), tipo=self.t1)

        c = self.dash(A)['convencion']
        self.assertTrue(c['configurada'])
        self.assertEqual(c['meta'], 12_000_000.0)
        self.assertEqual(c['avance'], 6104491.0)
        self.assertEqual(c['porcentaje'], 50.9)
        self.assertEqual(c['faltante'], 12_000_000 - 6104491.0)
        self.assertEqual(c['dias_restantes'], 71)
        self.assertAlmostEqual(c['ritmo_actual_mensual'], 631_552, delta=300)      # mockup: $630K
        self.assertAlmostEqual(c['ritmo_requerido_mensual'], 2_525_000, delta=15_000)  # mockup: $2.53M
        self.assertAlmostEqual(c['proyeccion_cierre'], 6104491 / 294 * 365, delta=1)    # mockup: ≈ $7.6M
        self.assertEqual(c['proyeccion_pct'], 63.2)                                      # mockup: 63% (63.16 sin redondear a entero)

    def test_convencion_aplica_porcentaje_por_ramo(self):
        self.meta(A, 'A', 6_000_000, [(self.t1, 100), (self.t2, 20)])
        self.tramite(A, 2000, date(2026, 3, 1), tipo=self.t1)
        self.tramite(A, 2000, date(2026, 3, 2), tipo=self.t2)
        self.tramite(A, 300, date(2026, 3, 3))                 # sin tipo de fianza
        c = self.dash(A)['convencion']
        self.assertEqual(c['avance'], 2400.0)
        self.assertEqual(c['prima_sin_ramo'], 300.0)

    def test_convencion_sin_meta_configurada(self):
        self.assertEqual(self.dash(A)['convencion'], {'configurada': False, 'afianzadoras_configuradas': 0})

    def test_convencion_se_arma_por_subramo_no_por_ramo_completo(self):
        t1b = TipoFianza.objects.create(ramo=self.r1, nombre='TEST Tipo 1B')       # otro subramo del ramo 1
        t1c = TipoFianza.objects.create(ramo=self.r1, nombre='TEST Tipo 1C')       # y uno que NO está en la meta
        self.meta(A, 'A', 10_000, [(self.t1, 100), (t1b, 50)])
        self.tramite(A, 2000, date(2026, 1, 5), tipo=self.t1)
        self.tramite(A, 3000, date(2026, 1, 6), tipo=t1b)
        self.tramite(A, 7000, date(2026, 1, 7), tipo=t1c)                          # mismo ramo, subramo sin seleccionar: no cuenta
        c = self.dash(A)['convencion']
        self.assertEqual((c['avance'], c['porcentaje']), (2000.0 + 1500.0, 35.0))
        self.assertEqual(c['prima_sin_ramo'], 0.0)                                 # el 1C tiene subramo: no es "sin tipo de fianza"

    def test_convencion_consolidada_mide_cada_afianzadora_contra_su_propia_meta(self):
        """Sin afianzadora elegida NO se suman las metas: sale una entrada por afianzadora."""
        self.meta(A, 'ASERTA', 12_000_000, [(self.t1, 100)])
        self.meta(B, 'LIBERTY', 3_000_000, [(self.t2, 50)])
        self.tramite(A, 6104491, date(2026, 1, 15), tipo=self.t1)
        self.tramite(B, 2000, date(2026, 2, 1), tipo=self.t2)

        c = self.dash()['convencion']
        self.assertTrue(c['configurada'])
        self.assertEqual(c['afianzadoras_configuradas'], 2)
        for global_ in ('meta', 'avance', 'porcentaje', 'faltante', 'proyeccion_cierre'):
            self.assertNotIn(global_, c, f'`{global_}` sería un total sumado de metas distintas')

        por = {p['afianzadora_id']: p for p in c['por_afianzadora']}
        self.assertEqual([p['afianzadora_nombre'] for p in c['por_afianzadora']], ['ASERTA', 'LIBERTY'])   # por nombre
        aserta, liberty = por[A], por[B]
        self.assertEqual((aserta['meta'], aserta['avance'], aserta['porcentaje']), (12_000_000.0, 6104491.0, 50.9))
        self.assertEqual((liberty['meta'], liberty['avance'], liberty['porcentaje']), (3_000_000.0, 1000.0, 0.0))   # 2,000 × 50%
        self.assertEqual(liberty['faltante'], 3_000_000.0 - 1000.0)
        self.assertEqual(aserta['dias_restantes'], 71)
        self.assertEqual(aserta['proyeccion_pct'], 63.2)       # cada una con su propia proyección

    def test_convencion_consolidada_solo_incluye_las_que_tienen_meta(self):
        self.meta(A, 'ASERTA', 1000, [(self.t1, 100)])
        self.tramite(B, 5000, date(2026, 3, 1), tipo=self.t2)          # B tiene ventas pero no meta
        c = self.dash()['convencion']
        self.assertEqual([p['afianzadora_id'] for p in c['por_afianzadora']], [A])
        self.assertEqual(self.dash()['convencion']['afianzadoras_configuradas'], 1)

    def test_una_afianzadora_elegida_conserva_el_detalle_de_siempre(self):
        self.meta(A, 'ASERTA', 12_000_000, [(self.t1, 100)])
        self.meta(B, 'LIBERTY', 3_000_000, [(self.t2, 100)])
        self.tramite(A, 6104491, date(2026, 1, 15), tipo=self.t1)
        c = self.dash(A)['convencion']
        self.assertNotIn('por_afianzadora', c)
        self.assertEqual((c['meta'], c['avance'], c['porcentaje'], c['afianzadoras_configuradas']),
                         (12_000_000.0, 6104491.0, 50.9, 1))      # solo la meta de ASERTA, sin mezclar la de LIBERTY

    def test_convencion_consolidada_sin_metas(self):
        self.tramite(A, 100, date(2026, 3, 1), tipo=self.t1)
        self.assertEqual(self.dash()['convencion'], {'configurada': False, 'afianzadoras_configuradas': 0})

    def test_convencion_en_anios_pasado_y_futuro(self):
        self.meta(A, 'A', 1000, [(self.t1, 100)], anio=2025)
        self.tramite(A, 400, date(2025, 5, 1), tipo=self.t1)
        pasado = self.dash(A, anio=2025)['convencion']
        self.assertEqual(pasado['dias_restantes'], 0)
        self.assertIsNone(pasado['ritmo_requerido_mensual'])   # ya terminó y no se alcanzó
        self.assertEqual(pasado['proyeccion_cierre'], 400.0)

        self.meta(A, 'A', 1000, [(self.t1, 100)], anio=2027)
        futuro = self.dash(A, anio=2027)['convencion']
        self.assertIsNone(futuro['ritmo_actual_mensual'])
        self.assertIsNone(futuro['proyeccion_cierre'])
        self.assertEqual(futuro['dias_restantes'], 365)

    def test_convencion_cumplida_no_pide_ritmo(self):
        self.meta(A, 'A', 1000, [(self.t1, 100)])
        self.tramite(A, 1500, date(2026, 3, 1), tipo=self.t1)
        c = self.dash(A)['convencion']
        self.assertEqual(c['faltante'], 0.0)
        self.assertEqual(c['ritmo_requerido_mensual'], 0.0)

    def test_el_dashboard_y_el_endpoint_de_avance_dan_el_mismo_numero(self):
        self.meta(A, 'A', 6_000_000, [(self.t1, 100), (self.t2, 20)])
        self.tramite(A, 2000, date(2026, 3, 1), tipo=self.t1)
        self.tramite(A, 2000, date(2026, 3, 2), tipo=self.t2)
        self.client.force_authenticate(self.user)
        avance = self.client.get(reverse('saga:meta-conversion-avance') + '?anio=2026&afianzadora_id=1').data
        self.assertEqual(self.dash(A)['convencion']['avance'], avance['afianzadoras'][0]['total_aceptado'])

    # ---------- cobranza ----------
    def test_cobranza_por_antiguedad_y_clientes(self):
        d = lambda dias: HOY - timedelta(days=dias)
        self.tramite(A, 1000, fecha=d(10), estatus_pago='NO PAGADA', cliente=1)
        self.tramite(A, 500, fecha=d(30), estatus_pago='SE MANDÓ RECIBO', cliente=2)     # límite 0–30
        self.tramite(A, 2000, fecha=d(31), estatus_pago='SE MANDÓ RECIBO', cliente=2)    # límite 31–90
        self.tramite(A, 3000, fecha=d(91), estatus_pago='NO PAGADA', cliente=1)          # límite 91–180
        self.tramite(A, 4500, fecha=d(181), estatus_pago='NO PAGADA', cliente=3)         # límite > 180, año anterior
        self.tramite(A, 0, fecha=d(5), estatus_pago='NO PAGADA', cliente=4)              # cuenta como trámite, sin prima
        # no cuentan:
        self.tramite(A, 9999, fecha=d(10), estatus_pago='PAGADA')
        self.tramite(A, 9999, fecha=d(10), estatus_pago='NO APLICA')
        self.tramite(A, 9999, fecha=d(10), estatus_pago='PENDIENTE', cliente=5)          # PENDIENTE: no cuenta en la cobranza
        self.tramite(A, 9999, fecha=d(200), estatus_pago='PENDIENTE', cliente=5)
        self.tramite(A, 9999, fecha=d(10), estatus_pago='NO PAGADA', mov=self.mov_fuera)
        self.tramite(B, 7777, fecha=d(10), estatus_pago='NO PAGADA', cliente=9)          # otra afianzadora

        c = self.dash(A)['cobranza']
        self.assertEqual(c['monto_total'], 11000.0)
        self.assertEqual(c['total_tramites'], 6)
        self.assertEqual(c['tramites_con_prima'], 5)
        self.assertEqual(c['no_pagada'], {'monto': 8500.0, 'tramites': 4})
        self.assertEqual(
            [(t['etiqueta'], t['monto'], t['tramites']) for t in c['antiguedad']],
            [('0–30 días', 1500.0, 3), ('31–90 días', 2000.0, 1), ('91–180 días', 3000.0, 1), ('> 180 días', 4500.0, 1)],
        )
        self.assertEqual(sum(t['monto'] for t in c['antiguedad']), c['monto_total'])
        self.assertEqual(
            [(t['cliente_id'], t['saldo']) for t in c['top_clientes']],
            [(3, 4500.0), (1, 4000.0), (2, 2500.0)],
        )
        self.assertEqual(self.dash()['cobranza']['monto_total'], 11000.0 + 7777.0)  # consolidado

    def test_pendiente_no_cuenta_en_la_cobranza(self):
        self.tramite(A, 1000, fecha=HOY - timedelta(days=10), estatus_pago='PENDIENTE')
        c = self.dash(A)['cobranza']
        self.assertEqual((c['monto_total'], c['total_tramites'], c['no_pagada']['monto']), (0.0, 0, 0.0))
        self.assertEqual(c['top_clientes'], [])
        # y al cambiar su estatus de pago a NO PAGADA, entra
        Tramite.objects.update(estatus_pago='NO PAGADA')
        self.assertEqual(self.dash(A)['cobranza']['monto_total'], 1000.0)

    # ---------- detalle de la cobranza por tramo de antigüedad ----------
    def _escenario_cobranza(self):
        d = lambda dias: HOY - timedelta(days=dias)
        t = {}
        t['a'] = self.tramite(A, 1000, fecha=d(10), estatus_pago='NO PAGADA', cliente=1)
        t['b'] = self.tramite(A, 500, fecha=d(30), estatus_pago='SE MANDÓ RECIBO', cliente=2)     # límite 0–30
        t['c'] = self.tramite(A, 2000, fecha=d(31), estatus_pago='SE MANDÓ RECIBO', cliente=2)    # límite 31–90
        t['d'] = self.tramite(A, 3000, fecha=d(91), estatus_pago='NO PAGADA', cliente=1)          # límite 91–180
        t['e'] = self.tramite(A, 4500, fecha=d(181), estatus_pago='NO PAGADA', cliente=3)         # límite > 180
        t['f'] = self.tramite(A, 700, fecha=d(90), estatus_pago='NO PAGADA', cliente=4)           # límite 31–90
        # no cuentan:
        self.tramite(A, 9999, fecha=d(10), estatus_pago='PENDIENTE')
        self.tramite(A, 9999, fecha=d(10), estatus_pago='PAGADA')
        self.tramite(A, 9999, fecha=d(10), estatus_pago='NO PAGADA', mov=self.mov_fuera)
        t['otra'] = self.tramite(B, 7777, fecha=d(10), estatus_pago='NO PAGADA', cliente=9)       # otra afianzadora
        return t

    def test_el_detalle_de_cada_tramo_cuadra_con_su_barra(self):
        t = self._escenario_cobranza()
        resumen = {x['clave']: x for x in self.dash(A)['cobranza']['antiguedad']}
        esperado = {'0-30': {t['a'].folio, t['b'].folio}, '31-90': {t['c'].folio, t['f'].folio},
                    '91-180': {t['d'].folio}, 'mas-180': {t['e'].folio}}
        for clave, folios in esperado.items():
            det = detalle_cobranza(clave, A, HOY)
            self.assertEqual({x['folio'] for x in det['tramites']}, folios, clave)
            self.assertEqual(det['total_tramites'], resumen[clave]['tramites'], clave)
            self.assertEqual(det['monto_total'], resumen[clave]['monto'], clave)                       # la lista suma lo que dice la barra
            self.assertEqual(round(sum(x['prima_total'] for x in det['tramites']), 2), resumen[clave]['monto'], clave)
            self.assertFalse(det['truncado'])

    def test_los_cuatro_tramos_juntos_son_toda_la_cobranza(self):
        self._escenario_cobranza()
        cobranza = self.dash(A)['cobranza']
        todos = [x['folio'] for clave in ('0-30', '31-90', '91-180', 'mas-180') for x in detalle_cobranza(clave, A, HOY)['tramites']]
        self.assertEqual(len(todos), len(set(todos)), 'un trámite no puede estar en dos tramos')
        self.assertEqual(len(todos), cobranza['total_tramites'])

    def test_el_detalle_trae_los_datos_de_cada_tramite_y_va_de_mayor_a_menor_monto(self):
        t = self._escenario_cobranza()
        Tramite.objects.filter(pk=t['c'].pk).update(cliente_nombre='CLIENTE DOS SA', afianzadora_nombre='ASERTA')
        det = detalle_cobranza('31-90', A, HOY)
        self.assertEqual([x['folio'] for x in det['tramites']], [t['c'].folio, t['f'].folio])         # 2,000 y luego 700
        fila = det['tramites'][0]
        self.assertEqual((fila['cliente_nombre'], fila['afianzadora_nombre'], fila['estatus_pago'], fila['prima_total']),
                         ('CLIENTE DOS SA', 'ASERTA', 'SE MANDÓ RECIBO', 2000.0))
        self.assertEqual((fila['fecha'], fila['dias']), ((HOY - timedelta(days=31)).isoformat(), 31))
        self.assertEqual(fila['movimiento_nombre'], self.mov.nombre)
        self.assertEqual(det['tramo'], {'clave': '31-90', 'etiqueta': '31–90 días'})
        self.assertEqual(det['corte'], HOY.isoformat())

    def test_el_detalle_respeta_la_afianzadora_y_las_reglas_de_la_cobranza(self):
        t = self._escenario_cobranza()
        self.assertEqual([x['folio'] for x in detalle_cobranza('0-30', B, HOY)['tramites']], [t['otra'].folio])
        todas = {x['folio'] for x in detalle_cobranza('0-30', None, HOY)['tramites']}
        self.assertEqual(todas, {t['a'].folio, t['b'].folio, t['otra'].folio})                          # sin PENDIENTE, PAGADA ni otros movimientos

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP'])
    def test_el_detalle_tampoco_incluye_a_los_agentes_ignorados(self):
        t = self._escenario_cobranza()
        Tramite.objects.filter(pk=t['a'].pk).update(agente_nombre='RBG-PP')
        self.assertEqual({x['folio'] for x in detalle_cobranza('0-30', A, HOY)['tramites']}, {t['b'].folio})

    def test_un_tramo_sin_tramites_devuelve_lista_vacia(self):
        det = detalle_cobranza('mas-180', A, HOY)
        self.assertEqual((det['tramites'], det['total_tramites'], det['monto_total'], det['truncado']), ([], 0, 0.0, False))

    def test_detalle_con_prima_vacia_queda_al_final_y_no_falla(self):
        t = self._escenario_cobranza()
        Tramite.objects.filter(pk=t['a'].pk).update(prima_total=None)
        det = detalle_cobranza('0-30', A, HOY)
        self.assertEqual([x['folio'] for x in det['tramites']], [t['b'].folio, t['a'].folio])         # el que no tiene prima, al final
        self.assertEqual(det['tramites'][1]['prima_total'], 0.0)
        self.assertEqual(det['monto_total'], 500.0)

    def test_si_hay_demasiados_se_muestran_los_de_mayor_monto_y_se_avisa(self):
        for i in range(5):
            self.tramite(A, 100 * (i + 1), fecha=HOY - timedelta(days=5), estatus_pago='NO PAGADA')
        with patch('saga.dashboard_fianzas.MAX_DETALLE_COBRANZA', 3):
            det = detalle_cobranza('0-30', A, HOY)
        self.assertEqual((det['truncado'], det['limite'], det['total_tramites'], det['monto_total']), (True, 3, 5, 1500.0))
        self.assertEqual([x['prima_total'] for x in det['tramites']], [500.0, 400.0, 300.0])           # los de mayor monto

    def test_api_del_detalle_de_cobranza(self):
        t = self._escenario_cobranza()
        url = reverse('saga:dashboard-cobranza-detalle')
        from rest_framework.test import APIClient
        self.assertIn(APIClient().get(url + '?tramo=0-30').status_code, (401, 403))
        self.client.force_authenticate(self.user)
        with patch('django.utils.timezone.localdate', return_value=HOY):
            r = self.client.get(url + '?tramo=31-90&afianzadora_id=1')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual({x['folio'] for x in r.data['tramites']}, {t['c'].folio, t['f'].folio})
        self.assertEqual(set(r.data), {'tramo', 'corte', 'afianzadora_id', 'total_tramites', 'monto_total', 'limite', 'truncado', 'tramites'})
        for query in ['', '?tramo=', '?tramo=500', '?tramo=0-30&afianzadora_id=abc']:
            with self.subTest(query):
                self.assertEqual(self.client.get(url + query).status_code, 400)

    def test_el_resumen_trae_la_clave_de_cada_tramo(self):
        self.assertEqual([x['clave'] for x in self.dash(A)['cobranza']['antiguedad']], ['0-30', '31-90', '91-180', 'mas-180'])

    # ---------- compromisos de pago: trámites en estatus 18 y NO PAGADA ----------
    def _estatus_compromiso(self):
        return Estatus.objects.get_or_create(id=ESTATUS_COMPROMISO_PAGO, defaults={'nombre': 'TERMINADO/COMPROMISO TEST'})[0]

    def test_compromisos_son_los_tramites_en_estatus_18_y_no_pagada(self):
        comp = self._estatus_compromiso()
        terminado, _ = Estatus.objects.get_or_create(nombre='TERMINADO')
        self.tramite(A, 3130, date(2026, 5, 1), estatus=comp, estatus_pago='NO PAGADA', cliente=1)
        self.tramite(A, 6207, date(2026, 5, 2), estatus=comp, estatus_pago='NO PAGADA', cliente=2)
        # no cuentan:
        self.tramite(A, 800, date(2026, 5, 3), estatus=comp, estatus_pago='PAGADA')
        self.tramite(A, 800, date(2026, 5, 3), estatus=comp, estatus_pago='PENDIENTE')
        self.tramite(A, 800, date(2026, 5, 3), estatus=comp, estatus_pago='SE MANDÓ RECIBO')
        self.tramite(A, 900, date(2026, 5, 4), estatus=terminado, estatus_pago='NO PAGADA')     # otro estatus (TERMINADO)
        self.tramite(A, 900, date(2026, 5, 4), estatus=self.estatus, estatus_pago='NO PAGADA')  # otro estatus
        self.tramite(B, 100, date(2026, 5, 5), estatus=comp, estatus_pago='NO PAGADA')          # otra afianzadora

        c = self.dash(A)['compromisos']
        self.assertEqual(c['abiertos'], 2)
        self.assertEqual(c['monto_abierto'], 3130.0 + 6207.0)
        self.assertEqual({i['monto'] for i in c['listado_abiertos']}, {3130.0, 6207.0})
        self.assertEqual(self.dash()['compromisos']['abiertos'], 3)                 # consolidado: suma también el de B
        self.assertEqual(self.dash(B)['compromisos']['abiertos'], 1)
        for viejo in ('registrados', 'cumplidos', 'monto_registrado'):
            self.assertNotIn(viejo, c)                                              # ya no vienen de los registros de compromisos

    def test_el_listado_trae_las_observaciones_de_pago(self):
        comp = self._estatus_compromiso()
        t = self.tramite(A, 3130, date(2026, 5, 1), estatus=comp, estatus_pago='NO PAGADA', cliente=1)
        sin_obs = self.tramite(A, 500, date(2026, 5, 2), estatus=comp, estatus_pago='NO PAGADA')        # sin cliente ni observaciones
        Tramite.objects.filter(pk=t.pk).update(observaciones_pago='PAGA EL 30/11 CON TRANSFERENCIA',
                                               cliente_nombre='CLIENTE UNO', afianzadora_nombre='ASERTA')
        items = {i['folio']: i for i in self.dash(A)['compromisos']['listado_abiertos']}
        self.assertEqual(items[t.folio]['observaciones_pago'], 'PAGA EL 30/11 CON TRANSFERENCIA')
        self.assertEqual((items[t.folio]['cliente_nombre'], items[t.folio]['afianzadora_nombre'], items[t.folio]['monto']),
                         ('CLIENTE UNO', 'ASERTA', 3130.0))
        self.assertEqual(items[sin_obs.folio]['observaciones_pago'], '')              # vacío, no "None"
        self.assertEqual(items[sin_obs.folio]['cliente_nombre'], 'Sin cliente')

    def test_vencimiento_opcional_si_el_tramite_tiene_un_compromiso_abierto(self):
        comp = self._estatus_compromiso()
        a = self.tramite(A, 3130, date(2026, 5, 1), estatus=comp, estatus_pago='NO PAGADA')
        b = self.tramite(A, 6207, date(2026, 5, 2), estatus=comp, estatus_pago='NO PAGADA')
        sin = self.tramite(A, 9000, date(2026, 5, 3), estatus=comp, estatus_pago='NO PAGADA')       # sin compromiso registrado
        chico = self.tramite(A, 100, date(2026, 5, 4), estatus=comp, estatus_pago='NO PAGADA')
        self.compromiso(a, HOY + timedelta(days=2))
        self.compromiso(a, HOY + timedelta(days=9))                                  # el más próximo del trámite es el de +2
        self.compromiso(b, HOY - timedelta(days=3))                                  # vencido
        self.compromiso(chico, HOY + timedelta(days=30), completado=True)            # cumplido: no cuenta

        c = self.dash(A)['compromisos']
        # primero los que tienen vencimiento (el más próximo arriba) y después el resto, de mayor a menor monto
        self.assertEqual([i['folio'] for i in c['listado_abiertos']], [b.folio, a.folio, sin.folio, chico.folio])
        venc, prox, sin_fecha, _ = c['listado_abiertos']
        self.assertEqual((venc['vencido'], venc['dias_para_vencer']), (True, -3))
        self.assertEqual((prox['vencido'], prox['dias_para_vencer'], prox['fecha_vencimiento']),
                         (False, 2, (HOY + timedelta(days=2)).isoformat()))
        self.assertEqual((sin_fecha['fecha_vencimiento'], sin_fecha['dias_para_vencer'], sin_fecha['vencido']), (None, None, False))
        self.assertEqual(c['proximos_vencimientos'],
                         [(HOY - timedelta(days=3)).isoformat(), (HOY + timedelta(days=2)).isoformat()])
        self.assertEqual(c['abiertos'], 4)                                           # el compromiso no cambia cuáles trámites cuentan

    def test_compromisos_ignoran_anulaciones_y_agentes_ignorados(self):
        comp = self._estatus_compromiso()
        anulacion, _ = Movimiento.objects.get_or_create(id=MOVIMIENTOS_ANULACION[0], defaults={'nombre': 'ANULACIÓN TEST'})
        normal = self.tramite(A, 100, date(2026, 5, 1), estatus=comp, estatus_pago='NO PAGADA')
        self.tramite(A, 900, date(2026, 5, 2), estatus=comp, estatus_pago='NO PAGADA', mov=anulacion)
        c = self.dash(A)['compromisos']
        self.assertEqual([i['folio'] for i in c['listado_abiertos']], [normal.folio])
        self.assertEqual((c['abiertos'], c['monto_abierto']), (1, 100.0))

    def test_listado_de_compromisos_tiene_tope_y_avisa(self):
        comp = self._estatus_compromiso()
        for i in range(5):
            self.tramite(A, 100 * (i + 1), date(2026, 5, 1 + i), estatus=comp, estatus_pago='NO PAGADA')
        with patch('saga.dashboard_fianzas.MAX_COMPROMISOS_LISTADOS', 3):
            c = self.dash(A)['compromisos']
        self.assertEqual((c['abiertos'], c['monto_abierto'], len(c['listado_abiertos']), c['truncado'], c['limite_listado']),
                         (5, 1500.0, 3, True, 3))                                    # los totales son de todos, la lista se recorta
        self.assertEqual([i['monto'] for i in c['listado_abiertos']], [500.0, 400.0, 300.0])

    def test_el_estatus_de_compromiso_se_puede_cambiar_en_settings(self):
        comp = self._estatus_compromiso()
        otro = Estatus.objects.create(nombre='OTRO ESTATUS DE COMPROMISO')
        self.tramite(A, 100, date(2026, 5, 1), estatus=comp, estatus_pago='NO PAGADA')
        self.tramite(A, 700, date(2026, 5, 2), estatus=otro, estatus_pago='NO PAGADA')
        self.assertEqual(self.dash(A)['compromisos']['monto_abierto'], 100.0)
        with override_settings(SAGA_ESTATUS_COMPROMISO_PAGO=otro.id):                # otra base de datos con otro id
            self.assertEqual(self.dash(A)['compromisos']['monto_abierto'], 700.0)

    def test_sin_compromisos_el_bloque_sale_vacio(self):
        c = self.dash(A)['compromisos']
        self.assertEqual((c['abiertos'], c['monto_abierto'], c['listado_abiertos'], c['proximos_vencimientos'], c['truncado']),
                         (0, 0.0, [], [], False))

    # ---------- resumen por afianzadora ----------
    def _legacy(self, *filas):
        self.legacy.return_value = [
            {'id': i, 'nombre': n, 'meta_general': m, 'estatus': '1'} for i, n, m in filas
        ]

    def tramite_nombrado(self, afi, nombre, prima, fecha_termino, tipo=None):
        t = self.tramite(afi, prima, fecha_termino, tipo=tipo)
        Tramite.objects.filter(pk=t.pk).update(afianzadora_nombre=nombre)
        return t

    def test_resumen_por_afianzadora(self):
        self._legacy((A, 'ASERTA LEGACY', 10_000_000), (B, 'LIBERTY LEGACY', 0))
        self.tramite_nombrado(A, 'ASERTA', 3000, date(2026, 1, 10), tipo=self.t1)
        self.tramite_nombrado(A, 'ASERTA', 2000, date(2026, 2, 10), tipo=self.t1)
        self.tramite_nombrado(B, 'LIBERTY', 9000, date(2026, 3, 10), tipo=self.t2)
        self.tramite_nombrado(None, None, 500, date(2026, 4, 10))        # sin afianzadora
        self.meta(A, 'ASERTA', 20_000, [(self.t1, 100)])

        d = self.dash()
        filas = d['periodo']['resumen_afianzadoras']

        self.assertEqual([f['nombre'] for f in filas], ['LIBERTY', 'ASERTA', 'Sin afianzadora'])  # por venta desc
        # el resumen siempre cuadra con el total de ventas
        self.assertEqual(sum(f['venta'] for f in filas), d['ventas']['total_prima'])

        aserta = filas[1]
        self.assertEqual((aserta['afianzadora_id'], aserta['venta'], aserta['tramites']), (A, 5000.0, 2))
        self.assertEqual(aserta['meta_general'], 10_000_000.0)
        self.assertEqual(aserta['avance_meta_general_pct'], 0.1)
        self.assertEqual(aserta['meta_general_periodo'], 10_000_000.0)   # año completo: sin prorrateo
        self.assertEqual(aserta['meta_conversion'], 20_000.0)
        self.assertEqual(aserta['conversion_aceptado'], 5000.0)
        self.assertEqual(aserta['conversion_pct'], 25.0)

        liberty = filas[0]
        self.assertIsNone(liberty['meta_general'])          # meta 0 en legacy = sin meta
        self.assertIsNone(liberty['avance_meta_general_pct'])
        self.assertIsNone(liberty['meta_conversion'])        # sin meta de conversión
        self.assertEqual(filas[2]['nombre'], 'Sin afianzadora')

    def test_resumen_incluye_afianzadora_con_meta_pero_sin_ventas(self):
        self.meta(B, 'LIBERTY', 1000, [(self.t2, 100)])
        filas = self.dash()['periodo']['resumen_afianzadoras']
        self.assertEqual(len(filas), 1)
        self.assertEqual((filas[0]['afianzadora_id'], filas[0]['nombre'], filas[0]['venta'], filas[0]['tramites']),
                         (B, 'LIBERTY', 0.0, 0))
        self.assertEqual(filas[0]['conversion_pct'], 0.0)

    def test_resumen_filtrado_por_afianzadora(self):
        self.tramite_nombrado(A, 'ASERTA', 100, date(2026, 1, 10))
        self.tramite_nombrado(B, 'LIBERTY', 200, date(2026, 1, 11))
        filas = self.dash(A)['periodo']['resumen_afianzadoras']
        self.assertEqual([f['afianzadora_id'] for f in filas], [A])

    def test_si_la_bd_legacy_falla_el_dashboard_sigue_sin_meta_general(self):
        self.legacy.side_effect = RuntimeError('legacy caída')
        self.tramite_nombrado(A, 'ASERTA', 700, date(2026, 1, 10))
        d = self.dash()
        self.assertEqual(d['ventas']['total_prima'], 700.0)
        fila = d['periodo']['resumen_afianzadoras'][0]
        self.assertEqual(fila['venta'], 700.0)
        self.assertIsNone(fila['meta_general'])
        self.assertIsNone(fila['avance_meta_general_pct'])

    def test_nunca_se_consulta_la_bd_real_en_estas_pruebas(self):
        self.dash()
        self.assertTrue(self.legacy.called)   # se llamó al simulacro, no al MySQL real

    # ---------- periodo: rango de fechas (gráfica general, total, resumen y Excel) ----------
    def test_sin_rango_el_periodo_es_el_anio_completo(self):
        self.tramite(A, 100, date(2026, 1, 10))
        self.tramite(A, 50, date(2026, 12, 30))
        self.tramite(A, 999, date(2025, 12, 31))     # otro año: fuera
        p = self.dash(A)['periodo']
        self.assertEqual((p['desde'], p['hasta'], p['personalizado']), ('2026-01-01', '2026-12-31', False))
        self.assertEqual(p['total_prima'], 150.0)
        self.assertEqual(p['total_prima'], self.dash(A)['ventas']['total_prima'])   # mismo número que el KPI anual
        self.assertEqual(len(p['serie_mensual']['meses']), 12)

    def test_rango_personalizado_filtra_total_serie_y_resumen(self):
        self.tramite_nombrado(A, 'ASERTA', 100, date(2026, 2, 28))     # fuera (antes)
        self.tramite_nombrado(A, 'ASERTA', 200, date(2026, 3, 1))      # límite inicial: entra
        self.tramite_nombrado(A, 'ASERTA', 300, date(2026, 5, 15))
        self.tramite_nombrado(B, 'LIBERTY', 400, date(2026, 6, 30))    # límite final: entra
        self.tramite_nombrado(B, 'LIBERTY', 500, date(2026, 7, 1))     # fuera (después)

        d = self.dash(desde=date(2026, 3, 1), hasta=date(2026, 6, 30))
        p = d['periodo']
        self.assertTrue(p['personalizado'])
        self.assertEqual((p['total_prima'], p['total_tramites']), (900.0, 3))
        self.assertEqual([m['mes'] for m in p['serie_mensual']['meses']], ['2026-03', '2026-04', '2026-05', '2026-06'])
        self.assertEqual([m['etiqueta'] for m in p['serie_mensual']['meses']], ['Mar', 'Abr', 'May', 'Jun'])

        claves = {a['nombre']: a['clave'] for a in p['serie_mensual']['afianzadoras']}
        self.assertEqual(set(claves), {'ASERTA', 'LIBERTY'})
        valores = {m['mes']: m['valores'] for m in p['serie_mensual']['meses']}
        self.assertEqual(valores['2026-03'][claves['ASERTA']], 200.0)
        self.assertEqual(valores['2026-04'][claves['ASERTA']], 0.0)              # mes sin ventas: cero, no hueco
        self.assertEqual(valores['2026-06'][claves['LIBERTY']], 400.0)

        # la serie, el resumen y el total siempre cuadran
        total_serie = sum(v for m in p['serie_mensual']['meses'] for v in m['valores'].values())
        self.assertEqual(total_serie, p['total_prima'])
        self.assertEqual(sum(f['venta'] for f in p['resumen_afianzadoras']), p['total_prima'])

    def test_el_rango_no_cambia_los_bloques_anuales(self):
        self.meta(A, 'A', 12_000_000, [(self.t1, 100)])
        self.tramite(A, 1000, date(2026, 1, 15), tipo=self.t1)
        self.tramite(A, 2000, date(2026, 8, 15), tipo=self.t1)
        completo, rango = self.dash(A), self.dash(A, desde=date(2026, 8, 1), hasta=date(2026, 8, 31))
        self.assertEqual(rango['periodo']['total_prima'], 2000.0)
        self.assertEqual(rango['ventas'], completo['ventas'])              # KPI anual intacto
        self.assertEqual(rango['convencion'], completo['convencion'])      # alcance de conversión anual intacto
        self.assertEqual(rango['cobranza'], completo['cobranza'])

    def test_meta_general_se_prorratea_al_rango(self):
        self._legacy((A, 'ASERTA', 3_650_000))
        self.tramite_nombrado(A, 'ASERTA', 100_000, date(2026, 1, 15))
        # 1 ene - 30 jun 2026 = 181 días de 365
        fila = self.dash(desde=date(2026, 1, 1), hasta=date(2026, 6, 30))['periodo']['resumen_afianzadoras'][0]
        self.assertEqual(fila['meta_general'], 3_650_000.0)
        self.assertEqual(fila['meta_general_periodo'], round(3_650_000 * 181 / 365, 2))
        self.assertEqual(fila['avance_meta_general_pct'], round(100_000 / (3_650_000 * 181 / 365) * 100, 1))

    def test_rango_que_cruza_anios_etiqueta_con_el_anio_y_prorratea_por_anio(self):
        self._legacy((A, 'ASERTA', 1_000_000))
        self.tramite_nombrado(A, 'ASERTA', 10, date(2025, 12, 5))
        self.tramite_nombrado(A, 'ASERTA', 20, date(2026, 1, 5))
        p = self.dash(desde=date(2025, 12, 1), hasta=date(2026, 1, 31))['periodo']
        self.assertEqual([m['etiqueta'] for m in p['serie_mensual']['meses']], ['Dic 2025', 'Ene 2026'])
        self.assertEqual(p['total_prima'], 30.0)
        esperado = 1_000_000 * (31 / 365 + 31 / 365)     # diciembre 2025 + enero 2026
        self.assertAlmostEqual(p['resumen_afianzadoras'][0]['meta_general_periodo'], esperado, delta=0.01)

    def test_rango_sin_ventas_devuelve_ceros_y_series_vacias(self):
        p = self.dash(desde=date(2026, 3, 1), hasta=date(2026, 3, 31))['periodo']
        self.assertEqual((p['total_prima'], p['total_tramites']), (0.0, 0))
        self.assertEqual(p['serie_mensual']['afianzadoras'], [])
        self.assertEqual(len(p['serie_mensual']['meses']), 1)

    def test_tramites_sin_afianzadora_aparecen_en_la_serie(self):
        self.tramite_nombrado(None, None, 70, date(2026, 3, 1))
        serie = self.dash()['periodo']['serie_mensual']
        self.assertEqual(serie['afianzadoras'], [{'clave': 'sin', 'nombre': 'Sin afianzadora'}])
        self.assertEqual(serie['meses'][2]['valores']['sin'], 70.0)

    def test_api_valida_el_rango(self):
        self.client.force_authenticate(self.user)
        url = reverse('saga:dashboard-fianzas')
        r = self.client.get(url + '?fecha_inicio=2026-03-01&fecha_fin=2026-06-30')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data['periodo']['desde'], r.data['periodo']['personalizado']), ('2026-03-01', True))
        for query in ['?fecha_inicio=2026-03-01',                              # falta la final
                      '?fecha_fin=2026-03-01',                                 # falta la inicial
                      '?fecha_inicio=01/03/2026&fecha_fin=2026-06-30',         # formato inválido
                      '?fecha_inicio=2026-06-30&fecha_fin=2026-03-01',         # invertido
                      '?fecha_inicio=2000-01-01&fecha_fin=2026-03-01']:        # demasiado largo
            with self.subTest(query):
                self.assertEqual(self.client.get(url + query).status_code, 400)

    # ---------- agentes ignorados ----------
    def _con_agente(self, tramite, nombre):
        # Como en los datos reales: todos los agentes comparten agente_id = 1
        Tramite.objects.filter(pk=tramite.pk).update(agente_id=1 if nombre else None, agente_nombre=nombre)
        return tramite

    def _escenario_agentes(self):
        """'RBG-PP' es el que se ignora; 'RBG', 'RBG (FELIPE)' y los trámites sin agente se conservan."""
        comp = self._estatus_compromiso()
        self.meta(A, 'A', 10_000, [(self.t1, 100)])
        kw = dict(tipo=self.t1, estatus=comp, estatus_pago='NO PAGADA')
        sin_agente = self._con_agente(self.tramite(A, 1000, date(2026, 3, 1), **kw), None)
        rbg = self._con_agente(self.tramite(A, 500, date(2026, 3, 2), **kw), 'RBG')
        felipe = self._con_agente(self.tramite(A, 200, date(2026, 3, 3), **kw), 'RBG (FELIPE)')
        ignorado = self._con_agente(self.tramite(A, 9000, date(2026, 3, 4), **kw), 'RBG-PP')
        return sin_agente, rbg, felipe, ignorado

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP'])
    def test_agente_excluido_se_ignora_en_todas_las_cifras(self):
        self._escenario_agentes()
        d = self.dash(A)
        self.assertEqual(d['ventas']['total_prima'], 1700.0)
        self.assertEqual(d['ventas']['total_tramites'], 3)
        self.assertEqual(d['convencion']['avance'], 1700.0)
        self.assertEqual(d['periodo']['total_prima'], 1700.0)
        self.assertEqual(d['periodo']['resumen_afianzadoras'][0]['venta'], 1700.0)
        self.assertEqual(sum(v for m in d['periodo']['serie_mensual']['meses'] for v in m['valores'].values()), 1700.0)
        self.assertEqual(d['tramites_analizados'], 3)
        self.assertEqual(d['cobranza']['monto_total'], 1700.0)
        self.assertEqual(d['cobranza']['total_tramites'], 3)
        self.assertEqual(d['compromisos']['abiertos'], 3)
        self.assertEqual(d['compromisos']['monto_abierto'], 1700.0)

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP'])
    def test_solo_se_ignora_el_nombre_exacto(self):
        # RBG y RBG (FELIPE) comparten agente_id con RBG-PP, pero deben conservarse
        sin_agente, rbg, felipe, ignorado = self._escenario_agentes()
        from .metas_views import tramites_para_ventas
        folios = set(tramites_para_ventas().values_list('folio', flat=True))
        self.assertEqual(folios, {sin_agente.folio, rbg.folio, felipe.folio})
        self.assertNotIn(ignorado.folio, folios)

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['rbg-pp  '])
    def test_ignorar_no_distingue_mayusculas_ni_espacios_de_la_configuracion(self):
        self._escenario_agentes()
        self.assertEqual(self.dash(A)['ventas']['total_prima'], 1700.0)

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP'])
    def test_los_tramites_sin_agente_se_conservan(self):
        self._escenario_agentes()
        sin_agente = Tramite.objects.get(agente_nombre__isnull=True, afianzadora_id=A)
        self.assertIsNone(sin_agente.agente_nombre)
        self.assertEqual(self.dash(A)['ventas']['total_prima'], 1700.0)    # incluye los 1000 del trámite sin agente

    def test_sin_configuracion_no_se_ignora_a_nadie(self):
        self._escenario_agentes()
        d = self.dash(A)
        self.assertEqual(d['ventas']['total_prima'], 10700.0)
        self.assertEqual(d['compromisos']['abiertos'], 4)

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP', 'RBG (FELIPE)'])
    def test_se_pueden_ignorar_varios_agentes(self):
        self._escenario_agentes()
        self.assertEqual(self.dash(A)['ventas']['total_prima'], 1500.0)

    @override_settings(SAGA_AGENTES_EXCLUIDOS=[1])
    def test_un_numero_en_la_configuracion_no_borra_a_todos_los_agentes(self):
        # Error típico: poner el agente_id. Como nadie se llama "1", no debe quitar nada.
        self._escenario_agentes()
        self.assertEqual(self.dash(A)['ventas']['total_prima'], 10700.0)

    @override_settings(SAGA_AGENTES_EXCLUIDOS=['RBG-PP'])
    def test_el_endpoint_de_avance_tambien_ignora_al_agente(self):
        self._escenario_agentes()
        self.client.force_authenticate(self.user)
        r = self.client.get(reverse('saga:meta-conversion-avance') + '?anio=2026&afianzadora_id=1')
        self.assertEqual(r.data['afianzadoras'][0]['total_aceptado'], 1700.0)

    # ---------- API ----------
    def test_api(self):
        self.meta(A, 'A', 1000, [(self.t1, 100)])
        self.tramite(A, 100, date(2026, 3, 1), tipo=self.t1)
        url = reverse('saga:dashboard-fianzas')

        self.assertIn(self.client.get(url).status_code, (401, 403))     # exige sesión

        self.client.force_authenticate(self.user)
        with patch('django.utils.timezone.localdate', return_value=HOY):
            r = self.client.get(url + '?anio=2026&afianzadora_id=1')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(set(r.data), {'anio', 'corte', 'afianzadora_id', 'tramites_analizados', 'ventas',
                                       'convencion', 'periodo', 'cobranza', 'compromisos'})
        self.assertEqual(r.data['corte'], '2026-10-21')
        self.assertEqual(r.data['afianzadora_id'], 1)
        self.assertEqual(r.data['convencion']['avance'], 100.0)

        self.assertEqual(self.client.get(url + '?afianzadora_id=abc').status_code, 400)
        self.assertEqual(self.client.get(url + '?anio=abc').status_code, 400)
        self.assertIsNone(self.client.get(url).data['afianzadora_id'])   # sin parámetro = todas