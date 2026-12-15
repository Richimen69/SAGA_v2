import { useRef, useState } from "react";
import { AlertCircle, FileSpreadsheet, GitCompare, Loader2, Upload, X } from "lucide-react";
import { dinero, fechaDMA, numero } from "../utils/formatoReportes";

const TONOS = {
  red: { caja: "border-red-200 bg-red-50", numero: "text-red-700" },
  amber: { caja: "border-amber-200 bg-amber-50", numero: "text-amber-800" },
  green: { caja: "border-emerald-200 bg-emerald-50", numero: "text-emerald-700" },
  slate: { caja: "border-slate-200 bg-slate-50", numero: "text-slate-700" },
};

function Indicador({ etiqueta, valor, tono, activo, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={activo}
      className={`rounded-lg border p-3 text-left transition-shadow hover:shadow-sm ${TONOS[tono].caja} ${activo ? "ring-2 ring-blue-500" : ""}`}
    >
      <span className={`block text-2xl font-bold ${TONOS[tono].numero}`}>{numero(valor)}</span>
      <span className="text-xs text-slate-600">{etiqueta}</span>
    </button>
  );
}

const th = "px-3 py-2 font-medium";
const td = "px-3 py-2.5";
const celdaNumero = `${td} text-right tabular-nums`;

