# rpp/tests.py
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.conf import settings
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
import shutil
import tempfile
from unittest import mock

from django.core.files.storage import FileSystemStorage, default_storage

from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from .correo import ErrorEnvioCorreo, render
from .models import (AfianzadoraRPP, CostoMunicipioRPP, EstadoRPP, MunicipioRPP, OficinaRPP,
                     LoteRPP, TiempoEntregaRPP, TipoTramiteRPP, TramiteRPP)

PDF = b'%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF'
XML = b'<?xml version="1.0"?><cfdi:Comprobante xmlns:cfdi="x"/>'
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 20


def filas(resp):
    """Las listas pueden venir paginadas ({results}) o como arreglo, según el proyecto."""
    d = resp.json()
    return d['results'] if isinstance(d, dict) else d


def pdf(n='a.pdf'):
    return SimpleUploadedFile(n, PDF, content_type='application/pdf')


def xml(n='f.xml', data=XML):
    return SimpleUploadedFile(n, data, content_type='text/xml')


_TMP_MEDIA = tempfile.mkdtemp(prefix='rpp_tests_')

# Los tests nunca deben tocar el storage real (S3/R2): usan una carpeta temporal.
_STORAGES_TEST = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage',
                'OPTIONS': {'location': _TMP_MEDIA}},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}


