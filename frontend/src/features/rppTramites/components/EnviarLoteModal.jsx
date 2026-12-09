// features/rppTramites/components/EnviarLoteModal.jsx
// Envía varios trámites (de una misma afianzadora) en UN correo: un certificado por trámite y una sola factura.
import { useState } from "react";
import { toast } from "sonner";
import { Mail } from "lucide-react";
import { ArchivoInput, ModalShell, btnPrimary, btnSecondary, money } from "./ui";
import { enviarLoteRpp, mensajeError } from "../services/rppTramites.service";

export default function EnviarLoteModal({ tramites, afianzadora, onClose, onTerminado }) {
  const local = Boolean(tramites[0]?.es_local);
  const [certs, setCerts] = useState({});
  const [fpdf, setFpdf] = useState(null);
  const [fxml, setFxml] = useState(null);
  const [errores, setErrores] = useState({});
  const [ocupado, setOcupado] = useState(false);

  const total = tramites.reduce((s, t) => s + Number(t.total ?? 0), 0);

  const enviar = async () => {
    const e = {};
    tramites.forEach((t) => { if (!certs[t.id]) e[`certificado_${t.id}`] = "Obligatorio"; });
    if (!local) {
      if (!fpdf) e.factura_pdf = "Obligatorio";
      if (!fxml) e.factura_xml = "Obligatorio";
    }
    setErrores(e);
    if (Object.keys(e).length) return;

    const fd = new FormData();
    tramites.forEach((t) => { fd.append("tramites", t.id); fd.append(`certificado_${t.id}`, certs[t.id]); });
    if (!local) { fd.append("factura_pdf", fpdf); fd.append("factura_xml", fxml); }

    setOcupado(true);
    try {
      await enviarLoteRpp(fd);
      toast.success(local ? "Correo enviado · Trámites terminados" : "Correo enviado · En espera de pago");
      onTerminado();
    } catch (err) {
      const d = err?.data ?? err?.response?.data;
      const guardado = d?.data?.id; // el lote se creó (archivos guardados) pero el correo falló
      toast.error(mensajeError(err));
      if (guardado) onTerminado(); // se cierra y la lista muestra «correo pendiente» para reenviar desde el detalle
      else setOcupado(false);
      return;
    }
  };

  return (
    <ModalShell
      wide onClose={ocupado ? undefined : onClose}
      title="Enviar trámites por correo"
      subtitle={`${tramites.length} ${tramites.length === 1 ? "trámite" : "trámites"} · ${tramites[0]?.afianzadora_nombre}${afianzadora?.correo ? ` · ${afianzadora.correo}` : ""}`}
      footer={
        <>
          <button type="button" className={btnSecondary} onClick={onClose} disabled={ocupado}>Cancelar</button>
          <button type="button" className={btnPrimary} onClick={enviar} disabled={ocupado}>
            <Mail size={16} className="mr-2 inline" />
            {ocupado ? "Enviando…" : `Enviar correo (${tramites.length})`}
          </button>
        </>
      }
    >
      <p className="mb-4 text-sm text-gray-600">
        {local
          ? "Adjunta el certificado de cada trámite. Se manda un solo correo y los trámites quedan Terminados."
          : "Adjunta el certificado de cada trámite y una sola factura (PDF y XML). Se manda un solo correo y los trámites quedan En espera de pago."}
      </p>

      <h3 className="mb-2 text-sm font-semibold text-gray-900">Certificados</h3>
      <ul className="space-y-3">
        {tramites.map((t) => (
          <li key={t.id} className="rounded-xl border border-gray-200 p-3">
            <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2 text-sm">
              <span><strong className="text-gray-900">Folio {t.folio_registral}</strong> <span className="text-gray-500">· {t.nombre_cliente} · {t.tipo_tramite_nombre}</span></span>
              <span className="tabular-nums text-gray-700">{money(t.total)}</span>
            </div>
            <ArchivoInput label={`Certificado folio ${t.folio_registral} (PDF)`} accept=".pdf" required
              file={certs[t.id]} onChange={(f) => setCerts((c) => ({ ...c, [t.id]: f }))}
              error={errores[`certificado_${t.id}`]} />
          </li>
        ))}
      </ul>

      {!local && (
        <>
          <h3 className="mb-2 mt-5 text-sm font-semibold text-gray-900">Factura del lote</h3>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <ArchivoInput label="Factura (PDF)" accept=".pdf" required file={fpdf} onChange={setFpdf} error={errores.factura_pdf} />
            <ArchivoInput label="Factura (XML)" accept=".xml" required file={fxml} onChange={setFxml} error={errores.factura_xml} />
          </div>
        </>
      )}

      <p className="mt-5 text-right text-sm text-gray-700">Total del lote: <strong>{money(total)}</strong></p>
    </ModalShell>
  );
}
