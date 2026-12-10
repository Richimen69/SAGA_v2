// features/rppTramites/components/AfianzadorasRpp.jsx — catálogo de afianzadoras del RPP
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { Field, ModalShell, btnPrimary, btnSecondary, inputBase, inputCls } from "./ui";
import {
  crearOficinaRpp, deleteAfianzadoraRpp, deleteOficinaRpp, getAfianzadorasRpp, lista, mensajeError, saveAfianzadoraRpp,
} from "../services/rppTramites.service";

const VACIA = {
  nombre: "", correo: "", nombre_persona: "", es_local: false, envia_correo: true, maneja_oficinas: false, activo: true,
  plantilla_asunto: "", plantilla_correo: "",
};
const VARIABLES = ["nombre_persona", "folio_registral", "nombre_cliente", "afianzadora", "tipo_tramite", "direccion", "estado", "municipio", "oficina"];

function Check({ label, hint, checked, onChange }) {
  return (
    <label className="flex cursor-pointer items-start gap-3 rounded-[10px] border border-gray-200 p-3 hover:bg-gray-50">
      <input type="checkbox" className="mt-1 h-4 w-4 accent-[#003f4f]" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>
        <span className="block text-sm font-medium text-gray-900">{label}</span>
        <span className="block text-xs text-gray-500">{hint}</span>
      </span>
    </label>
  );
}