@override_settings(STORAGES=_STORAGES_TEST)
class Base(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(_TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        # Los archivos del RPP pueden ir a un storage S3 propio ("rpp"): en pruebas, siempre carpeta temporal.
        campos = [(TramiteRPP, 'documento'), (TramiteRPP, 'certificado'), (LoteRPP, 'factura_pdf'),
                  (LoteRPP, 'factura_xml'), (LoteRPP, 'comprobante_pago')]
        for modelo, campo in campos:
            f = modelo._meta.get_field(campo)
            p = mock.patch.object(f, 'storage', FileSystemStorage(location=_TMP_MEDIA))
            p.start()
            self.addCleanup(p.stop)
        U = get_user_model()
        self.staff = U.objects.create_user('admin', password='x', is_staff=True)
        self.user = U.objects.create_user('op', password='x')
        self.client.force_authenticate(self.user)
        self.local = AfianzadoraRPP.objects.create(
            nombre='Local SA', es_local=True, correo='local@x.com', nombre_persona='Ana')
        self.foranea = AfianzadoraRPP.objects.create(
            nombre='Foranea SA', es_local=False, maneja_oficinas=True, correo='for@x.com',
            nombre_persona='Beto', plantilla_asunto='Hola {{nombre_persona}} {{folio_registral}}',
            plantilla_correo='Estimado {{nombre_persona}}: folio {{folio_registral}} de {{nombre_cliente}} en {{oficina}}.')
        self.oficina = OficinaRPP.objects.create(afianzadora=self.foranea, nombre='Centro')
        self.tipo = TipoTramiteRPP.objects.create(nombre='Certificado de gravamen', costo_base=Decimal('500'))
        self.normal = TiempoEntregaRPP.objects.create(tipo_tramite=self.tipo, nombre='Normal', dias=5)
        self.urgente = TiempoEntregaRPP.objects.create(tipo_tramite=self.tipo, nombre='Urgente', dias=1,
                                                       recargo=Decimal('150'))
        self.jal = EstadoRPP.objects.create(nombre='Jalisco')
        self.nay = EstadoRPP.objects.create(nombre='Nayarit')
        self.zapopan = MunicipioRPP.objects.create(estado=self.jal, nombre='Zapopan')
        self.tlaq = MunicipioRPP.objects.create(estado=self.jal, nombre='Tlaquepaque')
        self.zap_nay = MunicipioRPP.objects.create(estado=self.nay, nombre='Zapopan')
        CostoMunicipioRPP.objects.create(tipo_tramite=self.tipo, municipio=self.zapopan, costo=Decimal('700'))

    def datos(self, **kw):
        d = {'folio_registral': 'FR-1', 'nombre_cliente': 'Cliente', 'direccion': 'Calle 1',
             'estado': self.jal.id, 'municipio': self.zapopan.id, 'afianzadora': self.foranea.id,
             'oficina': self.oficina.id, 'tipo_tramite': self.tipo.id, 'tiempo_entrega': self.urgente.id}
        d.update(kw)
        return {k: v for k, v in d.items() if v is not None}

    def crear(self, **kw):
        r = self.client.post(reverse('rpp:tramite-list'), self.datos(**kw), format='multipart')
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()['id']

    def url(self, accion, pk):
        return reverse(f'rpp:lote-{accion}', args=[pk])

    def enviar(self, ids, facturas=True, **extra):
        """POST lotes/enviar/ con un certificado por trámite y (opcional) una factura."""
        data = {'tramites': list(ids)}
        for i in ids:
            data[f'certificado_{i}'] = pdf(f'c{i}.pdf')
        if facturas:
            data.update(factura_pdf=pdf('f.pdf'), factura_xml=xml())
        data.update(extra)
        data = {k: v for k, v in data.items() if v is not None}
        return self.client.post(reverse('rpp:lote-enviar'), data, format='multipart')

    def comprobante(self, lote_id, archivo=None):
        return self.client.post(self.url('subir-comprobante', lote_id),
                                {'comprobante_pago': archivo or SimpleUploadedFile('p.png', PNG)},
                                format='multipart')


class PreciosYCreacion(Base):
    def test_precio_municipio_mas_recargo(self):
        pk = self.crear()
        t = TramiteRPP.objects.get(pk=pk)
        self.assertEqual((t.costo_tramite, t.recargo_entrega, t.total), (700, 150, 850))
        self.assertTrue(t.costo_por_municipio)
        self.assertEqual(t.estatus, 'EN_PROCESO')

    def test_precio_respaldo_costo_base(self):
        pk = self.crear(municipio=self.tlaq.id, tiempo_entrega=self.normal.id)
        t = TramiteRPP.objects.get(pk=pk)
        self.assertEqual((t.costo_tramite, t.total), (500, 500))
        self.assertFalse(t.costo_por_municipio)

    def test_snapshot_no_cambia_si_se_edita_catalogo(self):
        pk = self.crear()
        self.urgente.recargo = Decimal('999'); self.urgente.save()
        self.assertEqual(TramiteRPP.objects.get(pk=pk).total, 850)

    def test_cliente_no_puede_fijar_total(self):
        pk = self.crear(total='1', estatus='TERMINADO')
        t = TramiteRPP.objects.get(pk=pk)
        self.assertEqual((t.total, t.estatus), (850, 'EN_PROCESO'))

    def test_oficina_obligatoria_si_maneja_oficinas(self):
        r = self.client.post(reverse('rpp:tramite-list'), self.datos(oficina=''), format='multipart')
        self.assertEqual(r.status_code, 400)
        self.assertIn('oficina', r.json())

    def test_oficina_se_limpia_si_no_maneja(self):
        pk = self.crear(afianzadora=self.local.id, oficina=self.oficina.id)
        self.assertIsNone(TramiteRPP.objects.get(pk=pk).oficina)

    def test_tiempo_de_otro_tramite_rechazado(self):
        otro = TipoTramiteRPP.objects.create(nombre='Otro', costo_base=1)
        r = self.client.post(reverse('rpp:tramite-list'), self.datos(tipo_tramite=otro.id), format='multipart')
        self.assertEqual(r.status_code, 400)
        self.assertIn('tiempo_entrega', r.json())

    def test_municipio_de_otro_estado_rechazado(self):
        r = self.client.post(reverse('rpp:tramite-list'), self.datos(municipio=self.zap_nay.id), format='multipart')
        self.assertEqual(r.status_code, 400)
        self.assertIn('municipio', r.json())

    def test_mismo_nombre_en_dos_estados_no_se_confunde(self):
        pk = self.crear(estado=self.nay.id, municipio=self.zap_nay.id)  # Zapopan, Nayarit: sin costo propio
        t = TramiteRPP.objects.get(pk=pk)
        self.assertEqual((t.costo_tramite, t.costo_por_municipio), (500, False))
        pk = self.crear()  # Zapopan, Jalisco
        self.assertEqual(TramiteRPP.objects.get(pk=pk).costo_tramite, 700)

    def test_cotizar(self):
        r = self.client.get(reverse('rpp:tramite-cotizar'), {
            'tipo_tramite': self.tipo.id, 'tiempo_entrega': self.urgente.id,
            'municipio': self.zapopan.id})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Decimal(r.json()['total']), 850)
        r = self.client.get(reverse('rpp:tramite-cotizar'), {'tipo_tramite': 999, 'tiempo_entrega': 1})
        self.assertEqual(r.status_code, 400)


class FlujoLocal(Base):
    def test_local_certificado_queda_en_espera_de_pago_y_comprobante_termina(self):
        pk = self.crear(afianzadora=self.local.id, oficina=None)
        r = self.enviar([pk], facturas=False)
        self.assertEqual(r.status_code, 200, r.content)
        t = TramiteRPP.objects.get(pk=pk)
        self.assertEqual((t.estatus, t.lote.estatus), ('EN_ESPERA_PAGO', 'EN_ESPERA_PAGO'))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['local@x.com'])
        self.assertEqual(len(mail.outbox[0].attachments), 1)
        self.assertEqual(self.comprobante(t.lote_id).status_code, 200)   # los locales también pagan
        t.refresh_from_db()
        self.assertEqual(t.estatus, 'TERMINADO')
        self.assertTrue(t.lote.comprobante_pago)

    def test_lote_local_varios_certificados_sin_factura(self):
        ids = [self.crear(afianzadora=self.local.id, oficina=None, folio_registral=f'L-{i}') for i in range(3)]
        r = self.enviar(ids, facturas=False)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(set(TramiteRPP.objects.values_list('estatus', flat=True)), {'EN_ESPERA_PAGO'})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(len(mail.outbox[0].attachments), 3)

    def test_local_con_factura_opcional_va_en_correo_aparte_al_correo_capturado(self):
        ids = [self.crear(afianzadora=self.local.id, oficina=None, folio_registral=f'L-{i}') for i in range(2)]
        r = self.enviar(ids, correo_factura='cliente@otro.com')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(mail.outbox), 2)
        certs, fact = mail.outbox
        self.assertEqual(certs.to, ['local@x.com'])
        self.assertEqual(len(certs.attachments), 2)                 # solo certificados
        self.assertEqual(fact.to, ['cliente@otro.com'])
        self.assertEqual(len(fact.attachments), 4)                  # 2 certificados + factura PDF y XML
        self.assertEqual(sum(a[0].startswith('L-') for a in fact.attachments), 2)
        lote = LoteRPP.objects.get()
        self.assertEqual((lote.correo_factura, lote.estatus), ('cliente@otro.com', 'EN_ESPERA_PAGO'))

    def test_local_con_factura_exige_correo_valido_y_ambos_archivos(self):
        pk = self.crear(afianzadora=self.local.id, oficina=None)
        for extra in ({}, {'correo_factura': 'no-es-correo'}):
            r = self.enviar([pk], **extra)
            self.assertEqual(r.status_code, 400)
            self.assertIn('correo_factura', r.json())
        r = self.enviar([pk], correo_factura='a@b.com', factura_xml=None)
        self.assertEqual(r.status_code, 400)
        self.assertIn('factura_xml', r.json())
        self.assertEqual((LoteRPP.objects.count(), len(mail.outbox)), (0, 0))

    def test_falla_el_correo_de_la_factura_local_deja_el_lote_pendiente(self):
        pk = self.crear(afianzadora=self.local.id, oficina=None)
        with mock.patch('rpp.views.enviar_factura', side_effect=ErrorEnvioCorreo('boom factura')):
            r = self.enviar([pk], correo_factura='a@b.com')
        self.assertEqual(r.status_code, 502)
        lote = LoteRPP.objects.get()
        self.assertEqual((lote.estatus, lote.error_envio), ('ENVIO_PENDIENTE', 'boom factura'))
        self.assertEqual(TramiteRPP.objects.get(pk=pk).estatus, 'EN_PROCESO')


