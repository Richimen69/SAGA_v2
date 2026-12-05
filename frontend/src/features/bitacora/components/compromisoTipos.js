import { FileText, Banknote } from "lucide-react";

// Valores que se mandan al backend en el campo `tipo_compromiso`.
// Si en Django usas otros valores, cámbialos solo aquí.
// `chip` = colores del distintivo (azul/violeta a propósito: rojo, ámbar y verde
// ya se usan para el ESTADO del compromiso y no deben confundirse).
export const TIPOS_COMPROMISO = [
  {
    value: "DOCUMENTOS",
    label: "Por documentos",
    corto: "Documentos", // versión corta para la tabla
    Icon: FileText,
    chip: "bg-sky-50 text-sky-900 ring-1 ring-sky-200",
  },
  {
    value: "PAGO",
    label: "Compromiso de pago",
    corto: "Pago",
    Icon: Banknote,
    chip: "bg-violet-50 text-violet-900 ring-1 ring-violet-200",
  },
];

export const tipoLabel = (valor) =>
  TIPOS_COMPROMISO.find((t) => t.value === valor)?.label || valor || "";