function OficinasAfianzadora({ afianzadora, onCambio }) {
  const [oficinas, setOficinas] = useState(afianzadora.oficinas ?? []);
  const [nombre, setNombre] = useState("");

  const agregar = async () => {
    if (!nombre.trim()) return;
    try {
      const o = await crearOficinaRpp({ afianzadora: afianzadora.id, nombre: nombre.trim() });
      setOficinas((p) => [...p, o]);
      setNombre("");
      onCambio();
    } catch (e) { toast.error(mensajeError(e, "No se pudo agregar la oficina")); }
  };
  const quitar = async (o) => {
    try {
      await deleteOficinaRpp(o.id);
      setOficinas((p) => p.filter((x) => x.id !== o.id));
      onCambio();
    } catch (e) { toast.error(mensajeError(e, "No se pudo eliminar la oficina")); }
  };

  return (
    <div className="md:col-span-2 rounded-xl border border-gray-200 p-4">
      <h3 className="text-sm font-semibold text-gray-900">Oficinas</h3>
      <p className="text-xs text-gray-500">Se eligen al registrar un trámite de esta afianzadora.</p>
      <ul className="mt-2 divide-y divide-gray-100 rounded-xl border border-gray-200 text-sm">
        {oficinas.length === 0 && <li className="px-3 py-3 text-gray-500">Sin oficinas.</li>}
        {oficinas.map((o) => (
          <li key={o.id} className="flex items-center justify-between px-3 py-2">
            <span>{o.nombre}</span>
            <button type="button" aria-label={`Eliminar oficina ${o.nombre}`} className="rounded p-1.5 text-red-600 hover:bg-red-50" onClick={() => quitar(o)}>
              <Trash2 size={15} />
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-2 flex gap-2">
        <input className={inputCls()} placeholder="Nueva oficina" value={nombre} aria-label="Nueva oficina"
          onChange={(e) => setNombre(e.target.value)} onKeyDown={(e) => e.key === "Enter" && agregar()} />
        <button type="button" className={btnSecondary} onClick={agregar} aria-label="Agregar oficina"><Plus size={16} className="inline" /> Agregar</button>
      </div>
    </div>
  );
}

function AfianzadoraModal({ inicial, onClose, onGuardado }) {
  const [f, setF] = useState({ ...VACIA, ...inicial });
  const [errores, setErrores] = useState({});
  const [guardando, setGuardando] = useState(false);
  const set = (k) => (e) => { setF((p) => ({ ...p, [k]: e.target.value })); setErrores((p) => ({ ...p, [k]: undefined })); };

  const guardar = async () => {
    const e = {};
    if (!f.nombre.trim()) e.nombre = "Obligatorio";
    if (f.envia_correo) {
      if (!/^\S+@\S+\.\S+$/.test(f.correo.trim())) e.correo = "Correo inválido";
      if (!f.nombre_persona.trim()) e.nombre_persona = "Obligatorio";
    }
    setErrores(e);
    if (Object.keys(e).length) { toast.error("Revisa los campos marcados"); return; }
    setGuardando(true);
    try {
      await saveAfianzadoraRpp({ ...f, nombre: f.nombre.trim(), correo: f.correo.trim(), nombre_persona: f.nombre_persona.trim() }, f.id);
      toast.success("Afianzadora guardada");
      onGuardado();
      onClose();
    } catch (err) {
      toast.error(mensajeError(err, "No se pudo guardar"));
    } finally { setGuardando(false); }
  };

  return (
    <ModalShell wide onClose={onClose} title={f.id ? "Editar afianzadora" : "Nueva afianzadora"}
      subtitle="Catálogo propio del RPP"
      footer={<>
        <button type="button" className={btnSecondary} onClick={onClose} disabled={guardando}>Cancelar</button>
        <button type="button" className={btnPrimary} onClick={guardar} disabled={guardando}>{guardando ? "Guardando…" : "Guardar"}</button>
      </>}>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Field label="Nombre" required error={errores.nombre}>
          <input className={inputCls(errores.nombre)} value={f.nombre} onChange={set("nombre")} aria-label="Nombre" />
        </Field>
        <Field label="Nombre de la persona" required={f.envia_correo} error={errores.nombre_persona} hint="A quien va dirigido el correo.">
          <input className={inputCls(errores.nombre_persona)} value={f.nombre_persona} onChange={set("nombre_persona")} aria-label="Nombre de la persona" />
        </Field>
        <div className="md:col-span-2">
          <Field label="Correo electrónico" required={f.envia_correo} error={errores.correo}>
            <input type="email" className={inputCls(errores.correo)} value={f.correo} onChange={set("correo")} aria-label="Correo electrónico" />
          </Field>
        </div>
        <Check label="Enviar correos a esta afianzadora" hint="Si lo apagas, el sistema no manda correos: solo se cargan los archivos y el flujo avanza igual."
          checked={f.envia_correo} onChange={(v) => setF((p) => ({ ...p, envia_correo: v }))} />
        <Check label="Es local" hint="El correo lleva solo los certificados; la factura es opcional y se manda aparte a un correo que se captura. Si no es local, la factura va en el mismo correo."
          checked={f.es_local} onChange={(v) => setF((p) => ({ ...p, es_local: v }))} />
        <Check label="Maneja oficinas" hint="El formulario del trámite pedirá la oficina."
          checked={f.maneja_oficinas} onChange={(v) => setF((p) => ({ ...p, maneja_oficinas: v }))} />
        <div className="md:col-span-2">
          <Field label="Asunto del correo" hint="Opcional. Si lo dejas vacío se usa uno por defecto.">
            <input className={inputCls()} value={f.plantilla_asunto} onChange={set("plantilla_asunto")} aria-label="Asunto del correo" />
          </Field>
        </div>
        <div className="md:col-span-2">
          <Field label="Plantilla del correo" hint={`Variables: ${VARIABLES.map((v) => `{{${v}}}`).join(" ")}`}>
            <textarea rows={6} className={`${inputBase} border-gray-300 py-2`} value={f.plantilla_correo} onChange={set("plantilla_correo")} aria-label="Plantilla del correo" />
          </Field>
        </div>
        {f.maneja_oficinas && (f.id
          ? <OficinasAfianzadora afianzadora={f} onCambio={onGuardado} />
          : <p className="md:col-span-2 text-xs text-gray-500">Guarda la afianzadora para poder agregar sus oficinas.</p>)}
        <Check label="Activa" hint="Las inactivas no aparecen al crear trámites."
          checked={f.activo} onChange={(v) => setF((p) => ({ ...p, activo: v }))} />
      </div>
    </ModalShell>
  );
}

export default function AfianzadorasRpp() {
  const [items, setItems] = useState([]);
  const [modal, setModal] = useState(null);

  const cargar = useCallback(() => {
    getAfianzadorasRpp().then((d) => setItems(lista(d))).catch((e) => toast.error(mensajeError(e, "No se pudo cargar")));
  }, []);
  useEffect(() => { cargar(); }, [cargar]);

  const eliminar = async (a) => {
    if (!window.confirm(`¿Eliminar la afianzadora «${a.nombre}»?`)) return;
    try { await deleteAfianzadoraRpp(a.id); toast.success("Eliminada"); cargar(); }
    catch (e) { toast.error(mensajeError(e, "No se pudo eliminar")); }
  };

  return (
    <section>
      <div className="mb-3 flex justify-end">
        <button type="button" className={btnPrimary} onClick={() => setModal({})}><Plus size={16} className="mr-1 inline" /> Nueva afianzadora</button>
      </div>
      <div className="overflow-x-auto rounded-2xl border border-gray-200 bg-white">
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead className="bg-gray-50 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
            <tr><th className="px-4 py-3">Nombre</th><th className="px-4 py-3">Contacto</th><th className="px-4 py-3">Tipo</th><th className="px-4 py-3">Oficinas</th><th className="px-4 py-3">Estado</th><th className="px-4 py-3" /></tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {items.length === 0 && <tr><td colSpan={6} className="px-4 py-8 text-center text-gray-500">Sin afianzadoras.</td></tr>}
            {items.map((a) => (
              <tr key={a.id}>
                <td className="px-4 py-3 font-medium text-gray-900">{a.nombre}</td>
                <td className="px-4 py-3">{a.envia_correo === false
                  ? <span className="text-gray-500">Sin envío de correos</span>
                  : <>{a.nombre_persona}<span className="block text-xs text-gray-500">{a.correo}</span></>}</td>
                <td className="px-4 py-3">{a.es_local ? "Local" : "No local"}</td>
                <td className="px-4 py-3">{a.maneja_oficinas ? `Sí (${(a.oficinas ?? []).length})` : "No"}</td>
                <td className="px-4 py-3">{a.activo ? "Activa" : "Inactiva"}</td>
                <td className="px-4 py-3 text-right">
                  <button type="button" aria-label={`Editar ${a.nombre}`} className="rounded p-2 text-gray-600 hover:bg-gray-100" onClick={() => setModal(a)}><Pencil size={16} /></button>
                  <button type="button" aria-label={`Eliminar ${a.nombre}`} className="rounded p-2 text-red-600 hover:bg-red-50" onClick={() => eliminar(a)}><Trash2 size={16} /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {modal && <AfianzadoraModal inicial={modal} onClose={() => setModal(null)} onGuardado={cargar} />}
    </section>
  );
}
