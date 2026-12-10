// features/rppTramites/components/TramiteDetalleModal.jsx
// Detalle del trámite. Lo que se hace después del envío (comprobante, reenviar, cancelar) es del LOTE:
// factura, correo y comprobante son uno por lote, no por trámite.
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { AlertTriangle, Mail } from "lucide-react";
import {
  ArchivoInput, Desglose, EnlaceArchivo, EstatusBadge, ModalShell, btnPrimary, btnSecondary, money,
} from "./ui";
import {
  cancelarLoteRpp, getLoteRpp, mensajeError, reenviarCorreoLoteRpp, subirComprobanteLoteRpp,
} from "../services/rppTramites.service";

const fechaHora = (v) => (v ? new Date(v).toLocaleString("es-MX", { dateStyle: "medium", timeStyle: "short" }) : "—");

function Dato({ label, children }) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-gray-500">{label}</dt>
      <dd className="mt-0.5 text-sm text-gray-900">{children || "—"}</dd>
    </div>
  );
}

export default function TramiteDetalleModal({ tramite: t, onClose, onCambio }) {
  const [lote, setLote] = useState(null);
  const [comprobante, setComprobante] = useState(null);
  const [error, setError] = useState("");
  const [ocupado, setOcupado] = useState(false);

  const cargarLote = async () => {
    if (!t.lote) return;
    try { setLote(await getLoteRpp(t.lote)); } catch { /* se muestra sin la sección del lote */ }
  };
  useEffect(() => { cargarLote(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [t.lote]);

  // En error (p. ej. falló el correo) se recarga el lote para ver el mensaje guardado.
  const ejecutar = async (fn, okMsg, cerrar = false) => {
    setOcupado(true);
    try {
      const r = await fn();
      if (r?.data) setLote(r.data);
      toast.success(okMsg);
      onCambio?.();
      if (cerrar) onClose();
    } catch (e) {
      toast.error(mensajeError(e));
      await cargarLote();
      onCambio?.();
    } finally {
      setOcupado(false);
    }
  };

  const subirComprobante = () => {
    if (!comprobante) { setError("Obligatorio"); return; }
    setError("");
    const fd = new FormData();
    fd.append("comprobante_pago", comprobante);
    ejecutar(() => subirComprobanteLoteRpp(lote.id, fd), "Comprobante registrado · Lote terminado");
  };
  const reenviar = () => ejecutar(() => reenviarCorreoLoteRpp(lote.id), "Correo reenviado");
  const cancelar = () => {
    if (!window.confirm("Se borran los archivos cargados y los trámites quedan libres para enviarse de nuevo. ¿Continuar?")) return;
    ejecutar(() => cancelarLoteRpp(lote.id), "Lote cancelado", true);
  };

  const otros = (lote?.tramites ?? []).filter((x) => x.id !== t.id);

  return (
    <ModalShell
      wide onClose={onClose}
      title={`Folio ${t.folio_registral}`}
      subtitle={`${t.nombre_cliente} · ${t.afianzadora_nombre}`}
      footer={<button type="button" className={btnSecondary} onClick={onClose}>Cerrar</button>}
    >
      <div className="mb-4 flex items-center gap-3">
        <EstatusBadge estatus={t.estatus} />
        <span className="text-sm text-gray-500">{t.es_local ? "Afianzadora local" : "Afianzadora no local (con factura)"}{t.envia_correo === false ? " · sin envío de correos" : ""}</span>
      </div>

      <dl className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Dato label="Dirección">{t.direccion}</Dato>
        <Dato label="Estado / Municipio">{`${t.estado_nombre} / ${t.municipio_nombre}`}</Dato>
        <Dato label="Oficina">{t.oficina_nombre}</Dato>
        <Dato label="Trámite">{t.tipo_tramite_nombre}</Dato>
        <Dato label="Tiempo de entrega">{t.tiempo_entrega_nombre}</Dato>
        <Dato label="Registrado">{fechaHora(t.fecha_creacion)}</Dato>
        <Dato label="Costo (bruto)">
          {money(t.costo_tramite)} {t.costo_por_municipio ? "(municipio)" : "(base)"} + {money(t.recargo_entrega)} ={" "}
          <strong>{money(t.total)}</strong>
        </Dato>
        <Dato label="Terminado">{fechaHora(t.fecha_terminado)}</Dato>
      </dl>

      <section className="mt-5 max-w-sm rounded-xl border border-gray-200 p-4" aria-label="Resumen del trámite">
        <h3 className="mb-2 text-sm font-semibold text-gray-900">Resumen del trámite</h3>
        <Desglose d={t} />
      </section>

      <h3 className="mb-2 mt-6 text-sm font-semibold text-gray-900">Archivos</h3>
      <dl className="grid grid-cols-2 gap-3 text-sm md:grid-cols-5">
        <Dato label="Documento"><EnlaceArchivo url={t.documento} label="Ver" /></Dato>
        <Dato label="Certificado"><EnlaceArchivo url={t.certificado} label="Ver" /></Dato>
        {(!t.es_local || t.factura_pdf) && <Dato label="Factura PDF"><EnlaceArchivo url={t.factura_pdf} label="Ver" /></Dato>}
        {(!t.es_local || t.factura_xml) && <Dato label="Factura XML"><EnlaceArchivo url={t.factura_xml} label="Ver" /></Dato>}
        <Dato label="Comprobante"><EnlaceArchivo url={t.comprobante_pago} label="Ver" /></Dato>
      </dl>

      {!t.lote && t.estatus === "EN_PROCESO" && (
        <p className="mt-6 rounded-xl border border-dashed border-gray-300 p-4 text-sm text-gray-600">
          Este trámite aún no se envía. Márcalo en la lista (junto con los demás de su lote) y usa «Enviar por correo».
        </p>
      )}

      {lote && (
        <section className="mt-6 rounded-xl border border-gray-200 p-4" aria-label="Lote de envío">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-gray-900">
              Lote #{lote.id} · {lote.tramites.length} {lote.tramites.length === 1 ? "trámite" : "trámites"} · {money(lote.total)}
            </h3>
            <span className="text-xs font-semibold text-gray-600">{lote.estatus_display}</span>
          </div>
          <p className="mt-1 text-sm text-gray-600">
            {!lote.envia_correo
              ? "Esta afianzadora no recibe correos: solo se cargaron los archivos."
              : lote.correo_enviado_a ? `Correo enviado a ${lote.correo_enviado_a} · ${fechaHora(lote.fecha_envio_correo)}` : "El correo aún no se ha enviado."}
          </p>
          {lote.correo_factura && lote.envia_correo && <p className="mt-1 text-sm text-gray-600">Factura enviada aparte a {lote.correo_factura}.</p>}
          <div className="mt-3 max-w-sm rounded-lg bg-gray-50 p-3"><Desglose d={lote.desglose} titulo="Bruto y neto del lote" /></div>
          {otros.length > 0 && (
            <p className="mt-1 text-sm text-gray-500">También en este lote: {otros.map((x) => x.folio_registral).join(", ")}.</p>
          )}

          {lote.error_envio && (
            <div role="alert" className="mt-3 flex gap-3 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">
              <AlertTriangle size={18} className="mt-0.5 shrink-0" />
              <div>
                <p className="font-semibold">El correo no se pudo enviar</p>
                <p>{lote.error_envio}</p>
                <p className="mt-1 text-red-700">Los archivos ya están guardados. Usa «Reenviar correo» cuando se resuelva.</p>
              </div>
            </div>
          )}

          {lote.estatus === "ENVIO_PENDIENTE" && (
            <div className="mt-3 flex flex-wrap gap-3">
              <button type="button" className={btnPrimary} onClick={reenviar} disabled={ocupado}>
                <Mail size={16} className="mr-2 inline" />{ocupado ? "Enviando…" : "Reenviar correo"}
              </button>
              <button type="button" className={btnSecondary} onClick={cancelar} disabled={ocupado}>Cancelar lote</button>
            </div>
          )}

          {lote.estatus === "EN_ESPERA_PAGO" && (
            <div className="mt-3 space-y-3">
              <ArchivoInput label="Comprobante de pago del lote (PDF, JPG o PNG)" accept=".pdf,.jpg,.jpeg,.png" required
                file={comprobante} onChange={setComprobante} error={error}
                hint={`Cubre los ${lote.tramites.length} trámites del lote y los termina.`} />
              <div className="flex flex-wrap gap-3">
                <button type="button" className={btnPrimary} onClick={subirComprobante} disabled={ocupado}>
                  {ocupado ? "Guardando…" : "Subir comprobante y terminar lote"}
                </button>
                {lote.envia_correo && <button type="button" className={btnSecondary} onClick={reenviar} disabled={ocupado}>Reenviar correo</button>}
              </div>
            </div>
          )}

          {lote.estatus === "TERMINADO" && lote.envia_correo && (
            <div className="mt-3">
              <button type="button" className={btnSecondary} onClick={reenviar} disabled={ocupado}>
                <Mail size={16} className="mr-2 inline" />Reenviar correo
              </button>
            </div>
          )}
        </section>
      )}
    </ModalShell>
  );
}
