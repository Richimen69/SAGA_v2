// features/rppTramites/components/EnviarLoteModal.jsx
// Envía varios trámites (de una misma afianzadora) en UN correo: un certificado por trámite y una sola factura.
// No local: la factura es obligatoria y va en el mismo correo. Local: la factura es opcional y, si se agrega,
// se manda en un correo aparte a la dirección que se capture. Si la afianzadora tiene los correos
// deshabilitados, solo se cargan los archivos.
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Mail } from "lucide-react";
import { ArchivoInput, Desglose, Field, ModalShell, btnPrimary, btnSecondary, inputCls, money } from "./ui";
import { enviarLoteRpp, getTotalesRpp, mensajeError } from "../services/rppTramites.service";

export default function EnviarLoteModal({ tramites, afianzadora, onClose, onTerminado }) {
  const local = Boolean(tramites[0]?.es_local);
  const manda = tramites[0]?.envia_correo !== false;
  const [certs, setCerts] = useState({});
  const [conFactura, setConFactura] = useState(false);
  const [fpdf, setFpdf] = useState(null);
  const [fxml, setFxml] = useState(null);
  const [correoFactura, setCorreoFactura] = useState("");
  const [errores, setErrores] = useState({});
  const [ocupado, setOcupado] = useState(false);
  const [totales, setTotales] = useState(null);

  const ids = tramites.map((t) => t.id);
  useEffect(() => {
    getTotalesRpp(ids).then(setTotales).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ids.join(",")]);

  const lleva = !local || conFactura; // ¿el lote lleva factura?

  const enviar = async () => {
    const e = {};
    tramites.forEach((t) => { if (!certs[t.id]) e[`certificado_${t.id}`] = "Obligatorio"; });
    if (lleva) {
      if (!fpdf) e.factura_pdf = "Obligatorio";
      if (!fxml) e.factura_xml = "Obligatorio";
    }
    if (local && conFactura && manda && !/^\S+@\S+\.\S+$/.test(correoFactura.trim())) e.correo_factura = "Correo inválido";
    setErrores(e);
    if (Object.keys(e).length) return;

    const fd = new FormData();
    tramites.forEach((t) => { fd.append("tramites", t.id); fd.append(`certificado_${t.id}`, certs[t.id]); });
    if (lleva) { fd.append("factura_pdf", fpdf); fd.append("factura_xml", fxml); }
    if (local && conFactura) fd.append("correo_factura", correoFactura.trim());

    setOcupado(true);
    try {
      await enviarLoteRpp(fd);
      toast.success(manda ? "Correo enviado · En espera de pago" : "Archivos guardados · En espera de pago");
      onTerminado();
    } catch (err) {
      const d = err?.data ?? err?.response?.data;
      toast.error(mensajeError(err));
      if (d?.data?.id) onTerminado(); // el lote se creó (archivos guardados) pero el correo falló: se reintenta desde el detalle
      else setOcupado(false);
    }
  };

  return (
    <ModalShell
      wide onClose={ocupado ? undefined : onClose}
      title={manda ? "Enviar trámites por correo" : "Registrar envío de trámites"}
      subtitle={`${tramites.length} ${tramites.length === 1 ? "trámite" : "trámites"} · ${tramites[0]?.afianzadora_nombre}${manda && afianzadora?.correo ? ` · ${afianzadora.correo}` : ""}`}
      footer={
        <>
          <button type="button" className={btnSecondary} onClick={onClose} disabled={ocupado}>Cancelar</button>
          <button type="button" className={btnPrimary} onClick={enviar} disabled={ocupado}>
            <Mail size={16} className="mr-2 inline" />
            {ocupado ? "Enviando…" : manda ? `Enviar correo (${tramites.length})` : `Guardar (${tramites.length})`}
          </button>
        </>
      }
    >
      {!manda && (
        <p role="note" className="mb-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
          Esta afianzadora tiene los correos deshabilitados: se cargan los archivos pero <strong>no se envía ningún correo</strong>.
        </p>
      )}
      <p className="mb-4 text-sm text-gray-600">
        {manda ? "Se manda un solo correo con el certificado de cada trámite" : "Adjunta el certificado de cada trámite"}
        {local ? " (la factura es opcional)" : " y una sola factura (PDF y XML)"}. Los trámites quedan En espera de pago hasta subir el comprobante del lote.
      </p>

      <h3 className="mb-2 text-sm font-semibold text-gray-900">Certificados</h3>
      <ul className="space-y-3">
        {tramites.map((t) => (
          <li key={t.id} className="rounded-xl border border-gray-200 p-3">
            <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2 text-sm">
              <span><strong className="text-gray-900">Folio {t.folio_registral}</strong> <span className="text-gray-500">· {t.nombre_cliente} · {t.tipo_tramite_nombre}</span></span>
              <span className="tabular-nums text-gray-700">{money(t.total)} bruto</span>
            </div>
            <ArchivoInput label={`Certificado folio ${t.folio_registral} (PDF)`} accept=".pdf" required
              file={certs[t.id]} onChange={(f) => setCerts((c) => ({ ...c, [t.id]: f }))}
              error={errores[`certificado_${t.id}`]} />
          </li>
        ))}
      </ul>

      <h3 className="mb-2 mt-5 text-sm font-semibold text-gray-900">Factura del lote</h3>
      {local && (
        <label className="mb-3 flex items-center gap-2 text-sm text-gray-800">
          <input type="checkbox" className="h-4 w-4 accent-[#003f4f]" checked={conFactura} onChange={(e) => setConFactura(e.target.checked)} />
          Enviar también la factura{manda ? " (en un correo aparte, junto con los certificados)" : ""}
        </label>
      )}
      {lleva && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <ArchivoInput label="Factura (PDF)" accept=".pdf" required file={fpdf} onChange={setFpdf} error={errores.factura_pdf} />
          <ArchivoInput label="Factura (XML)" accept=".xml" required file={fxml} onChange={setFxml} error={errores.factura_xml} />
          {local && manda && (
            <div className="md:col-span-2">
              <Field label="Enviar la factura a" required error={errores.correo_factura} hint="Puede ser distinto en cada envío.">
                <input type="email" className={inputCls(errores.correo_factura)} value={correoFactura}
                  onChange={(e) => setCorreoFactura(e.target.value)} aria-label="Correo para la factura" placeholder="correo@ejemplo.com" />
              </Field>
            </div>
          )}
        </div>
      )}

      <div className="mt-5 rounded-xl border border-[#003f4f]/20 bg-[#e6f0f2] p-4">
        <p className="mb-2 text-sm font-semibold text-[#003f4f]">Total del lote (una sola factura)</p>
        {totales ? <Desglose d={totales} /> : <p className="text-sm text-gray-600">Calculando…</p>}
      </div>
    </ModalShell>
  );
}
