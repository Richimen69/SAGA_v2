import React, { useState } from "react";
import { format, parseISO } from "date-fns";
import { es } from "date-fns/locale";
import { AlertTriangle, CheckCircle2, Clock, Mail } from "lucide-react";
import CompletarCompromisoForm from "./CompletarCompromisoForm";
import TipoCompromisoChip from "./TipoCompromisoChip";

const fmtFecha = (f) => {
  if (!f) return "Sin fecha";
  try {
    return format(parseISO(f), "dd MMM yyyy", { locale: es });
  } catch (e) {
    return f;
  }
};

const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

// Estado visual de un compromiso. Usa los campos que ya calcula el backend
// (completado, esta_vencido, dias_para_vencer).
function estadoCompromiso(c) {
  if (c.completado) {
    return {
      label: "Completado",
      Icon: CheckCircle2,
      borde: "border-l-emerald-600",
      badge: "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200",
    };
  }
  const dias = c.dias_para_vencer;
  if (c.esta_vencido) {
    const n = Math.abs(dias ?? 0);
    return {
      label: n ? `Vencido hace ${plural(n, "día", "días")}` : "Vencido",
      Icon: AlertTriangle,
      borde: "border-l-red-600",
      badge: "bg-red-50 text-red-800 ring-1 ring-red-200",
    };
  }
  const label =
    dias === 0
      ? "Vence hoy"
      : dias === 1
        ? "Vence mañana"
        : dias != null
          ? `Vence en ${dias} días`
          : "Pendiente";
  const pronto = dias != null && dias <= 3;
  return {
    label,
    Icon: Clock,
    borde: pronto ? "border-l-amber-500" : "border-l-[#003f4f]",
    badge: pronto
      ? "bg-amber-50 text-amber-900 ring-1 ring-amber-300"
      : "bg-gray-100 text-gray-800 ring-1 ring-gray-200",
  };
}

/**
 * Lista de compromisos de un trámite.
 * - tramite + onCompletado: si se pasan, los pendientes muestran el botón "Completar".
 *   Sin ellos la lista es de solo lectura.
 */
