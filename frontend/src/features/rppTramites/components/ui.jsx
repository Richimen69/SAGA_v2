// features/rppTramites/components/ui.jsx — piezas visuales compartidas del módulo RPP
import { useEffect } from "react";
import { X, Paperclip, FileText, FileCheck, Receipt, FileCode, Banknote } from "lucide-react";

export const inputBase =
  "w-full rounded-[10px] border bg-white px-3 text-sm text-gray-900 placeholder:text-gray-500 focus:outline-none focus:ring-2 focus:ring-[#003f4f] disabled:bg-gray-100 disabled:text-gray-500";
export const inputCls = (error) => `${inputBase} h-11 ${error ? "border-red-400" : "border-gray-300"}`;

export const btnPrimary =
  "h-11 rounded-[10px] bg-[#003f4f] px-5 text-sm font-semibold text-white hover:bg-[#002b36] disabled:opacity-50 disabled:cursor-not-allowed";
export const btnSecondary =
  "h-11 rounded-[10px] border border-gray-300 bg-white px-5 text-sm font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50";

export const money = (v) =>
  Number(v ?? 0).toLocaleString("es-MX", { style: "currency", currency: "MXN" });

export function Field({ label, required, error, hint, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-gray-700">
        {label}
        {required && <span className="text-red-500"> *</span>}
      </span>
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-gray-500">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-red-600">{error}</span>}
    </label>
  );
}

export function ModalShell({ title, subtitle, onClose, footer, children, wide }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose?.();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true">
      <div className={`flex max-h-[92vh] w-full flex-col rounded-2xl bg-white shadow-xl ${wide ? "max-w-3xl" : "max-w-xl"}`}>
        <div className="flex items-start justify-between border-b border-gray-200 px-6 py-4">
          <div>
            <h2 className="text-lg font-semibold text-gray-900">{title}</h2>
            {subtitle && <p className="text-sm text-gray-500">{subtitle}</p>}
          </div>
          <button type="button" onClick={onClose} aria-label="Cerrar" className="rounded-lg p-1 text-gray-500 hover:bg-gray-100">
            <X size={20} />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>
        {footer && <div className="flex justify-end gap-3 border-t border-gray-200 px-6 py-4">{footer}</div>}
      </div>
    </div>
  );
}

const ESTATUS = {
  EN_PROCESO: ["En proceso", "bg-amber-100 text-amber-800"],
  EN_ESPERA_PAGO: ["En espera de pago", "bg-blue-100 text-blue-800"],
  TERMINADO: ["Terminado", "bg-emerald-100 text-emerald-800"],
};
// Estilos de tile (filtro) por estatus
export const ESTATUS_TILE = {
  EN_PROCESO: { activo: "border-amber-400 bg-amber-50 ring-2 ring-amber-300", punto: "bg-amber-500" },
  EN_ESPERA_PAGO: { activo: "border-blue-400 bg-blue-50 ring-2 ring-blue-300", punto: "bg-blue-500" },
  TERMINADO: { activo: "border-emerald-400 bg-emerald-50 ring-2 ring-emerald-300", punto: "bg-emerald-500" },
};
export const ESTATUS_OPCIONES = Object.entries(ESTATUS).map(([v, [l]]) => ({ value: v, label: l }));

export function EstatusBadge({ estatus }) {
  const [label, cls] = ESTATUS[estatus] ?? [estatus, "bg-gray-100 text-gray-700"];
  return <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ${cls}`}>{label}</span>;
}

/** Selector de archivo con el estilo del módulo. */
export function ArchivoInput({ label, accept, file, onChange, required, error, hint }) {
  return (
    <Field label={label} required={required} error={error} hint={hint}>
      <span className={`flex h-11 cursor-pointer items-center gap-2 rounded-[10px] border bg-white px-3 text-sm hover:bg-gray-50 focus-within:ring-2 focus-within:ring-[#003f4f] ${error ? "border-red-400" : "border-gray-300"}`}>
        <Paperclip size={16} className="shrink-0 text-gray-500" />
        <span className={`flex-1 truncate ${file ? "text-gray-900" : "text-gray-500"}`}>{file ? file.name : "Seleccionar archivo…"}</span>
        <input
          type="file"
          accept={accept}
          aria-label={label}
          className="sr-only"
          onChange={(e) => onChange(e.target.files?.[0] ?? null)}
        />
      </span>
    </Field>
  );
}

export function EnlaceArchivo({ url, label }) {
  if (!url) return <span className="text-gray-400">—</span>;
  return (
    <a href={url} target="_blank" rel="noreferrer" className="text-[#003f4f] underline hover:text-[#002b36]">
      {label}
    </a>
  );
}

const DOCS = [
  { campo: "documento", label: "Documento", Icon: FileText, color: "text-gray-700" },
  { campo: "certificado", label: "Certificado", Icon: FileCheck, color: "text-emerald-600" },
  { campo: "factura_pdf", label: "Factura PDF", Icon: Receipt, color: "text-red-600", facturaOpcional: true },
  { campo: "factura_xml", label: "Factura XML", Icon: FileCode, color: "text-violet-600", facturaOpcional: true },
  { campo: "comprobante_pago", label: "Comprobante de pago", Icon: Banknote, color: "text-blue-600" },
];

/** Iconos de los documentos del trámite: de color y con enlace si existen, en gris tenue si faltan. */
export function IconosDocumentos({ tramite }) {
  return (
    <div className="flex items-center gap-1.5">
      {DOCS.filter((d) => !(d.facturaOpcional && tramite.es_local && !tramite[d.campo])).map(({ campo, label, Icon, color }) => {
        const url = tramite[campo];
        return url ? (
          <a key={campo} href={url} target="_blank" rel="noreferrer" title={label} aria-label={label}
            onClick={(e) => e.stopPropagation()} className={`rounded p-0.5 hover:bg-gray-100 ${color}`}>
            <Icon size={18} />
          </a>
        ) : (
          <span key={campo} title={`Sin ${label.toLowerCase()}`} className="p-0.5 text-gray-300">
            <Icon size={18} aria-hidden="true" />
          </span>
        );
      })}
    </div>
  );
}

/** Desglose fiscal (fórmula del Excel de honorarios). Acepta el de un trámite o el `desglose` de un lote. */
export function Desglose({ d, titulo = "Bruto y neto" }) {
  if (!d) return null;
  const subtotal = d.subtotal ?? d.total;
  const fila = (label, valor, extra = "") => (
    <div className={`flex justify-between ${extra}`}><dt>{label}</dt><dd className="tabular-nums">{valor}</dd></div>
  );
  return (
    <dl className="space-y-1 text-sm text-gray-800" aria-label={titulo}>
      {fila("Subtotal (bruto)", money(subtotal), "font-semibold")}
      {fila("+ IVA", money(d.iva))}
      {fila("Total de la factura", money(d.total_factura))}
      {fila("− Retención ISR", money(d.retencion_isr), "text-gray-600")}
      {fila("− Retención IVA", money(d.retencion_iva), "text-gray-600")}
      {fila("Neto a depositar", money(d.neto), "border-t border-gray-300 pt-1 text-base font-bold text-[#003f4f]")}
    </dl>
  );
}
