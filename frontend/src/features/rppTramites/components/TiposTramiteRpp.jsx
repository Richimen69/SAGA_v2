// features/rppTramites/components/TiposTramiteRpp.jsx — trámites, tiempos de entrega y costos por municipio
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { Field, ModalShell, btnPrimary, btnSecondary, inputCls, money } from "./ui";
import {
  deleteCostoMunicipioRpp, deleteTiempoEntregaRpp, deleteTipoTramiteRpp, getEstadosRpp, getTiposTramiteRpp,
  lista, mensajeError, saveCostoMunicipioRpp, saveTiempoEntregaRpp, saveTipoTramiteRpp,
} from "../services/rppTramites.service";

/** Mini formulario en línea para agregar una fila (tiempo o costo por municipio). */
function FilaNueva({ campos, onAgregar, etiqueta }) {
  const inicial = Object.fromEntries(campos.map((c) => [c.k, ""]));
  const [v, setV] = useState(inicial);
  const [ocupado, setOcupado] = useState(false);
  const agregar = async () => {
    if (campos.some((c) => c.requerido && !String(v[c.k]).trim())) { toast.error("Completa los campos"); return; }
    setOcupado(true);
    try { await onAgregar(v); setV(inicial); } finally { setOcupado(false); }
  };
  return (
    <div className="mt-2 flex flex-wrap items-end gap-2">
      {campos.map((c) => (
        <div key={c.k} className={c.ancho ?? "w-36"}>
          <input className={inputCls()} type={c.tipo ?? "text"} min={c.tipo === "number" ? 0 : undefined} step={c.step}
            placeholder={c.label} aria-label={`${etiqueta}: ${c.label}`} value={v[c.k]}
            onChange={(e) => setV((p) => ({ ...p, [c.k]: e.target.value }))} />
        </div>
      ))}
      <button type="button" className={btnSecondary} onClick={agregar} disabled={ocupado} aria-label={`Agregar ${etiqueta}`}>
        <Plus size={16} className="inline" /> Agregar
      </button>
    </div>
  );
}

