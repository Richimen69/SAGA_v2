import React from "react";
import { CheckCircle2, Mail } from "lucide-react";

// Aviso compacto del estado de aceptación del cliente, para la tabla de trámites.
// Solo cuenta compromisos NO completados a los que se les pidió aceptación.
//  - verde  = el cliente ya aceptó
//  - ámbar  = esperando que el cliente acepte
// Clic = abre el modal en la pestaña de compromisos (onClick lo define la tabla).
export default function AceptacionResumen({ compromisos = [], onClick }) {
  const conSolicitud = compromisos.filter(
    (c) => !c.completado && c.aceptacion_estado,
  );
  if (conSolicitud.length === 0) return null;

  const aceptados = conSolicitud.filter((c) => c.aceptacion_estado === "ACEPTADO").length;
  const porAceptar = conSolicitud.length - aceptados;
  const uno = conSolicitud.length === 1;

  const abrir = (e) => {
    e.stopPropagation();
    onClick?.();
  };

  const base =
    "flex items-center gap-1.5 whitespace-nowrap rounded-md px-2 py-1 text-xs font-semibold transition-colors focus:outline-none focus:ring-2 focus:ring-[#003f4f]";

  return (
    <div className="flex flex-col items-start gap-1">
      {aceptados > 0 && (
        <button
          type="button"
          onClick={abrir}
          title="El cliente aceptó. Clic para ver los compromisos."
          className={`${base} bg-emerald-50 text-emerald-900 ring-1 ring-emerald-200 hover:bg-emerald-100`}
        >
          <CheckCircle2 size={14} aria-hidden="true" />
          {uno ? "Aceptado por el cliente" : `${aceptados} aceptado${aceptados === 1 ? "" : "s"} por el cliente`}
        </button>
      )}
      {porAceptar > 0 && (
        <button
          type="button"
          onClick={abrir}
          title="Falta que el cliente acepte. Clic para ver los compromisos."
          className={`${base} bg-white text-amber-900 ring-1 ring-amber-300 hover:bg-amber-50`}
        >
          <Mail size={14} aria-hidden="true" />
          {uno ? "Esperando aceptación" : `${porAceptar} por aceptar`}
        </button>
      )}
    </div>
  );
}