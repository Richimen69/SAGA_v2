import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { dinero, fechaDMA, numero } from "../utils/formatoReportes";

const TONOS = {
  red: "bg-red-100 text-red-700",
  amber: "bg-amber-100 text-amber-800",
  blue: "bg-blue-100 text-blue-700",
  green: "bg-emerald-100 text-emerald-700",
  slate: "bg-slate-100 text-slate-600",
  sky: "bg-sky-100 text-sky-700",
};

// Minúsculas y sin acentos, para que "perez" encuentre "PÉREZ"
const normalizar = (t) =>
  String(t ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();

const Pildora = ({ tono, children }) => (
  <span className={`whitespace-nowrap rounded-full px-2.5 py-0.5 text-[11px] font-medium ${TONOS[tono]}`}>{children}</span>
);

function Tipo({ fila }) {
  const tono = fila.tipo === "PAGO" ? "green" : fila.tipo === "DOCUMENTOS" ? "sky" : "slate";
  return <Pildora tono={tono}>{fila.tipo_etiqueta}</Pildora>;
}

function Vencimiento({ fila }) {
  const { estado, dias_para_vencer: dias } = fila;

  if (estado === "cumplido") {
    return (
      <div className="flex flex-col items-start gap-1">
        <Pildora tono="green">Cumplido</Pildora>
        {fila.fecha_completado && <span className="text-[11px] text-slate-500">{fechaDMA(fila.fecha_completado)}</span>}
        {fila.completado_por && <span className="text-[11px] text-slate-400">por {fila.completado_por}</span>}
      </div>
    );
  }

  let tono = "blue";
  let texto = `Vence en ${dias} días`;
  if (estado === "vencido") {
    const atraso = Math.abs(dias);
    tono = "red";
    texto = `Vencido hace ${atraso} ${atraso === 1 ? "día" : "días"}`;
  } else if (estado === "por_vencer") {
    tono = "amber";
    texto = dias === 0 ? "Vence hoy" : `Vence en ${dias} ${dias === 1 ? "día" : "días"}`;
  }
  return (
    <div className="flex flex-col items-start gap-1">
      <Pildora tono={tono}>{texto}</Pildora>
      <span className="text-[11px] text-slate-500">{fechaDMA(fila.fecha_vencimiento)}</span>
    </div>
  );
}

function Aceptacion({ fila }) {
  if (fila.aceptacion === "ACEPTADO") {
    return (
      <div className="flex flex-col items-start gap-1">
        <Pildora tono="green">Aceptado</Pildora>
        {fila.fecha_aceptacion && <span className="text-[11px] text-slate-500">{fechaDMA(fila.fecha_aceptacion)}</span>}
        {fila.email_cliente && <span className="break-all text-[11px] text-slate-400">{fila.email_cliente}</span>}
      </div>
    );
  }
  if (fila.aceptacion === "PENDIENTE") {
    return (
      <div className="flex flex-col items-start gap-1">
        <Pildora tono="amber">Esperando aceptación</Pildora>
        {fila.fecha_envio_aceptacion && <span className="text-[11px] text-slate-500">Enviado {fechaDMA(fila.fecha_envio_aceptacion)}</span>}
        {fila.email_cliente && <span className="break-all text-[11px] text-slate-400">{fila.email_cliente}</span>}
      </div>
    );
  }
  return <span className="text-[11px] text-slate-400">No solicitada</span>;
}

export default function TablaCompromisos({ filas, conAfianzadora }) {
  const [busqueda, setBusqueda] = useState("");

  const visibles = useMemo(() => {
    const q = normalizar(busqueda).trim();
    if (!q) return filas;
    return filas.filter((f) =>
      normalizar(
        [f.folio, f.numero_fianza, f.cliente_nombre, f.afianzadora_nombre, f.movimiento_nombre, f.tipo_etiqueta, f.categoria,
          f.nombre_persona, f.observaciones, f.email_cliente, f.creado_por].join(" ")
      ).includes(q)
    );
  }, [filas, busqueda]);

  const th = "px-3 py-2 font-medium";

  return (
    <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 p-3">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar folio, cliente, persona, observaciones..."
            aria-label="Buscar en el reporte"
            className="w-full rounded-md border border-slate-300 py-2 pl-9 pr-3 text-sm outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-100"
          />
        </div>
        <p className="text-xs text-slate-500">
          {busqueda ? `${numero(visibles.length)} de ${numero(filas.length)} compromisos` : `${numero(filas.length)} compromisos`}
        </p>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full min-w-[1080px] text-left text-sm">
          <thead className="bg-slate-50 text-xs text-slate-500">
            <tr>
              <th className={th}>Folio</th>
              <th className={th}>Cliente</th>
              {conAfianzadora && <th className={th}>Afianzadora</th>}
              <th className={th}>Tipo</th>
              <th className={th}>Persona</th>
              <th className={th}>Vencimiento</th>
              <th className={th}>Observaciones</th>
              <th className={th}>Aceptación del cliente</th>
              <th className={`${th} text-right`}>Prima del trámite</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visibles.length === 0 ? (
              <tr>
                <td colSpan={conAfianzadora ? 9 : 8} className="px-3 py-10 text-center text-sm text-slate-500">
                  {filas.length === 0 ? "No hay compromisos con estos filtros." : "Ningún compromiso coincide con la búsqueda."}
                </td>
              </tr>
            ) : (
              visibles.map((f) => (
                <tr key={f.id} className="align-top">
                  <td className="whitespace-nowrap px-3 py-2.5">
                    <span className="font-medium text-slate-900">{f.folio}</span>
                    {f.numero_fianza && <span className="block text-[11px] text-slate-400">{f.numero_fianza}</span>}
                  </td>
                  <td className="px-3 py-2.5 text-slate-700">{f.cliente_nombre}</td>
                  {conAfianzadora && <td className="px-3 py-2.5 text-slate-600">{f.afianzadora_nombre}</td>}
                  <td className="px-3 py-2.5">
                    <Tipo fila={f} />
                  </td>
                  <td className="px-3 py-2.5 text-slate-700">
                    {f.nombre_persona}
                    {f.categoria && <span className="block text-[11px] text-slate-400">{f.categoria}</span>}
                  </td>
                  <td className="px-3 py-2.5">
                    <Vencimiento fila={f} />
                  </td>
                  <td className="max-w-[16rem] break-words px-3 py-2.5 text-slate-600">
                    {f.observaciones || <span className="text-slate-400">Sin observaciones</span>}
                  </td>
                  <td className="px-3 py-2.5">
                    <Aceptacion fila={f} />
                  </td>
                  <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums">
                    <span className="font-semibold text-slate-900">{dinero(f.prima_total)}</span>
                    {f.estatus_pago && <span className="block text-[11px] text-slate-400">{f.estatus_pago}</span>}
                  </td>
                </tr>
              ))
            )}
          </tbody>
          {visibles.length > 0 && (
            <tfoot>
              <tr className="border-t-2 border-slate-200 bg-slate-50 font-semibold text-slate-900">
                <td className="px-3 py-2.5" colSpan={conAfianzadora ? 9 : 8}>
                  Total · {numero(visibles.length)} compromisos
                </td>
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </div>
  );
}