/** Alta de un costo por municipio: Estado → Municipio → Costo. */
function FilaCostoMunicipio({ estados, yaConCosto, onAgregar }) {
  const [estado, setEstado] = useState("");
  const [municipio, setMunicipio] = useState("");
  const [costo, setCosto] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const municipios = (estados.find((e) => String(e.id) === String(estado))?.municipios ?? []).filter((m) => !yaConCosto.has(m.id));
  const agregar = async () => {
    if (!municipio || costo === "") { toast.error("Elige estado, municipio y costo"); return; }
    setOcupado(true);
    try { await onAgregar({ municipio, costo }); setMunicipio(""); setCosto(""); } finally { setOcupado(false); }
  };
  return (
    <div className="mt-2 flex flex-wrap items-end gap-2">
      <select className={`${inputCls()} w-48`} value={estado} aria-label="Costo: Estado"
        onChange={(e) => { setEstado(e.target.value); setMunicipio(""); }}>
        <option value="">Estado…</option>
        {estados.map((e) => <option key={e.id} value={e.id}>{e.nombre}</option>)}
      </select>
      <select className={`${inputCls()} w-48`} value={municipio} disabled={!estado} aria-label="Costo: Municipio" onChange={(e) => setMunicipio(e.target.value)}>
        <option value="">Municipio…</option>
        {municipios.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
      </select>
      <input className={`${inputCls()} w-28`} type="number" min="0" step="0.01" placeholder="Costo" aria-label="Costo: Costo"
        value={costo} onChange={(e) => setCosto(e.target.value)} />
      <button type="button" className={btnSecondary} onClick={agregar} disabled={ocupado} aria-label="Agregar municipio"><Plus size={16} className="inline" /> Agregar</button>
    </div>
  );
}

function TipoModal({ inicial, onClose, onCambio }) {
  const [tipo, setTipo] = useState(inicial.id ? inicial : null);
  const [nombre, setNombre] = useState(inicial.nombre ?? "");
  const [costo, setCosto] = useState(inicial.costo_base ?? "");
  const [activo, setActivo] = useState(inicial.activo ?? true);
  const [guardando, setGuardando] = useState(false);
  const [estados, setEstados] = useState([]);
  useEffect(() => {
    getEstadosRpp().then((d) => setEstados(lista(d))).catch((e) => toast.error(mensajeError(e, "No se pudieron cargar los estados")));
  }, []);

  const recargar = async () => {
    const todos = lista(await getTiposTramiteRpp());
    const actual = todos.find((t) => t.id === tipo?.id);
    if (actual) setTipo(actual);
    onCambio();
  };

  const guardar = async () => {
    if (!nombre.trim() || costo === "") { toast.error("Nombre y costo base son obligatorios"); return; }
    setGuardando(true);
    try {
      const r = await saveTipoTramiteRpp({ nombre: nombre.trim(), costo_base: costo, activo }, tipo?.id);
      setTipo(r);
      toast.success(tipo ? "Trámite actualizado" : "Trámite creado: ahora agrega tiempos de entrega y costos por municipio");
      onCambio();
    } catch (e) { toast.error(mensajeError(e, "No se pudo guardar")); }
    finally { setGuardando(false); }
  };

  const quitar = async (fn, id) => {
    try { await fn(id); await recargar(); } catch (e) { toast.error(mensajeError(e, "No se pudo eliminar")); }
  };

  return (
    <ModalShell wide onClose={onClose} title={tipo ? "Editar trámite" : "Nuevo trámite"}
      footer={<button type="button" className={btnSecondary} onClick={onClose}>Cerrar</button>}>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-[1fr_180px_auto] md:items-end">
        <Field label="Nombre" required>
          <input className={inputCls()} value={nombre} onChange={(e) => setNombre(e.target.value)} aria-label="Nombre del trámite" />
        </Field>
        <Field label="Costo base" required>
          <input className={inputCls()} type="number" min="0" step="0.01" value={costo} onChange={(e) => setCosto(e.target.value)} aria-label="Costo base" />
        </Field>
        <button type="button" className={btnPrimary} onClick={guardar} disabled={guardando}>{guardando ? "Guardando…" : "Guardar"}</button>
      </div>
      <label className="mt-3 flex items-center gap-2 text-sm text-gray-700">
        <input type="checkbox" className="h-4 w-4 accent-[#003f4f]" checked={activo} onChange={(e) => setActivo(e.target.checked)} /> Activo
      </label>

      {tipo && (
        <>
          <h3 className="mb-1 mt-6 text-sm font-semibold text-gray-900">Tiempos de entrega</h3>
          <p className="text-xs text-gray-500">El recargo se suma al costo del trámite.</p>
          <ul className="mt-2 divide-y divide-gray-100 rounded-xl border border-gray-200 text-sm">
            {(tipo.tiempos_entrega ?? []).length === 0 && <li className="px-3 py-3 text-gray-500">Sin tiempos de entrega: no se podrán registrar trámites.</li>}
            {(tipo.tiempos_entrega ?? []).map((t) => (
              <li key={t.id} className="flex items-center justify-between px-3 py-2">
                <span>{t.nombre} · {t.dias} {t.dias === 1 ? "día" : "días"} · recargo {money(t.recargo)}{!t.activo && " (inactivo)"}</span>
                <button type="button" aria-label={`Eliminar tiempo ${t.nombre}`} className="rounded p-1.5 text-red-600 hover:bg-red-50"
                  onClick={() => quitar(deleteTiempoEntregaRpp, t.id)}><Trash2 size={15} /></button>
              </li>
            ))}
          </ul>
          <FilaNueva etiqueta="tiempo" campos={[
            { k: "nombre", label: "Nombre", requerido: true },
            { k: "dias", label: "Días", tipo: "number", requerido: true, ancho: "w-24" },
            { k: "recargo", label: "Recargo", tipo: "number", step: "0.01", requerido: true, ancho: "w-28" },
          ]} onAgregar={async (v) => {
            try { await saveTiempoEntregaRpp({ ...v, tipo_tramite: tipo.id }); await recargar(); }
            catch (e) { toast.error(mensajeError(e, "No se pudo agregar")); }
          }} />

          <h3 className="mb-1 mt-6 text-sm font-semibold text-gray-900">Costo por municipio</h3>
          <p className="text-xs text-gray-500">Si el municipio no está aquí se usa el costo base. Los municipios se administran en la pestaña «Estados y municipios».</p>
          <ul className="mt-2 divide-y divide-gray-100 rounded-xl border border-gray-200 text-sm">
            {(tipo.costos_municipio ?? []).length === 0 && <li className="px-3 py-3 text-gray-500">Todos los municipios usan el costo base.</li>}
            {(tipo.costos_municipio ?? []).map((c) => (
              <li key={c.id} className="flex items-center justify-between px-3 py-2">
                <span>{c.municipio_nombre}, {c.estado_nombre} · {money(c.costo)}</span>
                <button type="button" aria-label={`Eliminar costo ${c.municipio_nombre}`} className="rounded p-1.5 text-red-600 hover:bg-red-50"
                  onClick={() => quitar(deleteCostoMunicipioRpp, c.id)}><Trash2 size={15} /></button>
              </li>
            ))}
          </ul>
          <FilaCostoMunicipio estados={estados} yaConCosto={new Set((tipo.costos_municipio ?? []).map((c) => c.municipio))}
            onAgregar={async (v) => {
              try { await saveCostoMunicipioRpp({ ...v, tipo_tramite: tipo.id }); await recargar(); }
              catch (e) { toast.error(mensajeError(e, "No se pudo agregar")); }
            }} />
        </>
      )}
    </ModalShell>
  );
}

export default function TiposTramiteRpp() {
  const [items, setItems] = useState([]);
  const [modal, setModal] = useState(null);
  const cargar = useCallback(() => {
    getTiposTramiteRpp().then((d) => setItems(lista(d))).catch((e) => toast.error(mensajeError(e, "No se pudo cargar")));
  }, []);
  useEffect(() => { cargar(); }, [cargar]);

  const eliminar = async (t) => {
    if (!window.confirm(`¿Eliminar el trámite «${t.nombre}»?`)) return;
    try { await deleteTipoTramiteRpp(t.id); toast.success("Eliminado"); cargar(); }
    catch (e) { toast.error(mensajeError(e, "No se pudo eliminar")); }
  };

  return (
    <section>
      <div className="mb-3 flex justify-end">
        <button type="button" className={btnPrimary} onClick={() => setModal({})}><Plus size={16} className="mr-1 inline" /> Nuevo trámite</button>
      </div>
      <div className="overflow-x-auto rounded-2xl border border-gray-200 bg-white">
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead className="bg-gray-50 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
            <tr><th className="px-4 py-3">Trámite</th><th className="px-4 py-3 text-right">Costo base</th><th className="px-4 py-3">Tiempos</th><th className="px-4 py-3">Municipios</th><th className="px-4 py-3">Estado</th><th className="px-4 py-3" /></tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {items.length === 0 && <tr><td colSpan={6} className="px-4 py-8 text-center text-gray-500">Sin trámites.</td></tr>}
            {items.map((t) => (
              <tr key={t.id}>
                <td className="px-4 py-3 font-medium text-gray-900">{t.nombre}</td>
                <td className="px-4 py-3 text-right tabular-nums">{money(t.costo_base)}</td>
                <td className="px-4 py-3">{(t.tiempos_entrega ?? []).length}</td>
                <td className="px-4 py-3">{(t.costos_municipio ?? []).length}</td>
                <td className="px-4 py-3">{t.activo ? "Activo" : "Inactivo"}</td>
                <td className="px-4 py-3 text-right">
                  <button type="button" aria-label={`Editar ${t.nombre}`} className="rounded p-2 text-gray-600 hover:bg-gray-100" onClick={() => setModal(t)}><Pencil size={16} /></button>
                  <button type="button" aria-label={`Eliminar ${t.nombre}`} className="rounded p-2 text-red-600 hover:bg-red-50" onClick={() => eliminar(t)}><Trash2 size={16} /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {modal && <TipoModal inicial={modal} onClose={() => setModal(null)} onCambio={cargar} />}
    </section>
  );
}