class CorreoDeshabilitado(Base):
    def setUp(self):
        super().setUp()
        for a in (self.foranea, self.local):
            a.envia_correo = False
            a.save()

    def test_no_envia_correo_pero_avanza_y_exige_los_mismos_archivos(self):
        pk = self.crear()
        self.assertEqual(self.enviar([pk], factura_xml=None).status_code, 400)
        r = self.enviar([pk])
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(mail.outbox), 0)
        lote = LoteRPP.objects.get()
        self.assertEqual((lote.estatus, lote.correo_enviado_a), ('EN_ESPERA_PAGO', ''))
        self.assertIsNone(lote.fecha_envio_correo)
        self.assertEqual(self.comprobante(lote.pk).status_code, 200)
        self.assertEqual(TramiteRPP.objects.get(pk=pk).estatus, 'TERMINADO')

    def test_local_con_factura_tampoco_envia_correo(self):
        pk = self.crear(afianzadora=self.local.id, oficina=None)
        self.assertEqual(self.enviar([pk], correo_factura='a@b.com').status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_reenviar_no_aplica(self):
        lote_id = self.enviar([self.crear()]).json()['data']['id']
        self.assertEqual(self.client.post(self.url('reenviar-correo', lote_id)).status_code, 400)

    def test_el_correo_y_la_persona_solo_son_obligatorios_si_recibe_correos(self):
        self.client.force_authenticate(self.staff)
        url = reverse('rpp:afianzadora-list')
        base = {'nombre': 'Sin Correo SA', 'es_local': False, 'maneja_oficinas': False}
        self.assertEqual(self.client.post(url, {**base, 'envia_correo': False}, format='json').status_code, 201)
        r = self.client.post(url, {**base, 'nombre': 'Con Correo SA', 'envia_correo': True}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('correo', r.json())
        self.assertIn('nombre_persona', r.json())


class ParametrosFiscales(Base):
    def test_get_para_todos_put_solo_staff(self):
        url = reverse('rpp:parametros-fiscales')
        d = self.client.get(url).json()
        self.assertEqual((d['tasa_iva'], d['retencion_isr']), ('0.1600', '0.1000'))
        self.assertEqual(self.client.put(url, {'tasa_iva': '0.08'}, format='json').status_code, 403)
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.put(url, {'tasa_iva': '0.08'}, format='json').status_code, 200)
        self.assertEqual(self.client.get(url).json()['tasa_iva'], '0.0800')

    def test_valida_rango(self):
        self.client.force_authenticate(self.staff)
        r = self.client.put(reverse('rpp:parametros-fiscales'), {'tasa_iva': '16'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_cambiar_parametros_solo_afecta_lo_nuevo(self):
        viejo = self.crear(folio_registral='VIEJO')                      # IVA 16 %
        self.client.force_authenticate(self.staff)
        self.client.put(reverse('rpp:parametros-fiscales'),
                        {'tasa_iva': '0.08', 'retencion_isr': '0', 'retencion_iva': '0'}, format='json')
        self.client.force_authenticate(self.user)
        nuevo = self.crear(folio_registral='NUEVO')                      # IVA 8 %, sin retenciones
        d = lambda pk: self.client.get(reverse('rpp:tramite-detail', args=[pk])).json()
        self.assertEqual((d(viejo)['iva'], d(viejo)['neto']), ('136.00', '810.33'))
        self.assertEqual((d(nuevo)['iva'], d(nuevo)['neto']), ('68.00', '918.00'))
        # el lote guarda las tasas vigentes al enviar y calcula con ellas
        lote = self.enviar([nuevo]).json()['data']
        self.assertEqual((lote['desglose']['iva'], lote['desglose']['neto']), ('68.00', '918.00'))

    def test_cotizar_usa_los_parametros(self):
        self.client.force_authenticate(self.staff)
        self.client.put(reverse('rpp:parametros-fiscales'), {'retencion_isr': '0.05'}, format='json')
        d = self.client.get(reverse('rpp:tramite-cotizar'), {
            'tipo_tramite': self.tipo.id, 'tiempo_entrega': self.urgente.id, 'municipio': self.zapopan.id}).json()
        self.assertEqual(d['retencion_isr'], '42.50')


class ConfiguracionCorreo(Base):
    def _cfg(self, **datos):
        self.client.force_authenticate(self.staff)
        r = self.client.put(reverse('rpp:configuracion-correo'), datos, format='json')
        self.client.force_authenticate(self.user)
        return r

    def test_por_defecto_sale_html_con_el_remitente_de_settings(self):
        self.enviar([self.crear()])
        m = mail.outbox[0]
        self.assertEqual(m.from_email, settings.DEFAULT_FROM_EMAIL)
        self.assertEqual(m.reply_to, [])
        html = m.alternatives[0]
        self.assertEqual(html[1], 'text/html')
        self.assertIn('Estimado Beto', html[0])

    def test_remitente_reply_to_bcc_y_firma(self):
        r = self._cfg(remitente_nombre='Fianzas BC', remitente_correo='notificaciones@bc.com',
                      reply_to='fianzas@bc.com', bcc='archivo@bc.com',
                      firma_html='<p><b>Equipo de Fianzas</b><br><img src="https://bc.com/logo.png"></p>')
        self.assertEqual(r.status_code, 200, r.content)
        self.enviar([self.crear()])
        m = mail.outbox[0]
        self.assertEqual(m.from_email, 'Fianzas BC <notificaciones@bc.com>')
        self.assertEqual((m.reply_to, m.bcc), (['fianzas@bc.com'], ['archivo@bc.com']))
        html = m.alternatives[0][0]
        self.assertIn('<b>Equipo de Fianzas</b>', html)
        self.assertIn('https://bc.com/logo.png', html)
        self.assertTrue(html.index('Estimado Beto') < html.index('Equipo de Fianzas'))   # firma al final
        self.assertTrue(m.body.rstrip().endswith('Equipo de Fianzas'))              # texto plano sin etiquetas
        self.assertNotIn('<b>', m.body)

    def test_el_cuerpo_se_escapa_en_html(self):
        a = self.foranea
        a.plantilla_correo = 'Hola <script>alert(1)</script> {{nombre_persona}}'
        a.save()
        self.enviar([self.crear()])
        self.assertNotIn('<script>', mail.outbox[0].alternatives[0][0])

    def test_el_correo_de_factura_local_tambien_lleva_firma_y_remitente(self):
        self._cfg(remitente_correo='n@bc.com', firma_html='<i>Firma</i>')
        self.enviar([self.crear(afianzadora=self.local.id, oficina=None)], correo_factura='x@y.com')
        fact = mail.outbox[1]
        self.assertEqual((fact.from_email, fact.to), ('n@bc.com', ['x@y.com']))
        self.assertIn('<i>Firma</i>', fact.alternatives[0][0])

    def test_solo_staff_cambia_y_valida(self):
        url = reverse('rpp:configuracion-correo')
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.put(url, {'bcc': 'a@b.com'}, format='json').status_code, 403)
        self.assertEqual(self._cfg(firma_html='<script>x</script>').status_code, 400)
        self.assertEqual(self._cfg(firma_html='<img src=x onerror=alert(1)>').status_code, 400)
        self.assertEqual(self._cfg(reply_to='no-es-correo').status_code, 400)


class Fiscal(Base):
    def test_formula_del_excel_2200(self):
        from decimal import Decimal as D
        from .precios import desglose_fiscal
        d = desglose_fiscal(2200)
        self.assertEqual((d['iva'], d['total_factura'], d['retencion_isr'], d['retencion_iva'],
                          d['total_retenciones'], d['neto']),
                         (D('352.00'), D('2552.00'), D('220.00'), D('234.67'), D('454.67'), D('2097.33')))

    def test_el_tramite_guarda_bruto_y_neto(self):
        pk = self.crear()                       # 700 + 150 = 850
        d = self.client.get(reverse('rpp:tramite-detail', args=[pk])).json()
        self.assertEqual((d['total'], d['iva'], d['total_factura'], d['neto']),
                         ('850.00', '136.00', '986.00', '810.33'))
        self.assertEqual((d['retencion_isr'], d['retencion_iva']), ('85.00', '90.67'))

    def test_cotizar_incluye_neto(self):
        d = self.client.get(reverse('rpp:tramite-cotizar'), {
            'tipo_tramite': self.tipo.id, 'tiempo_entrega': self.urgente.id, 'municipio': self.zapopan.id}).json()
        self.assertEqual((d['total'], d['neto']), ('850.00', '810.33'))

    def test_el_lote_calcula_sobre_la_suma_como_una_sola_factura(self):
        ids = [self.crear(folio_registral=f'N-{i}') for i in range(3)]       # 3 × 850 = 2550
        d = self.enviar(ids).json()['data']
        self.assertEqual(d['total'], '2550.00')
        self.assertEqual((d['desglose']['iva'], d['desglose']['neto']), ('408.00', '2431.00'))
        t = self.client.get(reverse('rpp:tramite-totales'), {'ids': ','.join(map(str, ids))}).json()
        self.assertEqual(t['neto'], '2431.00')


class FlujoNoLocal(Base):
    def test_lote_de_varios_un_correo_una_factura(self):
        ids = [self.crear(folio_registral=f'N-{i}') for i in range(3)]
        r = self.enviar(ids)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(len(mail.outbox), 1)                        # UN solo correo
        m = mail.outbox[0]
        self.assertEqual(m.to, ['for@x.com'])
        self.assertEqual(len(m.attachments), 5)                       # 3 certificados + factura PDF + XML
        nombres = [a[0] for a in m.attachments]
        self.assertEqual(sum(n.startswith('N-') for n in nombres), 3)
        self.assertEqual(len(set(nombres)), 5)                        # sin nombres repetidos
        self.assertEqual(set(TramiteRPP.objects.values_list('estatus', flat=True)), {'EN_ESPERA_PAGO'})
        lote = LoteRPP.objects.get()
        self.assertEqual((lote.estatus, lote.tramites.count()), ('EN_ESPERA_PAGO', 3))
        self.assertEqual(r.json()['data']['total'], '2550.00')        # 3 × (700 + 150)

    def test_plantilla_con_varios_folios(self):
        ids = [self.crear(folio_registral=f'N-{i}') for i in range(2)]
        self.enviar(ids)
        m = mail.outbox[0]
        self.assertEqual(m.subject, 'Hola Beto N-0, N-1')
        self.assertIn('folio N-0, N-1', m.body)

    def test_flujo_completo_con_un_comprobante_para_todo_el_lote(self):
        ids = [self.crear(folio_registral=f'N-{i}') for i in range(2)]
        lote_id = self.enviar(ids).json()['data']['id']
        r = self.comprobante(lote_id)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(set(TramiteRPP.objects.values_list('estatus', flat=True)), {'TERMINADO'})
        lote = LoteRPP.objects.get(pk=lote_id)
        self.assertTrue(lote.comprobante_pago)
        self.assertEqual(lote.estatus, 'TERMINADO')

    def test_trámite_expone_datos_del_lote(self):
        pk = self.crear()
        self.enviar([pk])
        d = self.client.get(reverse('rpp:tramite-detail', args=[pk])).json()
        self.assertTrue(d['factura_pdf'] and d['factura_xml'] and d['certificado'])
        self.assertIsNone(d['comprobante_pago'])
        self.assertEqual(d['lote_estatus'], 'EN_ESPERA_PAGO')
        self.assertEqual(d['correo_enviado_a'], 'for@x.com')
        pend = self.crear(folio_registral='SIN')
        d = self.client.get(reverse('rpp:tramite-detail', args=[pend])).json()
        self.assertIsNone(d['lote']); self.assertIsNone(d['factura_pdf'])

    def test_faltan_facturas(self):
        pk = self.crear()
        r = self.enviar([pk], factura_xml=None)
        self.assertEqual(r.status_code, 400)
        self.assertIn('factura_xml', r.json())
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(LoteRPP.objects.count(), 0)
        self.assertEqual(TramiteRPP.objects.get(pk=pk).estatus, 'EN_PROCESO')

    def test_falta_certificado_de_un_tramite(self):
        a, b = self.crear(folio_registral='A'), self.crear(folio_registral='B')
        data = {'tramites': [a, b], f'certificado_{a}': pdf(), 'factura_pdf': pdf('f.pdf'), 'factura_xml': xml()}
        r = self.client.post(reverse('rpp:lote-enviar'), data, format='multipart')
        self.assertEqual(r.status_code, 400)
        self.assertIn(f'certificado_{b}', r.json())
        self.assertEqual(LoteRPP.objects.count(), 0)

    def test_xml_invalido_y_xxe(self):
        pk = self.crear()
        self.assertEqual(self.enviar([pk], factura_xml=xml(data=b'<a><b></a>')).status_code, 400)
        evil = b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>'
        self.assertEqual(self.enviar([pk], factura_xml=xml(data=evil)).status_code, 400)

    def test_pdf_falso(self):
        pk = self.crear()
        r = self.enviar([pk], **{f'certificado_{pk}': SimpleUploadedFile('a.pdf', b'no soy pdf')})
        self.assertEqual(r.status_code, 400)

    def test_no_mezcla_afianzadoras(self):
        a = self.crear()
        b = self.crear(afianzadora=self.local.id, oficina=None, folio_registral='B')
        r = self.enviar([a, b])
        self.assertEqual(r.status_code, 400)
        self.assertIn('misma afianzadora', str(r.json()))
        self.assertEqual(LoteRPP.objects.count(), 0)

    def test_sin_tramites_o_inexistentes(self):
        self.assertEqual(self.client.post(reverse('rpp:lote-enviar'), {}, format='multipart').status_code, 400)
        self.assertEqual(self.enviar([99999]).status_code, 400)

    def test_un_tramite_enviado_no_se_vuelve_a_enviar(self):
        pk = self.crear()
        self.assertEqual(self.enviar([pk]).status_code, 200)
        self.assertEqual(self.enviar([pk]).status_code, 400)

    def test_comprobante_solo_en_espera_de_pago(self):
        pk = self.crear()
        lote_id = self.enviar([pk]).json()['data']['id']
        self.assertEqual(self.comprobante(lote_id).status_code, 200)
        self.assertEqual(self.comprobante(lote_id).status_code, 400)       # ya terminó: no se repite

    def test_comprobante_invalido(self):
        pk = self.crear()
        lote_id = self.enviar([pk]).json()['data']['id']
        r = self.comprobante(lote_id, SimpleUploadedFile('p.png', b'xxx'))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(LoteRPP.objects.get(pk=lote_id).estatus, 'EN_ESPERA_PAGO')


FALLA = 'rpp.tests_backend_falla.BackendQueFalla'


class FallaDeCorreo(Base):
    def _enviar_con_falla(self, n=2):
        ids = [self.crear(folio_registral=f'F-{i}') for i in range(n)]
        with override_settings(EMAIL_BACKEND=FALLA):
            r = self.enviar(ids)
        return ids, r

    def test_si_falla_no_avanza_conserva_archivos_y_permite_reenviar(self):
        ids, r = self._enviar_con_falla()
        self.assertEqual(r.status_code, 502)
        self.assertIn('NO se envió', r.json()['detail'])
        lote = LoteRPP.objects.get()
        self.assertEqual(lote.estatus, 'ENVIO_PENDIENTE')
        self.assertTrue(lote.factura_pdf and lote.factura_xml)
        self.assertIn('boom', lote.error_envio)
        ts = TramiteRPP.objects.all()
        self.assertEqual({t.estatus for t in ts}, {'EN_PROCESO'})
        self.assertTrue(all(t.certificado for t in ts))
        # reenviar con el correo ya sano → avanza todo
        r = self.client.post(self.url('reenviar-correo', lote.pk))
        self.assertEqual(r.status_code, 200, r.content)
        lote.refresh_from_db()
        self.assertEqual((lote.estatus, lote.error_envio), ('EN_ESPERA_PAGO', ''))
        self.assertEqual({t.estatus for t in TramiteRPP.objects.all()}, {'EN_ESPERA_PAGO'})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(len(mail.outbox[0].attachments), 4)

    def test_trámites_con_envio_pendiente_no_se_pueden_elegir_otra_vez(self):
        ids, _ = self._enviar_con_falla(1)
        self.assertEqual(self.enviar(ids).status_code, 400)

    def test_cancelar_lote_pendiente_libera_los_tramites(self):
        ids, _ = self._enviar_con_falla()
        lote = LoteRPP.objects.get()
        r = self.client.post(self.url('cancelar', lote.pk))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(LoteRPP.objects.count(), 0)
        for t in TramiteRPP.objects.all():
            self.assertIsNone(t.lote_id)
            self.assertFalse(t.certificado)
        self.assertEqual(self.enviar(ids).status_code, 200)   # ya se pueden enviar de nuevo

    def test_no_se_cancela_un_lote_ya_enviado(self):
        pk = self.crear()
        lote_id = self.enviar([pk]).json()['data']['id']
        self.assertEqual(self.client.post(self.url('cancelar', lote_id)).status_code, 400)

    def test_reenviar_en_espera_no_cambia_estatus(self):
        pk = self.crear()
        lote_id = self.enviar([pk]).json()['data']['id']
        self.client.post(self.url('reenviar-correo', lote_id))
        self.assertEqual(TramiteRPP.objects.get(pk=pk).estatus, 'EN_ESPERA_PAGO')
        self.assertEqual(len(mail.outbox), 2)


class Resumen(Base):
    def test_resumen_por_estatus_y_filtros(self):
        a = self.crear(folio_registral='R-1'); self.crear(folio_registral='R-2')
        self.crear(afianzadora=self.local.id, oficina=None, folio_registral='R-3')
        self.enviar([a])
        d = self.client.get(reverse('rpp:tramite-resumen')).json()
        self.assertEqual((d['TODOS']['count'], d['EN_PROCESO']['count'], d['EN_ESPERA_PAGO']['count'],
                          d['TERMINADO']['count']), (3, 2, 1, 0))
        self.assertEqual(d['EN_ESPERA_PAGO']['total'], '850.00')
        # ignora el filtro de estatus, respeta la afianzadora
        d = self.client.get(reverse('rpp:tramite-resumen'),
                            {'estatus': 'TERMINADO', 'afianzadora': self.local.id}).json()
        self.assertEqual((d['TODOS']['count'], d['EN_PROCESO']['count']), (1, 1))


class Permisos(Base):
    def test_catalogo_solo_staff_escribe(self):
        r = self.client.post(reverse('rpp:afianzadora-list'), {
            'nombre': 'N', 'correo': 'a@b.com', 'nombre_persona': 'P'})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.get(reverse('rpp:afianzadora-list')).status_code, 200)
        self.client.force_authenticate(self.staff)
        r = self.client.post(reverse('rpp:afianzadora-list'), {
            'nombre': 'N', 'correo': 'a@b.com', 'nombre_persona': 'P'})
        self.assertEqual(r.status_code, 201)

    def test_anonimo_rechazado(self):
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(reverse('rpp:tramite-list')).status_code, (401, 403))

    def test_eliminar_catalogo_con_tramites_da_409(self):
        self.crear()
        self.client.force_authenticate(self.staff)
        r = self.client.delete(reverse('rpp:afianzadora-detail', args=[self.foranea.id]))
        self.assertEqual(r.status_code, 409)

    def test_editar_solo_en_proceso(self):
        pk = self.crear()
        self.enviar([pk])
        r = self.client.patch(reverse('rpp:tramite-detail', args=[pk]), {'nombre_cliente': 'X'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.delete(reverse('rpp:tramite-detail', args=[pk])).status_code, 409)


class EstadosYMunicipios(Base):
    def test_operador_agrega_municipio_pero_no_edita_ni_borra(self):
        r = self.client.post(reverse('rpp:municipio-list'), {'estado': self.nay.id, 'nombre': ' Tepic  '})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['nombre'], 'Tepic')
        mid = r.json()['id']
        self.assertEqual(self.client.patch(reverse('rpp:municipio-detail', args=[mid]), {'nombre': 'X'}).status_code, 403)
        self.assertEqual(self.client.delete(reverse('rpp:municipio-detail', args=[mid])).status_code, 403)

    def test_municipio_duplicado_en_mismo_estado(self):
        r = self.client.post(reverse('rpp:municipio-list'), {'estado': self.jal.id, 'nombre': 'Zapopan'})
        self.assertEqual(r.status_code, 400)

    def test_crear_estado_solo_staff(self):
        self.assertEqual(self.client.post(reverse('rpp:estado-list'), {'nombre': 'Sonora'}).status_code, 403)
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.post(reverse('rpp:estado-list'), {'nombre': 'Sonora'}).status_code, 201)

    def test_estado_lista_sus_municipios(self):
        r = self.client.get(reverse('rpp:estado-list'))
        jal = next(e for e in filas(r) if e['nombre'] == 'Jalisco')
        self.assertEqual({m['nombre'] for m in jal['municipios']}, {'Zapopan', 'Tlaquepaque'})

    def test_carga_masiva(self):
        url = reverse('rpp:municipio-carga-masiva')
        datos = {'estado': self.jal.id, 'nombres': ['Zapopan', ' tonalá ', 'Tonalá', 'Tlajomulco']}
        self.assertEqual(self.client.post(url, datos, format='json').status_code, 403)
        self.client.force_authenticate(self.staff)
        r = self.client.post(url, datos, format='json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json(), {'creados': 2, 'ya_existian': 1})  # tonalá/Tonalá es uno solo; Zapopan ya estaba
        self.assertEqual(self.client.post(url, datos, format='json').json()['creados'], 0)

    def test_costo_municipio_y_catalogo_anidado(self):
        r = self.client.get(reverse('rpp:tipo-tramite-list'))
        c = filas(r)[0]['costos_municipio'][0]
        self.assertEqual((c['municipio_nombre'], c['estado_nombre']), ('Zapopan', 'Jalisco'))

    def test_municipio_con_tramites_no_se_borra(self):
        self.crear()
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.delete(reverse('rpp:municipio-detail', args=[self.zapopan.id])).status_code, 409)


