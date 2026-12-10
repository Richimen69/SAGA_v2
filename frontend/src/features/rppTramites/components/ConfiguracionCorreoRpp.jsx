// features/rppTramites/components/ConfiguracionCorreoRpp.jsx
// Remitente, Reply-To, BCC y firma HTML: iguales para todos los correos del RPP (certificados y facturas).
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Field, btnPrimary, inputCls } from "./ui";
import { getConfiguracionCorreoRpp, mensajeError, saveConfiguracionCorreoRpp } from "../services/rppTramites.service";

const VACIO = { remitente_nombre: "", remitente_correo: "", reply_to: "", bcc: "", firma_html: "" };
const esCorreo = (v) => !v.trim() || /^\S+@\S+\.\S+$/.test(v.trim());

export default function ConfiguracionCorreoRpp() {
  const [f, setF] = useState(null);
  const [errores, setErrores] = useState({});
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    getConfiguracionCorreoRpp()
      .then((d) => setF({ ...VACIO, ...d }))
      .catch((e) => toast.error(mensajeError(e, "No se pudo cargar la configuración")));
  }, []);

  const set = (k) => (e) => { setF((p) => ({ ...p, [k]: e.target.value })); setErrores((p) => ({ ...p, [k]: undefined })); };

  const guardar = async () => {
    const e = {};
    ["remitente_correo", "reply_to", "bcc"].forEach((k) => { if (!esCorreo(f[k])) e[k] = "Correo inválido"; });
    setErrores(e);
    if (Object.keys(e).length) return;
    setGuardando(true);
    try {
      await saveConfiguracionCorreoRpp(f);
      toast.success("Configuración de correo guardada");
    } catch (err) {
      toast.error(mensajeError(err, "No se pudo guardar (solo el staff puede cambiarla)"));
    } finally { setGuardando(false); }
  };

  if (!f) return <p className="text-sm text-gray-500">Cargando…</p>;

  // La vista previa va en un iframe sin permisos (sandbox="") para que ningún script de la firma se ejecute.
  const vista = `<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#222">Hola Ana,<br><br>Adjuntamos los certificados de 2 trámite(s):<br><br>- Folio 123 · Cliente · Certificado de gravamen<br><br>Saludos.</div><br><div>${f.firma_html}</div>`;

  return (
    <section className="max-w-3xl rounded-2xl border border-gray-200 bg-white p-5" aria-label="Configuración de correo">
      <h2 className="text-lg font-semibold text-gray-900">Correo: remitente y firma</h2>
      <p className="mb-4 text-sm text-gray-600">
        Se aplica a todos los correos del RPP. El remitente debe ser de un dominio verificado en Resend. Las respuestas llegan al
        «Responder a»; si lo dejas vacío, llegan al remitente.
      </p>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Field label="Nombre del remitente" hint="Cómo se ve: Fianzas BC <correo@…>">
          <input className={inputCls()} value={f.remitente_nombre} onChange={set("remitente_nombre")} aria-label="Nombre del remitente" />
        </Field>
        <Field label="Correo del remitente" error={errores.remitente_correo} hint="Vacío = el predeterminado del sistema.">
          <input type="email" className={inputCls(errores.remitente_correo)} value={f.remitente_correo} onChange={set("remitente_correo")} aria-label="Correo del remitente" />
        </Field>
        <Field label="Responder a" error={errores.reply_to} hint="Por ejemplo, un buzón de Microsoft 365.">
          <input type="email" className={inputCls(errores.reply_to)} value={f.reply_to} onChange={set("reply_to")} aria-label="Responder a" />
        </Field>
        <Field label="Copia oculta (BCC)" error={errores.bcc} hint="Opcional: recibe una copia de cada envío.">
          <input type="email" className={inputCls(errores.bcc)} value={f.bcc} onChange={set("bcc")} aria-label="Copia oculta (BCC)" />
        </Field>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
        <Field label="Firma (HTML)" hint="Las imágenes deben estar en una URL pública (https://…); no se incrustan.">
          <textarea className="h-56 w-full rounded-[10px] border border-gray-300 p-3 font-mono text-xs focus:border-[#003f4f] focus:outline-none"
            value={f.firma_html} onChange={set("firma_html")} aria-label="Firma (HTML)" spellCheck={false} />
        </Field>
        <div>
          <span className="mb-1 block text-sm font-medium text-gray-700">Vista previa</span>
          <iframe title="Vista previa del correo" sandbox="" srcDoc={vista} className="h-56 w-full rounded-[10px] border border-gray-200 bg-white" />
        </div>
      </div>
      <div className="mt-4 flex justify-end">
        <button type="button" className={btnPrimary} onClick={guardar} disabled={guardando}>{guardando ? "Guardando…" : "Guardar"}</button>
      </div>
    </section>
  );
}
