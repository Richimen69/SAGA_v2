// features/rppTramites/pages/RppTramites.jsx
// Lista de trámites RPP: tiles de estatus (filtro), chips de filtros, tabla con iconos de documentos
// y barra de acciones para enviar varios trámites de una afianzadora en un solo correo (lote).
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Mail, Plus, Search, Settings2, X } from "lucide-react";
import EnviarLoteModal from "../components/EnviarLoteModal";
import NuevoTramiteModal from "../components/NuevoTramiteModal";
import TramiteDetalleModal from "../components/TramiteDetalleModal";
import {
  ESTATUS_OPCIONES, ESTATUS_TILE, EstatusBadge, IconosDocumentos, btnPrimary, inputCls, money,
} from "../components/ui";
import {
  getAfianzadorasRpp, getResumenRpp, getTramitesRpp, lista, mensajeError,
} from "../services/rppTramites.service";

const POR_PAGINA = 25; // igual que PaginacionTramites.page_size en el backend
const TILES = [{ value: "", label: "Todos" }, ...ESTATUS_OPCIONES];

// Un trámite se puede elegir para enviar si está En proceso y aún no pertenece a un lote.
const seleccionable = (t) => t.estatus === "EN_PROCESO" && !t.lote;

export default function RppTramites() {
  const [tramites, setTramites] = useState([]);
  const [resumen, setResumen] = useState(null);
  const [afianzadoras, setAfianzadoras] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [search, setSearch] = useState("");
  const [estatus, setEstatus] = useState("");
  const [afianzadora, setAfianzadora] = useState("");
  const [pagina, setPagina] = useState(1);
  const [total, setTotal] = useState(0);
  const [nuevo, setNuevo] = useState(false);
  const [detalle, setDetalle] = useState(null);
  const [enviando, setEnviando] = useState(false);
  // Selección que sobrevive al cambio de página o de filtros: id → trámite
  const [seleccion, setSeleccion] = useState(() => new Map());

  useEffect(() => {
    getAfianzadorasRpp().then((d) => setAfianzadoras(lista(d))).catch(() => {});
  }, []);

  const cargar = useCallback(async () => {
    try {
      const base = { search, afianzadora };
      const [d, r] = await Promise.all([
        getTramitesRpp({ ...base, estatus, page: pagina }),
        getResumenRpp(base),
      ]);
      const filas = lista(d);
      setTramites(filas);
      setTotal(Array.isArray(d) ? filas.length : d.count ?? filas.length);
      setResumen(r);
    } catch (e) {
      toast.error(mensajeError(e, "No se pudieron cargar los trámites"));
    } finally {
      setCargando(false);
    }
  }, [search, estatus, afianzadora, pagina]);

  useEffect(() => {
    const t = setTimeout(cargar, 250);
    return () => clearTimeout(t);
  }, [cargar]);

  // ---------- selección ----------
  const elegidos = useMemo(() => [...seleccion.values()], [seleccion]);
  const afianzadoraElegida = elegidos[0]?.afianzadora ?? null;
  const totalElegido = elegidos.reduce((s, t) => s + Number(t.total ?? 0), 0);
  const nombreAfianzadoraElegida = elegidos[0]?.afianzadora_nombre;

  const puedeElegir = (t) => seleccionable(t) && (afianzadoraElegida == null || t.afianzadora === afianzadoraElegida);
  const filasElegibles = tramites.filter(puedeElegir);
  // Sin selección previa, "seleccionar todo" toma la afianzadora del primer trámite elegible.
  const candidatas = afianzadoraElegida == null
    ? filasElegibles.filter((t) => t.afianzadora === filasElegibles[0]?.afianzadora)
    : filasElegibles;
  const todasMarcadas = candidatas.length > 0 && candidatas.every((t) => seleccion.has(t.id));

  const alternar = (t) =>
    setSeleccion((prev) => {
      const n = new Map(prev);
      n.has(t.id) ? n.delete(t.id) : n.set(t.id, t);
      return n;
    });
  const alternarTodas = () =>
    setSeleccion((prev) => {
      const n = new Map(prev);
      candidatas.forEach((t) => (todasMarcadas ? n.delete(t.id) : n.set(t.id, t)));
      return n;
    });
  const limpiarSeleccion = () => setSeleccion(new Map());

  // ---------- filtros ----------
  const nombreAfianzadoraFiltro = afianzadoras.find((a) => String(a.id) === String(afianzadora))?.nombre;
  const chips = [
    estatus && { k: "estatus", texto: `Estatus: ${ESTATUS_OPCIONES.find((o) => o.value === estatus)?.label}`, quitar: () => setEstatus("") },
    afianzadora && { k: "afianzadora", texto: `Afianzadora: ${nombreAfianzadoraFiltro ?? afianzadora}`, quitar: () => setAfianzadora("") },
    search && { k: "search", texto: `Búsqueda: “${search}”`, quitar: () => setSearch("") },
  ].filter(Boolean);
  const limpiarFiltros = () => { setEstatus(""); setAfianzadora(""); setSearch(""); setPagina(1); };
  const cambiar = (fn) => (v) => { fn(v); setPagina(1); };

  // El detalle abierto se mantiene al día con la lista recargada
  const detalleActual = detalle ? tramites.find((x) => x.id === detalle.id) ?? detalle : null;
  const afianzadoraDelLote = afianzadoras.find((a) => a.id === afianzadoraElegida);

  return (
    <main className={`mx-auto max-w-7xl px-4 py-6 ${elegidos.length ? "pb-28" : ""}`}>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Trámites RPP</h1>
          <p className="text-sm text-gray-500">Certificados solicitados para afianzadoras</p>
        </div>
        <div className="flex gap-3">
          <Link to="/rpp-catalogos" className="inline-flex h-11 items-center gap-2 rounded-[10px] border border-gray-300 bg-white px-4 text-sm font-semibold text-gray-700 hover:bg-gray-50">
            <Settings2 size={16} /> Catálogos
          </Link>
          <button type="button" className={btnPrimary} onClick={() => setNuevo(true)}>
            <Plus size={16} className="mr-1 inline" /> Nuevo trámite
          </button>
        </div>
      </div>

      {/* Tiles de estatus: también son el filtro */}
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4" role="group" aria-label="Filtrar por estatus">
        {TILES.map(({ value, label }) => {
          const activo = estatus === value;
          const clave = value || "TODOS";
          const estilo = ESTATUS_TILE[value];
          return (
            <button
              key={clave} type="button" aria-pressed={activo}
              onClick={() => cambiar(setEstatus)(activo ? "" : value)}
              data-testid={`tile-${clave}`}
              className={`rounded-2xl border p-4 text-left transition hover:shadow-sm ${
                activo ? (estilo?.activo ?? "border-[#003f4f] bg-[#e6f0f2] ring-2 ring-[#003f4f]/30") : "border-gray-200 bg-white"
              }`}
            >
              <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-gray-500">
                {estilo && <span className={`h-2 w-2 rounded-full ${estilo.punto}`} />}
                {label}
              </span>
              <span className="mt-1 block text-2xl font-bold text-gray-900">{resumen?.[clave]?.count ?? "–"}</span>
              <span className="text-xs text-gray-500">{money(resumen?.[clave]?.total)} bruto</span>
            </button>
          );
        })}
      </div>

      <div className="mb-3 grid grid-cols-1 gap-3 md:grid-cols-[1fr_260px]">
        <div className="relative">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-500" />
          <input className={`${inputCls()} pl-9`} placeholder="Buscar por folio registral o cliente" value={search}
            onChange={(e) => cambiar(setSearch)(e.target.value)} aria-label="Buscar" />
        </div>
        <select className={inputCls()} value={afianzadora} onChange={(e) => cambiar(setAfianzadora)(e.target.value)} aria-label="Filtrar por afianzadora">
          <option value="">Todas las afianzadoras</option>
          {afianzadoras.map((a) => <option key={a.id} value={a.id}>{a.nombre}</option>)}
        </select>
      </div>

      {chips.length > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-2" aria-label="Filtros activos">
          {chips.map((c) => (
            <span key={c.k} className="inline-flex items-center gap-1 rounded-full bg-[#e6f0f2] py-1 pl-3 pr-1.5 text-xs font-semibold text-[#003f4f]">
              {c.texto}
              <button type="button" aria-label={`Quitar ${c.texto}`} onClick={() => { c.quitar(); setPagina(1); }} className="rounded-full p-0.5 hover:bg-[#003f4f]/10">
                <X size={13} />
              </button>
            </span>
          ))}
          <button type="button" onClick={limpiarFiltros} className="text-xs font-semibold text-gray-500 underline hover:text-gray-800">Limpiar filtros</button>
        </div>
      )}

      <div className="overflow-x-auto rounded-2xl border border-gray-200 bg-white">
        <table className="min-w-full divide-y divide-gray-200 text-sm">
          <thead className="bg-gray-50 text-left text-xs font-semibold uppercase tracking-wide text-gray-500">
            <tr>
              <th className="w-10 px-4 py-3">
                <input type="checkbox" aria-label="Seleccionar los trámites de la página" className="h-4 w-4 accent-[#003f4f]"
                  checked={todasMarcadas} disabled={candidatas.length === 0} onChange={alternarTodas} />
              </th>
              <th className="px-4 py-3">Folio registral</th>
              <th className="px-4 py-3">Cliente</th>
              <th className="px-4 py-3">Afianzadora</th>
              <th className="px-4 py-3">Trámite</th>
              <th className="px-4 py-3">Entrega</th>
              <th className="px-4 py-3 text-right" title="Precio sin IVA">Bruto</th>
              <th className="px-4 py-3 text-right" title="Total de la factura menos retenciones de ISR e IVA">Neto</th>
              <th className="px-4 py-3">Estatus</th>
              <th className="px-4 py-3">Documentos</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {cargando && <tr><td colSpan={10} className="px-4 py-8 text-center text-gray-500">Cargando…</td></tr>}
            {!cargando && tramites.length === 0 && (
              <tr><td colSpan={10} className="px-4 py-8 text-center text-gray-500">No hay trámites que mostrar.</td></tr>
            )}
            {tramites.map((t) => {
              const marcado = seleccion.has(t.id);
              const habilitado = seleccionable(t) && (marcado || puedeElegir(t));
              return (
                <tr key={t.id} onClick={() => setDetalle(t)}
                  className={`cursor-pointer hover:bg-[#e6f0f2] ${marcado ? "bg-[#e6f0f2]/70" : ""}`}>
                  <td className="px-4 py-3" onClick={(e) => e.stopPropagation()}>
                    <input type="checkbox" className="h-4 w-4 accent-[#003f4f] disabled:opacity-30"
                      aria-label={`Seleccionar folio ${t.folio_registral}`}
                      checked={marcado} disabled={!habilitado} onChange={() => alternar(t)}
                      title={!seleccionable(t) ? "Solo los trámites En proceso sin enviar" : !habilitado ? "Un lote es de una sola afianzadora" : undefined} />
                  </td>
                  <td className="px-4 py-3 font-medium text-gray-900">{t.folio_registral}</td>
                  <td className="px-4 py-3">{t.nombre_cliente}</td>
                  <td className="px-4 py-3">{t.afianzadora_nombre}{t.oficina_nombre ? <span className="text-gray-500"> · {t.oficina_nombre}</span> : null}</td>
                  <td className="px-4 py-3">{t.tipo_tramite_nombre}</td>
                  <td className="px-4 py-3">{t.tiempo_entrega_nombre}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{money(t.total)}</td>
                  <td className="px-4 py-3 text-right tabular-nums text-[#003f4f]">{money(t.neto)}</td>
                  <td className="px-4 py-3">
                    <EstatusBadge estatus={t.estatus} />
                    {t.lote && <span className="ml-2 rounded bg-gray-100 px-1.5 py-0.5 text-xs font-medium text-gray-600" title="Factura y comprobante son del lote completo">Lote #{t.lote}</span>}
                    {t.lote_estatus === "ENVIO_PENDIENTE" && <span className="ml-2 text-xs font-semibold text-red-600">correo pendiente</span>}
                  </td>
                  <td className="px-4 py-3"><IconosDocumentos tramite={t} /></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {total > POR_PAGINA && (
        <nav className="mt-3 flex items-center justify-between text-sm text-gray-600" aria-label="Paginación">
          <span>
            Mostrando {(pagina - 1) * POR_PAGINA + 1}–{Math.min(pagina * POR_PAGINA, total)} de {total}
          </span>
          <div className="flex gap-2">
            <button type="button" className="h-9 rounded-[10px] border border-gray-300 bg-white px-4 font-semibold hover:bg-gray-50 disabled:opacity-50"
              disabled={pagina <= 1} onClick={() => setPagina((p) => p - 1)}>Anterior</button>
            <button type="button" className="h-9 rounded-[10px] border border-gray-300 bg-white px-4 font-semibold hover:bg-gray-50 disabled:opacity-50"
              disabled={pagina * POR_PAGINA >= total} onClick={() => setPagina((p) => p + 1)}>Siguiente</button>
          </div>
        </nav>
      )}

      {/* Barra de acciones: aparece al seleccionar */}
      {elegidos.length > 0 && (
        <div className="fixed inset-x-0 bottom-0 z-40 border-t border-gray-200 bg-white/95 px-4 py-3 shadow-[0_-4px_12px_rgba(0,0,0,0.06)] backdrop-blur" role="region" aria-label="Acciones sobre la selección">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-gray-700">
              <strong>{elegidos.length}</strong> {elegidos.length === 1 ? "trámite seleccionado" : "trámites seleccionados"}
              {" · "}{nombreAfianzadoraElegida}{" · "}<strong>{money(totalElegido)}</strong> bruto
            </p>
            <div className="flex gap-3">
              <button type="button" className="h-11 rounded-[10px] border border-gray-300 bg-white px-4 text-sm font-semibold text-gray-700 hover:bg-gray-50" onClick={limpiarSeleccion}>
                Limpiar selección
              </button>
              <button type="button" className={btnPrimary} onClick={() => setEnviando(true)}>
                <Mail size={16} className="mr-2 inline" />Enviar por correo
              </button>
            </div>
          </div>
        </div>
      )}

      {nuevo && <NuevoTramiteModal onClose={() => setNuevo(false)} onCreado={cargar} />}
      {detalleActual && <TramiteDetalleModal tramite={detalleActual} onClose={() => setDetalle(null)} onCambio={cargar} />}
      {enviando && (
        <EnviarLoteModal
          tramites={elegidos}
          afianzadora={afianzadoraDelLote}
          onClose={() => setEnviando(false)}
          onTerminado={() => { setEnviando(false); limpiarSeleccion(); cargar(); }}
        />
      )}
    </main>
  );
}
