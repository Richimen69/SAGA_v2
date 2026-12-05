import { AlertCircle, FileSpreadsheet, Info, Loader2, Play } from "lucide-react";
import useReporteCompromisos from "../hooks/useReporteCompromisos";
import {
  ESTADOS_COMPROMISO, OPCIONES_ACEPTACION, OPCIONES_CATEGORIA, OPCIONES_ESTADO, OPCIONES_TIPO,
} from "../utils/compromisosEstados";
import { fechaDMA, numero } from "../utils/formatoReportes";
import TablaCompromisos from "./TablaCompromisos";

const campo =
  "mt-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100";

const TONOS = {
  red: { caja: "border-red-200 bg-red-50", numero: "text-red-700" },
  amber: { caja: "border-amber-200 bg-amber-50", numero: "text-amber-800" },
  blue: { caja: "border-blue-200 bg-blue-50", numero: "text-blue-700" },
  green: { caja: "border-emerald-200 bg-emerald-50", numero: "text-emerald-700" },
  slate: { caja: "border-slate-200 bg-slate-50", numero: "text-slate-700" },
};

// Indicador clicable: filtra el reporte por ese estado
function Indicador({ etiqueta, valor, tono, activo, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={activo}
      className={`rounded-lg border p-3 text-left transition-shadow hover:shadow-sm ${TONOS[tono].caja} ${
        activo ? "ring-2 ring-blue-500" : ""
      }`}
    >
      <span className={`block text-2xl font-bold ${TONOS[tono].numero}`}>{numero(valor)}</span>
      <span className="text-xs text-slate-600">{etiqueta}</span>
    </button>
  );
}

function Selector({ id, etiqueta, valor, onCambio, opciones, ancho = "" }) {
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium text-slate-700">
        {etiqueta}
      </label>
      <select id={id} value={valor} onChange={(e) => onCambio(e.target.value)} className={`${campo} ${ancho}`}>
        {opciones.map((o) => (
          <option key={o.id} value={o.id}>
            {o.etiqueta}
          </option>
        ))}
      </select>
    </div>
  );
}

const Chip = ({ children }) => (
  <li className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-600">{children}</li>
);