function Tabla({ columnas, filas, vacio }) {
  if (filas.length === 0) {
    return <p className="p-8 text-center text-sm text-slate-500">{vacio}</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[820px] text-left text-sm">
        <thead className="bg-slate-50 text-xs text-slate-500">
          <tr>
            {columnas.map((c) => (
              <th key={c.titulo} className={`${th} ${c.numero ? "text-right" : ""}`}>
                {c.titulo}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {filas.map((f, i) => (
            <tr key={`${f.numero_fianza}-${i}`} className="align-top">
              {columnas.map((c) => (
                <td key={c.titulo} className={c.numero ? celdaNumero : td}>
                  {c.valor(f)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const fianza = { titulo: "No. de fianza", valor: (f) => <span className="whitespace-nowrap font-medium text-slate-900">{f.numero_fianza}</span> };

const COLUMNAS = {
  faltan: [
    fianza,
    { titulo: "Fiado", valor: (f) => f.fiado },
    { titulo: "Movimiento (archivo)", valor: (f) => f.movimientos },
    { titulo: "Prima total", numero: true, valor: (f) => dinero(f.prima_total) },
    { titulo: "Comisión total (archivo)", numero: true, valor: (f) => dinero(f.comision_total_archivo) },
    { titulo: "Por qué no está en el reporte", valor: (f) => <span className="text-xs text-slate-600">{f.motivo}</span> },
  ],
  sobran: [
    fianza,
    { titulo: "Folio", valor: (f) => f.folio },
    { titulo: "Cliente", valor: (f) => f.cliente_nombre },
    { titulo: "Movimiento", valor: (f) => f.movimientos },
    { titulo: "Fecha de pago", valor: (f) => fechaDMA(f.fecha_pago) },
    { titulo: "Prima total", numero: true, valor: (f) => dinero(f.prima_total) },
    { titulo: "Comisión total (sistema)", numero: true, valor: (f) => dinero(f.comision_total_sistema) },
  ],
  coinciden: [
    fianza,
    { titulo: "Folio", valor: (f) => f.folio },
    { titulo: "Cliente", valor: (f) => f.cliente_nombre },
    { titulo: "Mov. sistema / archivo", valor: (f) => (
      <span className="text-xs text-slate-600">
        {f.movimientos_sistema}
        <span className="block text-slate-400">{f.movimientos_archivo}</span>
      </span>
    ) },
    { titulo: "Comisión sistema", numero: true, valor: (f) => dinero(f.comision_total_sistema) },
    { titulo: "Comisión archivo", numero: true, valor: (f) => dinero(f.comision_total_archivo) },
    { titulo: "Diferencia", numero: true, valor: (f) => (
      f.difiere ? (
        <span className="font-semibold text-red-700">
          {dinero(f.diferencia)}
          {f.motivo_diferencia && <span className="block text-[11px] font-normal text-red-600">{f.motivo_diferencia}</span>}
        </span>
      ) : (
        <span className="text-slate-400">—</span>
      )
    ) },
  ],
};

export default function ComparativaComisiones({ reporte, comparativa, comparando, error, onComparar, onExportar }) {
  const [archivos, setArchivos] = useState([]);
  const [vista, setVista] = useState("faltan");
  const entrada = useRef(null);

  const agregar = (lista) => {
    const nuevos = Array.from(lista || []);
    if (nuevos.length === 0) return;
    setArchivos((actuales) => {
      const conocidos = new Set(actuales.map((a) => `${a.name}-${a.size}`));
      return [...actuales, ...nuevos.filter((a) => !conocidos.has(`${a.name}-${a.size}`))];
    });
    if (entrada.current) entrada.current.value = ""; // permite volver a elegir el mismo archivo
  };
  const quitar = (indice) => setArchivos((actuales) => actuales.filter((_, i) => i !== indice));

  const res = comparativa?.resumen;
  const diferencias = comparativa ? comparativa.coinciden.filter((c) => c.difiere) : [];
  const filas = {
    faltan: comparativa?.faltan_en_sistema ?? [],
    sobran: comparativa?.sobran_en_sistema ?? [],
    diferencias,
    coinciden: comparativa?.coinciden ?? [],
  }[vista];

  return (
    <section className="rounded-lg border border-slate-200 bg-white shadow-sm" aria-label="Comparativa con la afianzadora">
      <div className="border-b border-slate-200 p-4">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <GitCompare className="h-4 w-4 text-slate-500" /> Comparar con el estado de cuenta de la afianzadora
        </h3>
        <p className="mt-1 text-xs text-slate-500">
          Sube los Excel que manda la afianzadora (puedes elegir varios). Se comparan contra este reporte, del{" "}
          {fechaDMA(reporte.desde)} al {fechaDMA(reporte.hasta)}, por <strong>número de fianza</strong>: en el archivo es
          «No. Fianza» + «No. Inclusion» (por ejemplo 2566030-9008) y en el sistema se guarda igual.
        </p>

        <div className="mt-3 flex flex-wrap items-center gap-3">
          <input
            ref={entrada}
            type="file"
            accept=".xlsx"
            multiple
            className="hidden"
            id="archivos-comparativa"
            onChange={(e) => agregar(e.target.files)}
          />
          <label
            htmlFor="archivos-comparativa"
            className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 transition-colors hover:bg-slate-50"
          >
            <Upload className="h-4 w-4" /> Elegir archivos .xlsx
          </label>
          <button
            type="button"
            onClick={() => onComparar(archivos)}
            disabled={archivos.length === 0 || comparando}
            className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-1.5 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {comparando ? <Loader2 className="h-4 w-4 animate-spin" /> : <GitCompare className="h-4 w-4" />}
            {comparando ? "Comparando..." : "Comparar"}
          </button>
          {comparativa && (
            <button
              type="button"
              onClick={onExportar}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 transition-colors hover:bg-slate-50"
            >
              <FileSpreadsheet className="h-4 w-4" /> Excel de la comparativa
            </button>
          )}
        </div>

        {archivos.length > 0 && (
          <ul className="mt-3 flex flex-wrap gap-2" aria-label="Archivos elegidos">
            {archivos.map((a, i) => (
              <li key={`${a.name}-${a.size}`} className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 py-1 pl-3 pr-1.5 text-xs text-slate-700">
                {a.name}
                <button type="button" onClick={() => quitar(i)} aria-label={`Quitar ${a.name}`} className="rounded-full p-0.5 text-slate-400 hover:bg-slate-200 hover:text-slate-700">
                  <X className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        )}

        {error && (
          <div role="alert" className="mt-3 flex items-start gap-2 rounded-md bg-red-50 p-3 text-sm text-red-700">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
      </div>

      {comparativa && (
        <div className={`space-y-4 p-4 transition-opacity ${comparando ? "opacity-60" : ""}`}>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Indicador etiqueta="Faltan en el sistema" valor={res.faltan_en_sistema} tono="red" activo={vista === "faltan"} onClick={() => setVista("faltan")} />
            <Indicador etiqueta="Sobran en el sistema" valor={res.sobran_en_sistema} tono="amber" activo={vista === "sobran"} onClick={() => setVista("sobran")} />
            <Indicador etiqueta="Coinciden con diferencia de importe" valor={res.con_diferencia} tono="amber" activo={vista === "diferencias"} onClick={() => setVista("diferencias")} />
            <Indicador etiqueta="Coinciden" valor={res.coinciden} tono="green" activo={vista === "coinciden"} onClick={() => setVista("coinciden")} />
          </div>

          <p className="text-xs text-slate-500">
            Archivo: {numero(res.fianzas_archivo)} fianzas · {dinero(res.comision_total_archivo)} de comisión total. Sistema:{" "}
            {numero(res.fianzas_sistema)} fianzas · {dinero(res.comision_total_sistema)}. Archivos leídos:{" "}
            {comparativa.archivos.map((a) => `${a.nombre} (${numero(a.renglones)} renglones)`).join(", ")}.
          </p>

          {res.sistema_sin_numero > 0 && (
            <div className="flex items-start gap-2 rounded-md bg-amber-50 p-3 text-xs text-amber-800">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                {numero(res.sistema_sin_numero)} trámites del reporte no tienen número de fianza en el sistema y no se pudieron
                comparar: {comparativa.sistema_sin_numero.map((t) => t.folio).join(", ")}.
              </span>
            </div>
          )}

          <div className="rounded-lg border border-slate-200">
            <Tabla
              columnas={COLUMNAS[vista === "diferencias" ? "coinciden" : vista]}
              filas={filas}
              vacio={
                {
                  faltan: "Todo lo que viene en el archivo está en el reporte.",
                  sobran: "Todo lo que hay en el reporte viene en el archivo.",
                  diferencias: "Ninguna fianza coincidente tiene diferencias.",
                  coinciden: "Ninguna fianza coincide.",
                }[vista]
              }
            />
          </div>
        </div>
      )}
    </section>
  );
}
