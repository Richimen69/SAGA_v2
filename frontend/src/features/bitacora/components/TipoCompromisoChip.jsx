import React from "react";
import { TIPOS_COMPROMISO } from "./compromisoTipos";

// Distintivo con icono + texto del tipo de compromiso.
// Nunca depende solo del color: siempre lleva icono y etiqueta.
export default function TipoCompromisoChip({ tipo, className = "" }) {
  const t = TIPOS_COMPROMISO.find((x) => x.value === tipo);
  if (!t) return null;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-semibold ${t.chip} ${className}`}
    >
      <t.Icon size={14} aria-hidden="true" />
      {t.label}
    </span>
  );
}