class Oficinas(Base):
    def test_oficina_de_otra_afianzadora_rechazada(self):
        otra = OficinaRPP.objects.create(afianzadora=self.local, nombre='Sucursal')
        r = self.client.post(reverse('rpp:tramite-list'), self.datos(oficina=otra.id), format='multipart')
        self.assertEqual(r.status_code, 400)
        self.assertIn('oficina', r.json())

    def test_oficina_inactiva_rechazada(self):
        self.oficina.activo = False
        self.oficina.save()
        r = self.client.post(reverse('rpp:tramite-list'), self.datos(), format='multipart')
        self.assertEqual(r.status_code, 400)

    def test_tramite_expone_nombre_de_oficina(self):
        pk = self.crear()
        r = self.client.get(reverse('rpp:tramite-detail', args=[pk]))
        self.assertEqual(r.json()['oficina_nombre'], 'Centro')
        pk = self.crear(afianzadora=self.local.id, oficina='')
        self.assertEqual(self.client.get(reverse('rpp:tramite-detail', args=[pk])).json()['oficina_nombre'], '')

    def test_afianzadora_lista_sus_oficinas(self):
        r = self.client.get(reverse('rpp:afianzadora-list'))
        f = next(a for a in filas(r) if a['nombre'] == 'Foranea SA')
        self.assertEqual([o['nombre'] for o in f['oficinas']], ['Centro'])

    def test_operador_agrega_oficina_pero_no_borra(self):
        r = self.client.post(reverse('rpp:oficina-list'), {'afianzadora': self.foranea.id, 'nombre': ' Norte  '})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['nombre'], 'Norte')
        self.assertEqual(self.client.delete(reverse('rpp:oficina-detail', args=[r.json()['id']])).status_code, 403)
        dup = self.client.post(reverse('rpp:oficina-list'), {'afianzadora': self.foranea.id, 'nombre': 'Centro'})
        self.assertEqual(dup.status_code, 400)

    def test_oficina_con_tramites_no_se_borra(self):
        self.crear()
        self.client.force_authenticate(self.staff)
        self.assertEqual(self.client.delete(reverse('rpp:oficina-detail', args=[self.oficina.id])).status_code, 409)

    def test_plantilla_usa_nombre_de_oficina(self):
        pk = self.crear()
        self.enviar([pk])
        self.assertIn('en Centro.', mail.outbox[0].body)


