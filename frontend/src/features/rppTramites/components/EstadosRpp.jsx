// features/rppTramites/components/EstadosRpp.jsx — catálogo Estado > Municipios
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Plus, Trash2 } from "lucide-react";
import { Field, btnPrimary, btnSecondary, inputBase, inputCls } from "./ui";
import {
  cargaMasivaMunicipiosRpp, crearMunicipioRpp, deleteEstadoRpp, deleteMunicipioRpp,
  getEstadosRpp, lista, mensajeError, saveEstadoRpp,
} from "../services/rppTramites.service";

export default function EstadosRpp() {
  const [estados, setEstados] = useState([]);
  const [selId, setSelId] = useState(null);
  const [nuevoEstado, setNuevoEstado] = useState("");
  const [nuevoMun, setNuevoMun] = useState("");
  const [masivo, setMasivo] = useState("");
  const [verMasivo, setVerMasivo] = useState(false);
  const [filtro, setFiltro] = useState("");

  const cargar = useCallback(async () => {
    try { setEstados(lista(await getEstadosRpp())); }
    catch (e) { toast.error(mensajeError(e, "No se pudo cargar")); }
  }, []);
  useEffect(() => { cargar(); }, [cargar]);

  const sel = useMemo(() => estados.find((e) => e.id === selId), [estados, selId]);
  const municipios = useMemo(
    () => (sel?.municipios ?? []).filter((m) => m.nombre.toLowerCase().includes(filtro.trim().toLowerCase())),
    [sel, filtro],
  );

  const accion = async (fn, ok) => {
    try { const r = await fn(); if (ok) toast.success(typeof ok === "function" ? ok(r) : ok); await cargar(); return r; }
    catch (e) { toast.error(mensajeError(e)); }
  };

  const agregarEstado = async () => {
    if (!nuevoEstado.trim()) return;
    const r = await accion(() => saveEstadoRpp({ nombre: nuevoEstado.trim(), activo: true }), "Estado agregado");
    if (r) { setNuevoEstado(""); setSelId(r.id); }
  };
  const agregarMunicipio = async () => {
    if (!nuevoMun.trim()) return;
    const r = await accion(() => crearMunicipioRpp({ estado: sel.id, nombre: nuevoMun.trim() }), "Municipio agregado");
    if (r) setNuevoMun("");
  };
  const cargaMasiva = async () => {
    const nombres = masivo.split(/\r?\n|,/).map((n) => n.trim()).filter(Boolean);
    if (!nombres.length) return;
    const r = await accion(() => cargaMasivaMunicipiosRpp(sel.id, nombres),
      (x) => `${x.creados} municipios creados${x.ya_existian ? `, ${x.ya_existian} ya existían` : ""}`);
    if (r) { setMasivo(""); setVerMasivo(false); }
  };
  const quitarEstado = (e) => {
    if (!window.confirm(`¿Eliminar el estado «${e.nombre}» y sus municipios?`)) return;
    accion(async () => {
      for (const m of e.municipios) await deleteMunicipioRpp(m.id);
      await deleteEstadoRpp(e.id);
      if (selId === e.id) setSelId(null);
    }, "Estado eliminado");
  };

  return (
    <section className="grid grid-cols-1 gap-5 md:grid-cols-[320px_1fr]">
      <div>
        <div className="mb-3 flex gap-2">
          <input className={inputCls()} placeholder="Nuevo estado" value={nuevoEstado} aria-label="Nuevo estado"
            onChange={(e) => setNuevoEstado(e.target.value)} onKeyDown={(e) => e.key === "Enter" && agregarEstado()} />
          <button type="button" className={btnSecondary} onClick={agregarEstado} aria-label="Agregar estado"><Plus size={16} /></button>
        </div>
        <ul className="max-h-[60vh] divide-y divide-gray-100 overflow-y-auto rounded-2xl border border-gray-200 bg-white text-sm">
          {estados.length === 0 && <li className="px-4 py-6 text-center text-gray-500">Sin estados. Agrégalos aquí o con el comando <code>cargar_estados_rpp</code>.</li>}
          {estados.map((e) => (
            <li key={e.id} className={`flex items-center justify-between ${selId === e.id ? "bg-[#e6f0f2]" : "hover:bg-gray-50"}`}>
              <button type="button" className="flex-1 px-4 py-3 text-left" onClick={() => { setSelId(e.id); setFiltro(""); }}>
                <span className="font-medium text-gray-900">{e.nombre}</span>
                <span className="ml-2 text-xs text-gray-500">{e.municipios.length} {e.municipios.length === 1 ? "municipio" : "municipios"}</span>
              </button>
              <button type="button" aria-label={`Eliminar estado ${e.nombre}`} className="mr-2 rounded p-1.5 text-red-600 hover:bg-red-50" onClick={() => quitarEstado(e)}>
                <Trash2 size={15} />
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div className="rounded-2xl border border-gray-200 bg-white p-4">
        {!sel ? (
          <p className="py-10 text-center text-sm text-gray-500">Elige un estado para ver y administrar sus municipios.</p>
        ) : (
          <>
            <h2 className="mb-3 text-lg font-semibold text-gray-900">Municipios de {sel.nombre}</h2>
            <div className="mb-3 flex flex-wrap gap-2">
              <input className={`${inputCls()} max-w-xs`} placeholder="Nuevo municipio" value={nuevoMun} aria-label="Nuevo municipio"
                onChange={(e) => setNuevoMun(e.target.value)} onKeyDown={(e) => e.key === "Enter" && agregarMunicipio()} />
              <button type="button" className={btnPrimary} onClick={agregarMunicipio}>Agregar</button>
              <button type="button" className={btnSecondary} onClick={() => setVerMasivo((v) => !v)}>Pegar lista</button>
              <input className={`${inputCls()} ml-auto max-w-[200px]`} placeholder="Filtrar" value={filtro} aria-label="Filtrar municipios"
                onChange={(e) => setFiltro(e.target.value)} />
            </div>
            {verMasivo && (
              <div className="mb-3 rounded-xl bg-gray-50 p-3">
                <Field label="Un municipio por línea (o separados por coma)">
                  <textarea rows={5} className={`${inputBase} border-gray-300 py-2`} value={masivo} aria-label="Lista de municipios"
                    onChange={(e) => setMasivo(e.target.value)} />
                </Field>
                <button type="button" className={`${btnPrimary} mt-2`} onClick={cargaMasiva}>Cargar municipios</button>
              </div>
            )}
            <ul className="grid max-h-[50vh] grid-cols-1 gap-x-4 overflow-y-auto sm:grid-cols-2 lg:grid-cols-3">
              {municipios.length === 0 && <li className="col-span-full py-6 text-center text-sm text-gray-500">Sin municipios.</li>}
              {municipios.map((m) => (
                <li key={m.id} className="flex items-center justify-between border-b border-gray-100 py-1.5 text-sm">
                  <span>{m.nombre}</span>
                  <button type="button" aria-label={`Eliminar municipio ${m.nombre}`} className="rounded p-1 text-red-600 hover:bg-red-50"
                    onClick={() => accion(() => deleteMunicipioRpp(m.id), "Municipio eliminado")}><Trash2 size={14} /></button>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}
