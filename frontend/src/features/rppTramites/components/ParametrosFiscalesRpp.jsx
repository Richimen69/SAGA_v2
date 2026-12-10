// features/rppTramites/components/ParametrosFiscalesRpp.jsx
// Parámetros de la fórmula de honorarios (misma del Excel): IVA, retención de ISR y retención de IVA.
// Solo afectan a los trámites y lotes que se creen después: lo ya creado conserva sus tasas.
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Field, btnPrimary, inputCls, money } from "./ui";
import { getParametrosFiscalesRpp, mensajeError, saveParametrosFiscalesRpp } from "../services/rppTramites.service";

const DOS_TERCIOS = 2 / 3;

// "16" o "16%" → 0.16
export const aFraccionPorcentaje = (txt) => {
  const n = Number(String(txt).replace("%", "").trim());
  return Number.isFinite(n) && String(txt).trim() !== "" ? n / 100 : NaN;
};
// "2/3", "66.67%" o "0.6667" → fracción
export const aFraccionLibre = (txt) => {
  const t = String(txt).trim();
  const m = t.match(/^(\d+(?:\.\d+)?)\s*\/\s*(\d+(?:\.\d+)?)$/);
  if (m) return Number(m[2]) ? Number(m[1]) / Number(m[2]) : NaN;
  if (t.endsWith("%")) return aFraccionPorcentaje(t);
  const n = Number(t);
  return Number.isFinite(n) && t !== "" ? (n > 1 ? n / 100 : n) : NaN;
};
const porcentaje = (f) => String(Math.round(Number(f) * 1e6) / 1e4);
const textoRetIva = (f) => (Math.abs(Number(f) - DOS_TERCIOS) < 1e-6 ? "2/3" : `${porcentaje(f)}%`);
const r2 = (x) => Math.round((x + Number.EPSILON) * 100) / 100;

export default function ParametrosFiscalesRpp() {
  const [f, setF] = useState(null);
  const [errores, setErrores] = useState({});
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    getParametrosFiscalesRpp()
      .then((d) => setF({ iva: porcentaje(d.tasa_iva), isr: porcentaje(d.retencion_isr), riva: textoRetIva(d.retencion_iva) }))
      .catch((e) => toast.error(mensajeError(e, "No se pudieron cargar los parámetros")));
  }, []);

  const set = (k) => (e) => { setF((p) => ({ ...p, [k]: e.target.value })); setErrores((p) => ({ ...p, [k]: undefined })); };
  const iva = f ? aFraccionPorcentaje(f.iva) : NaN;
  const isr = f ? aFraccionPorcentaje(f.isr) : NaN;
  const riva = f ? aFraccionLibre(f.riva) : NaN;
  const valido = (x) => Number.isFinite(x) && x >= 0 && x <= 1;

  const guardar = async () => {
    const e = {};
    if (!valido(iva)) e.iva = "Escribe un porcentaje entre 0 y 100";
    if (!valido(isr)) e.isr = "Escribe un porcentaje entre 0 y 100";
    if (!valido(riva)) e.riva = "Escribe 2/3, 66.67% o similar";
    setErrores(e);
    if (Object.keys(e).length) return;
    setGuardando(true);
    try {
      await saveParametrosFiscalesRpp({ tasa_iva: iva.toFixed(4), retencion_isr: isr.toFixed(4), retencion_iva: riva.toFixed(10) });
      toast.success("Parámetros fiscales guardados");
    } catch (err) {
      toast.error(mensajeError(err, "No se pudo guardar (solo el staff puede cambiarlos)"));
    } finally { setGuardando(false); }
  };

  if (!f) return <p className="text-sm text-gray-500">Cargando…</p>;

  // Ejemplo en vivo con $1,000 de subtotal (solo ilustrativo; el cálculo real lo hace el servidor)
  const ejIva = r2(1000 * (valido(iva) ? iva : 0));
  const ejNeto = r2(1000 + ejIva - r2(1000 * (valido(isr) ? isr : 0)) - r2(ejIva * (valido(riva) ? riva : 0)));

  return (
    <section className="max-w-2xl rounded-2xl border border-gray-200 bg-white p-5" aria-label="Parámetros fiscales">
      <h2 className="text-lg font-semibold text-gray-900">Parámetros fiscales</h2>
      <p className="mb-4 text-sm text-gray-600">
        El precio que se captura es el <strong>subtotal (bruto)</strong>. El neto a depositar = subtotal + IVA − retención de ISR − retención de IVA.
        Los cambios solo aplican a trámites y lotes nuevos.
      </p>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Field label="IVA (%)" required error={errores.iva} hint="Sobre el subtotal.">
          <input className={inputCls(errores.iva)} value={f.iva} onChange={set("iva")} aria-label="IVA (%)" inputMode="decimal" />
        </Field>
        <Field label="Retención de ISR (%)" required error={errores.isr} hint="Sobre el subtotal.">
          <input className={inputCls(errores.isr)} value={f.isr} onChange={set("isr")} aria-label="Retención de ISR (%)" inputMode="decimal" />
        </Field>
        <Field label="Retención de IVA (del IVA)" required error={errores.riva} hint="Fracción del IVA: 2/3 o 66.67%.">
          <input className={inputCls(errores.riva)} value={f.riva} onChange={set("riva")} aria-label="Retención de IVA (del IVA)" />
        </Field>
      </div>
      <p className="mt-4 rounded-lg bg-[#e6f0f2] px-3 py-2 text-sm text-[#003f4f]" aria-live="polite">
        Ejemplo: subtotal {money(1000)} → neto a depositar <strong>{money(ejNeto)}</strong>
      </p>
      <div className="mt-4 flex justify-end">
        <button type="button" className={btnPrimary} onClick={guardar} disabled={guardando}>{guardando ? "Guardando…" : "Guardar"}</button>
      </div>
    </section>
  );
}
