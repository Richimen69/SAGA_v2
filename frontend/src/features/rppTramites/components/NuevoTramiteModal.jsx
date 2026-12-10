// features/rppTramites/components/NuevoTramiteModal.jsx
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";
import {
  ArchivoInput, Field, ModalShell, btnPrimary, btnSecondary, inputCls, money,
} from "./ui";
import {
  cotizarRpp, crearMunicipioRpp, crearOficinaRpp, crearTramiteRpp, getAfianzadorasRpp, getEstadosRpp, getTiposTramiteRpp,
  lista, mensajeError,
} from "../services/rppTramites.service";

const VACIO = {
  afianzadora: "", folio_registral: "", nombre_cliente: "", direccion: "",
  estado: "", municipio: "", oficina: "", tipo_tramite: "", tiempo_entrega: "",
};

export default function NuevoTramiteModal({ onClose, onCreado }) {
  const [f, setF] = useState(VACIO);
  const [documento, setDocumento] = useState(null);
  const [afianzadoras, setAfianzadoras] = useState([]);
  const [tipos, setTipos] = useState([]);
  const [estados, setEstados] = useState([]);
  const [nuevoMun, setNuevoMun] = useState(null); // null = oculto; texto = agregando municipio
  const [nuevaOfi, setNuevaOfi] = useState(null); // null = oculto; texto = agregando oficina
  const [errores, setErrores] = useState({});
  const [cotizacion, setCotizacion] = useState(null);
  const [cotizando, setCotizando] = useState(false);
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    Promise.all([getAfianzadorasRpp(), getTiposTramiteRpp(), getEstadosRpp()])
      .then(([a, t, e]) => {
        setAfianzadoras(lista(a).filter((x) => x.activo));
        setTipos(lista(t).filter((x) => x.activo));
        setEstados(lista(e).filter((x) => x.activo));
      })
      .catch((e) => toast.error(mensajeError(e, "No se pudieron cargar los catálogos")));
  }, []);

  const afianzadora = useMemo(() => afianzadoras.find((a) => String(a.id) === String(f.afianzadora)), [afianzadoras, f.afianzadora]);
  const tipo = useMemo(() => tipos.find((t) => String(t.id) === String(f.tipo_tramite)), [tipos, f.tipo_tramite]);
  const tiempos = useMemo(() => (tipo?.tiempos_entrega ?? []).filter((t) => t.activo), [tipo]);
  const oficinas = useMemo(() => (afianzadora?.oficinas ?? []).filter((o) => o.activo), [afianzadora]);
  const estado = useMemo(() => estados.find((e) => String(e.id) === String(f.estado)), [estados, f.estado]);
  const municipios = estado?.municipios ?? [];
  const idsConCosto = useMemo(() => new Set((tipo?.costos_municipio ?? []).map((c) => c.municipio)), [tipo]);
  const hayCostos = (tipo?.costos_municipio ?? []).length > 0;

  const set = (k) => (e) => {
    const v = e.target.value;
    setF((p) => {
      const n = { ...p, [k]: v };
      if (k === "tipo_tramite") n.tiempo_entrega = "";
      if (k === "estado") n.municipio = "";
      if (k === "afianzadora") { n.oficina = ""; setNuevaOfi(null); }
      return n;
    });
    setErrores((p) => ({ ...p, [k]: undefined }));
  };

  // Precio en vivo (el backend es quien calcula; aquí solo se muestra)
  useEffect(() => {
    if (!f.tipo_tramite || !f.tiempo_entrega) { setCotizacion(null); return; }
    let vigente = true;
    setCotizando(true);
    const t = setTimeout(() => {
      cotizarRpp({ tipo_tramite: f.tipo_tramite, tiempo_entrega: f.tiempo_entrega, municipio: f.municipio })
        .then((c) => vigente && setCotizacion(c))
        .catch(() => vigente && setCotizacion(null))
        .finally(() => vigente && setCotizando(false));
    }, 300);
    return () => { vigente = false; clearTimeout(t); };
  }, [f.tipo_tramite, f.tiempo_entrega, f.municipio]);

  const agregarMunicipio = async () => {
    const nombre = (nuevoMun ?? "").trim();
    if (!nombre) return;
    try {
      const m = await crearMunicipioRpp({ estado: f.estado, nombre });
      setEstados((p) => p.map((e) => (e.id === estado.id ? { ...e, municipios: [...e.municipios, m] } : e)));
      setF((p) => ({ ...p, municipio: String(m.id) }));
      setNuevoMun(null);
      toast.success(`Municipio «${m.nombre}» agregado`);
    } catch (e) {
      toast.error(mensajeError(e, "No se pudo agregar el municipio"));
    }
  };

  const agregarOficina = async () => {
    const nombre = (nuevaOfi ?? "").trim();
    if (!nombre) return;
    try {
      const o = await crearOficinaRpp({ afianzadora: afianzadora.id, nombre });
      setAfianzadoras((p) => p.map((a) => (a.id === afianzadora.id ? { ...a, oficinas: [...(a.oficinas ?? []), o] } : a)));
      setF((p) => ({ ...p, oficina: String(o.id) }));
      setNuevaOfi(null);
      toast.success(`Oficina «${o.nombre}» agregada`);
    } catch (e) {
      toast.error(mensajeError(e, "No se pudo agregar la oficina"));
    }
  };

  const validar = () => {
    const e = {};
    const req = ["afianzadora", "folio_registral", "nombre_cliente", "direccion", "estado", "municipio", "tipo_tramite", "tiempo_entrega"];
    req.forEach((k) => { if (!String(f[k]).trim()) e[k] = "Obligatorio"; });
    if (afianzadora?.maneja_oficinas && !f.oficina.trim()) e.oficina = "Esta afianzadora requiere la oficina";
    setErrores(e);
    return Object.keys(e).length === 0;
  };

  const guardar = async () => {
    if (!validar()) { toast.error("Revisa los campos marcados"); return; }
    setGuardando(true);
    try {
      const fd = new FormData();
      Object.entries(f).forEach(([k, v]) => { if (k !== "oficina" || afianzadora?.maneja_oficinas) fd.append(k, String(v).trim()); });
      if (documento) fd.append("documento", documento);
      const creado = await crearTramiteRpp(fd);
      toast.success("Trámite RPP registrado · En proceso");
      onCreado?.(creado);
      onClose();
    } catch (e) {
      toast.error(mensajeError(e, "No se pudo crear el trámite"));
    } finally {
      setGuardando(false);
    }
  };

  return (
    <ModalShell
      title="Nuevo trámite RPP"
      subtitle="Se registra con estatus En proceso"
      onClose={onClose}
      wide
      footer={
        <>
          <button type="button" className={btnSecondary} onClick={onClose} disabled={guardando}>Cancelar</button>
          <button type="button" className={btnPrimary} onClick={guardar} disabled={guardando}>
            {guardando ? "Guardando…" : "Registrar trámite"}
          </button>
        </>
      }
    >
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Field label="Afianzadora" required error={errores.afianzadora}>
          <select className={inputCls(errores.afianzadora)} value={f.afianzadora} onChange={set("afianzadora")} aria-label="Afianzadora">
            <option value="">Seleccionar…</option>
            {afianzadoras.map((a) => <option key={a.id} value={a.id}>{a.nombre}</option>)}
          </select>
        </Field>
        {afianzadora?.maneja_oficinas ? (
          <Field label="Oficina" required error={errores.oficina}>
            <select className={inputCls(errores.oficina)} value={f.oficina} onChange={set("oficina")} aria-label="Oficina">
              <option value="">Seleccionar…</option>
              {oficinas.map((o) => <option key={o.id} value={o.id}>{o.nombre}</option>)}
            </select>
            {nuevaOfi === null && (
              <button type="button" className="mt-1 text-xs font-medium text-[#003f4f] underline" onClick={() => setNuevaOfi("")}>
                ¿No está? Agregar oficina
              </button>
            )}
          </Field>
        ) : <div className="hidden md:block" />}
        {afianzadora?.maneja_oficinas && nuevaOfi !== null && (
          <div className="md:col-span-2 flex items-end gap-2 rounded-[10px] bg-gray-50 p-3">
            <div className="flex-1">
              <Field label={`Nueva oficina de ${afianzadora.nombre}`}>
                <input className={inputCls()} value={nuevaOfi} onChange={(e) => setNuevaOfi(e.target.value)} aria-label="Nueva oficina" />
              </Field>
            </div>
            <button type="button" className={btnPrimary} onClick={agregarOficina}>Agregar</button>
            <button type="button" className={btnSecondary} onClick={() => setNuevaOfi(null)}>Cancelar</button>
          </div>
        )}

        <Field label="Folio registral" required error={errores.folio_registral}>
          <input className={inputCls(errores.folio_registral)} value={f.folio_registral} onChange={set("folio_registral")} aria-label="Folio registral" />
        </Field>
        <Field label="Nombre del cliente" required error={errores.nombre_cliente}>
          <input className={inputCls(errores.nombre_cliente)} value={f.nombre_cliente} onChange={set("nombre_cliente")} aria-label="Nombre del cliente" />
        </Field>

        <div className="md:col-span-2">
          <Field label="Dirección" required error={errores.direccion}>
            <input className={inputCls(errores.direccion)} value={f.direccion} onChange={set("direccion")} aria-label="Dirección" />
          </Field>
        </div>
        <Field label="Estado" required error={errores.estado}>
          <select className={inputCls(errores.estado)} value={f.estado} onChange={set("estado")} aria-label="Estado">
            <option value="">Seleccionar…</option>
            {estados.map((e) => <option key={e.id} value={e.id}>{e.nombre}</option>)}
          </select>
        </Field>
        <Field label="Municipio" required error={errores.municipio}
          hint={hayCostos && f.estado ? "Los marcados con ★ tienen costo propio para este trámite." : undefined}>
          <select className={inputCls(errores.municipio)} value={f.municipio} onChange={set("municipio")} disabled={!estado} aria-label="Municipio">
            <option value="">{estado ? "Seleccionar…" : "Elige primero el estado"}</option>
            {municipios.map((m) => <option key={m.id} value={m.id}>{idsConCosto.has(m.id) ? "★ " : ""}{m.nombre}</option>)}
          </select>
          {estado && nuevoMun === null && (
            <button type="button" className="mt-1 text-xs font-medium text-[#003f4f] underline" onClick={() => setNuevoMun("")}>
              ¿No está? Agregar municipio
            </button>
          )}
        </Field>
        {nuevoMun !== null && (
          <div className="md:col-span-2 flex items-end gap-2 rounded-[10px] bg-gray-50 p-3">
            <div className="flex-1">
              <Field label={`Nuevo municipio de ${estado?.nombre}`}>
                <input className={inputCls()} value={nuevoMun} onChange={(e) => setNuevoMun(e.target.value)} aria-label="Nuevo municipio" />
              </Field>
            </div>
            <button type="button" className={btnPrimary} onClick={agregarMunicipio}>Agregar</button>
            <button type="button" className={btnSecondary} onClick={() => setNuevoMun(null)}>Cancelar</button>
          </div>
        )}

        <Field label="Trámite solicitado" required error={errores.tipo_tramite}>
          <select className={inputCls(errores.tipo_tramite)} value={f.tipo_tramite} onChange={set("tipo_tramite")} aria-label="Trámite solicitado">
            <option value="">Seleccionar…</option>
            {tipos.map((t) => <option key={t.id} value={t.id}>{t.nombre}</option>)}
          </select>
        </Field>
        <Field label="Tiempo de entrega" required error={errores.tiempo_entrega}>
          <select className={inputCls(errores.tiempo_entrega)} value={f.tiempo_entrega} onChange={set("tiempo_entrega")} disabled={!tipo} aria-label="Tiempo de entrega">
            <option value="">{tipo ? "Seleccionar…" : "Elige primero el trámite"}</option>
            {tiempos.map((t) => (
              <option key={t.id} value={t.id}>
                {t.nombre} · {t.dias} {t.dias === 1 ? "día" : "días"}{Number(t.recargo) ? ` (+${money(t.recargo)})` : ""}
              </option>
            ))}
          </select>
        </Field>

        <div className="md:col-span-2">
          <ArchivoInput label="Documento" file={documento} onChange={setDocumento} accept=".pdf,.jpg,.jpeg,.png"
            hint="Documento del inmueble (opcional)." />
        </div>
      </div>

      <div className="mt-5 rounded-xl border border-[#003f4f]/20 bg-[#e6f0f2] p-4" aria-live="polite">
        <p className="text-sm font-semibold text-[#003f4f]">Costo del trámite</p>
        {!cotizacion && !cotizando && <p className="mt-1 text-sm text-gray-600">Elige trámite y tiempo de entrega para calcular el costo.</p>}
        {cotizando && <p className="mt-1 flex items-center gap-2 text-sm text-gray-600"><Loader2 size={14} className="animate-spin" /> Calculando…</p>}
        {cotizacion && !cotizando && (
          <dl className="mt-2 space-y-1 text-sm text-gray-800">
            <div className="flex justify-between">
              <dt>Trámite{cotizacion.costo_por_municipio ? " (costo del municipio)" : " (costo base)"}</dt>
              <dd>{money(cotizacion.costo_tramite)}</dd>
            </div>
            <div className="flex justify-between"><dt>Recargo por tiempo de entrega</dt><dd>{money(cotizacion.recargo_entrega)}</dd></div>
            {!cotizacion.costo_por_municipio && hayCostos && f.municipio && (
              <p className="text-xs text-amber-800">Este municipio no tiene costo propio para el trámite; se aplica el costo base.</p>
            )}
            <div className="flex justify-between border-t border-[#003f4f]/20 pt-1 text-base font-bold text-[#003f4f]">
              <dt>Total (bruto)</dt><dd>{money(cotizacion.total)}</dd>
            </div>
            <div className="flex justify-between text-xs text-gray-600"><dt>IVA {money(cotizacion.iva)} · Retenciones {money(Number(cotizacion.retencion_isr) + Number(cotizacion.retencion_iva))}</dt><dd /></div>
            <div className="flex justify-between text-base font-bold text-[#003f4f]">
              <dt>Neto a depositar</dt><dd>{money(cotizacion.neto)}</dd>
            </div>
          </dl>
        )}
      </div>
    </ModalShell>
  );
}