class Paginacion(Base):
    def test_catalogos_sin_paginar_y_tramites_paginados(self):
        for i in range(40):
            EstadoRPP.objects.create(nombre=f'Estado {i}')
        r = self.client.get(reverse('rpp:estado-list'))
        self.assertIsInstance(r.json(), list)       # lista completa (42 con los 2 de setUp)
        self.assertEqual(len(r.json()), 42)
        for i in range(30):
            self.crear(folio_registral=f'P-{i}')
        r = self.client.get(reverse('rpp:tramite-list'))
        d = r.json()
        self.assertEqual((d['count'], len(d['results'])), (30, 25))
        self.assertIsNotNone(d['next'])
        r2 = self.client.get(reverse('rpp:tramite-list'), {'page': 2})
        self.assertEqual(len(r2.json()['results']), 5)


class StorageCaido(Base):
    """Si R2 falla (sin credenciales, bucket inexistente) debe ser un 503 claro y no dejar nada a medias."""

    def _storage_roto(self):
        from botocore.exceptions import NoCredentialsError
        roto = mock.MagicMock()
        roto.save.side_effect = NoCredentialsError()
        roto.generate_filename.side_effect = lambda n: n
        return roto

    def test_crear_con_documento_y_storage_roto_da_503(self):
        campo = TramiteRPP._meta.get_field('documento')
        with mock.patch.object(campo, 'storage', self._storage_roto()):
            datos = self.datos()
            datos['documento'] = pdf('doc.pdf')
            r = self.client.post(reverse('rpp:tramite-list'), datos, format='multipart')
        self.assertEqual(r.status_code, 503, r.content)
        self.assertIn('almacenamiento', r.json()['detail'])
        self.assertEqual(TramiteRPP.objects.count(), 0)

    def test_subir_certificado_con_storage_roto_no_avanza(self):
        pk = self.crear(afianzadora=self.local.id, oficina=None)
        campo = TramiteRPP._meta.get_field('certificado')
        with mock.patch.object(campo, 'storage', self._storage_roto()):
            r = self.enviar([pk], facturas=False)
        self.assertEqual(r.status_code, 503, r.content)
        self.assertEqual(LoteRPP.objects.count(), 0)          # nada a medias
        self.assertEqual(TramiteRPP.objects.get(pk=pk).estatus, 'EN_PROCESO')
        self.assertEqual(len(mail.outbox), 0)