export default function ReporteCompromisos() {
  const {
    afianzadoras, afianzadoraId, setAfianzadoraId, estado, setEstado, tipo, setTipo, categoria, setCategoria,
    aceptacion, setAceptacion, desde, setDesde, hasta, setHasta,
    reporte, loading, error, aviso, generar, filtrarPorEstado, exportar,
  } = useReporteCompromisos();

  const pendientes = reporte ? reporte.por_estado.vencido + reporte.por_estado.por_vencer + reporte.por_estado.vigente : 0;
  const etiquetaPorVencer = reporte ? `Por vencer (${reporte.dias_por_vencer} días)` : "Por vencer";
  const opcionesEstado = OPCIONES_ESTADO.map((o) => (o.id === "por_vencer" ? { ...o, etiqueta: etiquetaPorVencer } : o));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="min-w-[14rem] flex-1">
          <label htmlFor="comp-afianzadora" className="text-sm font-medium text-slate-700">
            Afianzadora
          </label>
          <select
            id="comp-afianzadora"
            value={afianzadoraId ?? ""}
            onChange={(e) => setAfianzadoraId(e.target.value ? Number(e.target.value) : null)}
            className={`${campo} w-full`}
          >
            <option value="">Todas las afianzadoras</option>
            {afianzadoras.map((a) => (
              <option key={a.id} value={a.id}>
                {a.nombre}
              </option>
            ))}
          </select>
        </div>
        <Selector id="comp-estado" etiqueta="Estado" valor={estado} onCambio={setEstado} opciones={opcionesEstado} />
        <Selector id="comp-tipo" etiqueta="Tipo" valor={tipo} onCambio={setTipo} opciones={OPCIONES_TIPO} />
        <Selector id="comp-categoria" etiqueta="Categoría" valor={categoria} onCambio={setCategoria} opciones={OPCIONES_CATEGORIA} />
        <Selector id="comp-aceptacion" etiqueta="Aceptación" valor={aceptacion} onCambio={setAceptacion} opciones={OPCIONES_ACEPTACION} />
        {/* Las dos fechas van juntas: si no caben en el renglón, pasan al siguiente las dos */}
        <div className="flex gap-3">
          <div>
            <label htmlFor="comp-desde" className="block text-sm font-medium text-slate-700">
              Vencen desde
            </label>
            <input id="comp-desde" type="date" value={desde} onChange={(e) => setDesde(e.target.value)} className={campo} />
          </div>
          <div>
            <label htmlFor="comp-hasta" className="block text-sm font-medium text-slate-700">
              Hasta
            </label>
            <input id="comp-hasta" type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} className={campo} />
          </div>
        </div>
        <button
          type="button"
          onClick={generar}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
          Generar reporte
        </button>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-md bg-red-50 p-3 text-sm text-red-700">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {aviso && (
        <div
          role="status"
          className={`flex items-start gap-2 rounded-md p-3 text-sm ${aviso.tipo === "error" ? "bg-red-50 text-red-700" : "bg-blue-50 text-blue-700"}`}
        >
          {aviso.tipo === "error" ? <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /> : <Info className="mt-0.5 h-4 w-4 shrink-0" />}
          <span>{aviso.texto}</span>
        </div>
      )}

      {!reporte ? (
        !error && (
          <div className="flex items-center justify-center gap-2 rounded-lg border border-dashed border-slate-300 p-10 text-sm text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin" /> Cargando compromisos...
          </div>
        )
      ) : (
        <div className={`space-y-4 transition-opacity ${loading ? "opacity-60" : ""}`}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Compromisos · {reporte.nombreAfianzadora || "Todas las afianzadoras"}
              </h2>
              <p className="text-xs text-slate-500">
                Corte: {fechaDMA(reporte.corte)} · {numero(reporte.totales.compromisos)} compromisos en {numero(reporte.totales.tramites)} trámites
              </p>
            </div>
            <button
              type="button"
              onClick={exportar}
              disabled={reporte.filas.length === 0}
              title="Descarga el detalle compromiso por compromiso y el resumen"
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <FileSpreadsheet className="h-4 w-4" /> Excel
            </button>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            <Indicador etiqueta="Pendientes" valor={pendientes} tono="slate" activo={estado === "pendiente"} onClick={() => filtrarPorEstado("pendiente")} />
            {ESTADOS_COMPROMISO.map((e) => (
              <Indicador
                key={e.id}
                etiqueta={e.id === "por_vencer" ? etiquetaPorVencer : e.etiqueta}
                valor={reporte.por_estado[e.id] ?? 0}
                tono={e.tono}
                activo={estado === e.id}
                onClick={() => filtrarPorEstado(e.id)}
              />
            ))}
          </div>

          {reporte.truncado && (
            <div className="flex items-start gap-2 rounded-md bg-amber-50 p-3 text-xs text-amber-800">
              <Info className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                Hay {numero(reporte.totales.compromisos)} compromisos; aquí se muestran los {numero(reporte.limite)} primeros. Acota con los
                filtros para ver el resto.
              </span>
            </div>
          )}

          {reporte.totales.compromisos > 0 && (
            <ul className="flex flex-wrap gap-2" aria-label="Resumen del listado">
              {reporte.por_tipo.DOCUMENTOS > 0 && <Chip>Por documentos · {numero(reporte.por_tipo.DOCUMENTOS)}</Chip>}
              {reporte.por_tipo.PAGO > 0 && <Chip>Compromiso de pago · {numero(reporte.por_tipo.PAGO)}</Chip>}
              {reporte.por_tipo.SIN_TIPO > 0 && <Chip>Sin tipo · {numero(reporte.por_tipo.SIN_TIPO)}</Chip>}
              {reporte.por_aceptacion.pendiente > 0 && (
                <Chip>
                  <span className="font-medium text-amber-700">Esperando aceptación · {numero(reporte.por_aceptacion.pendiente)}</span>
                </Chip>
              )}
              {reporte.por_aceptacion.aceptado > 0 && <Chip>Aceptados · {numero(reporte.por_aceptacion.aceptado)}</Chip>}
              {reporte.filtros.afianzadora_id == null &&
                reporte.por_afianzadora.length > 1 &&
                reporte.por_afianzadora.map((a) => (
                  <Chip key={a.afianzadora_id}>
                    <span className="font-medium text-slate-800">{a.afianzadora_nombre}</span> · {numero(a.compromisos)}
                    {a.vencidos > 0 && <span className="text-red-600"> · {numero(a.vencidos)} vencidos</span>}
                  </Chip>
                ))}
            </ul>
          )}

          <TablaCompromisos filas={reporte.filas} conAfianzadora={reporte.filtros.afianzadora_id == null} />
        </div>
      )}
    </div>
  );
}