export default function ListaCompromisos({
  compromisos = [],
  tramite,
  onCompletado,
}) {
  const [abierto, setAbierto] = useState(null); // id del compromiso que se está completando
  const puedeCompletar = !!tramite && !!onCompletado;

  if (compromisos.length === 0) {
    return (
      <p className="rounded-xl bg-gray-50 p-6 text-center text-sm text-gray-600">
        Este trámite no tiene compromisos.
      </p>
    );
  }

  // Pendientes primero (por fecha de vencimiento); completados al final
  const ordenados = [...compromisos].sort((a, b) => {
    if (a.completado !== b.completado) return a.completado ? 1 : -1;
    return (a.fecha_vencimiento || "9999").localeCompare(
      b.fecha_vencimiento || "9999",
    );
  });

  const pendientes = compromisos.filter((c) => !c.completado);
  const vencidos = pendientes.filter((c) => c.esta_vencido).length;
  const completados = compromisos.length - pendientes.length;

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-600">
        {plural(pendientes.length, "pendiente", "pendientes")}
        {vencidos > 0 && (
          <span className="font-semibold text-red-800">
            {" · "}
            {plural(vencidos, "vencido", "vencidos")}
          </span>
        )}
        {completados > 0 &&
          ` · ${plural(completados, "completado", "completados")}`}
      </p>

      <ul className="space-y-3">
        {ordenados.map((c) => {
          const e = estadoCompromiso(c);
          const otrosPendientes = pendientes.filter((p) => p.id !== c.id).length;
          return (
            <li
              key={c.id}
              className={`rounded-xl border border-l-4 border-gray-200 bg-white p-4 ${e.borde}`}
            >
              {/* Tipo + aceptación: siempre visibles, aunque falten datos */}
              <div className="mb-2 flex flex-wrap items-center gap-2">
                {c.tipo_compromiso ? (
                  <TipoCompromisoChip tipo={c.tipo_compromiso} />
                ) : (
                  <span className="inline-flex items-center rounded-md bg-gray-100 px-2 py-1 text-xs font-semibold text-gray-800 ring-1 ring-gray-200">
                    Tipo: sin definir
                  </span>
                )}

                {c.aceptacion_estado === "ACEPTADO" ? (
                  <span className="inline-flex items-center gap-1.5 rounded-md bg-emerald-50 px-2 py-1 text-xs font-semibold text-emerald-900 ring-1 ring-emerald-200">
                    <CheckCircle2 size={14} aria-hidden="true" />
                    Aceptado por el cliente
                    {c.fecha_aceptacion
                      ? ` · ${fmtFecha(String(c.fecha_aceptacion).slice(0, 10))}`
                      : ""}
                  </span>
                ) : c.aceptacion_estado === "PENDIENTE" ? (
                  <span className="inline-flex items-center gap-1.5 rounded-md bg-white px-2 py-1 text-xs font-semibold text-amber-900 ring-1 ring-amber-300">
                    <Mail size={14} aria-hidden="true" />
                    Esperando aceptación del cliente
                  </span>
                ) : (
                  !c.completado && (
                    <span className="inline-flex items-center rounded-md px-2 py-1 text-xs font-medium text-gray-600 ring-1 ring-gray-200">
                      Aceptación del cliente: no solicitada
                    </span>
                  )
                )}
              </div>

              <div className="flex flex-wrap items-start justify-between gap-2">
                <p className="whitespace-pre-wrap font-semibold text-gray-900">
                  {c.observaciones || "Sin descripción"}
                </p>
                <span
                  className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${e.badge}`}
                >
                  <e.Icon size={14} aria-hidden="true" />
                  {e.label}
                </span>
              </div>

              <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-[13px] text-gray-600">
                <div className="flex gap-1.5">
                  <dt className="font-medium">Vence:</dt>
                  <dd>{fmtFecha(c.fecha_vencimiento)}</dd>
                </div>
                {c.nombre_persona && (
                  <div className="flex gap-1.5">
                    <dt className="font-medium">Responsable:</dt>
                    <dd>{c.nombre_persona}</dd>
                  </div>
                )}
                {c.categoria && (
                  <div className="flex gap-1.5">
                    <dt className="font-medium">Categoría:</dt>
                    <dd>{c.categoria}</dd>
                  </div>
                )}
                {c.completado && (
                  <div className="flex gap-1.5">
                    <dt className="font-medium">Completado el:</dt>
                    <dd>{fmtFecha(c.fecha_completado)}</dd>
                  </div>
                )}
              </dl>

              {/* `completado_por` guarda las notas de cierre (así lo captura el formulario) */}
              {c.completado && c.completado_por && (
                <p className="mt-2 whitespace-pre-wrap rounded-lg bg-gray-50 px-3 py-2 text-[13px] text-gray-700">
                  <span className="font-semibold">Notas de cierre:</span>{" "}
                  {c.completado_por}
                </p>
              )}

              {!c.completado && puedeCompletar && (
                <div className="mt-3">
                  {abierto === c.id ? (
                    <div className="border-t border-gray-200 pt-4">
                      <CompletarCompromisoForm
                        compromisoId={c.id}
                        tramite={tramite}
                        otrosPendientes={otrosPendientes}
                        onCancel={() => setAbierto(null)}
                        onSuccess={() => {
                          setAbierto(null);
                          onCompletado();
                        }}
                      />
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setAbierto(c.id)}
                      className="flex h-10 items-center gap-2 rounded-[10px] border border-gray-300 bg-white px-4 text-sm font-semibold text-gray-900 transition-colors hover:border-emerald-300 hover:bg-emerald-50 focus:outline-none focus:ring-2 focus:ring-[#003f4f]"
                    >
                      <CheckCircle2 size={16} aria-hidden="true" />
                      Completar
                    </button>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}