class StorageRpp(Base):
    def test_sin_entrada_rpp_usa_el_storage_por_defecto(self):
        from .storage import rpp_storage
        self.assertIs(rpp_storage(), default_storage)

    def test_con_entrada_rpp_usa_ese_storage(self):
        from .storage import rpp_storage
        cfg = dict(_STORAGES_TEST)
        cfg['rpp'] = {'BACKEND': 'django.core.files.storage.FileSystemStorage', 'OPTIONS': {'location': _TMP_MEDIA + '/privado'}}
        with override_settings(STORAGES=cfg):
            self.assertTrue(rpp_storage().location.endswith('/privado'))

    def test_los_campos_de_archivo_usan_rpp_storage(self):
        # El storage de cada campo lo decide rpp_storage al cargar los modelos (aquí está parcheado a temporal).
        for modelo, campo in [(TramiteRPP, 'documento'), (TramiteRPP, 'certificado'), (LoteRPP, 'factura_pdf'),
                              (LoteRPP, 'factura_xml'), (LoteRPP, 'comprobante_pago')]:
            self.assertEqual(modelo._meta.get_field(campo)._storage_callable.__name__, 'rpp_storage')


class Plantilla(Base):
    def test_render_variables_y_desconocidas(self):
        self.assertEqual(render('Hola {{ nombre }} {{x}}!', {'nombre': 'Ana'}), 'Hola Ana !')
        self.assertEqual(render('{{__class__}}', {}), '')
