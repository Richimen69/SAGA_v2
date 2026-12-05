// Estados de un compromiso (los mismos que calcula el backend)
export const ESTADOS_COMPROMISO = [
  { id: "vencido", etiqueta: "Vencidos", singular: "Vencido", tono: "red" },
  { id: "por_vencer", etiqueta: "Por vencer", singular: "Por vencer", tono: "amber" },
  { id: "vigente", etiqueta: "Vigentes", singular: "Vigente", tono: "blue" },
  { id: "cumplido", etiqueta: "Cumplidos", singular: "Cumplido", tono: "green" },
];

// "pendiente" agrupa vencidos + por vencer + vigentes; "" = todos
export const OPCIONES_ESTADO = [
  { id: "pendiente", etiqueta: "Pendientes" },
  ...ESTADOS_COMPROMISO.map(({ id, etiqueta }) => ({ id, etiqueta })),
  { id: "", etiqueta: "Todos" },
];

export const OPCIONES_TIPO = [
  { id: "", etiqueta: "Todos" },
  { id: "DOCUMENTOS", etiqueta: "Por documentos" },
  { id: "PAGO", etiqueta: "Compromiso de pago" },
  { id: "SIN_TIPO", etiqueta: "Sin tipo" },
];

export const OPCIONES_CATEGORIA = [
  { id: "", etiqueta: "Todas" },
  { id: "BC-AFIANZADORA", etiqueta: "BC-AFIANZADORA" },
  { id: "CLIENTES-AFIANZADORA", etiqueta: "CLIENTES-AFIANZADORA" },
  { id: "CLIENTES-BC", etiqueta: "CLIENTES-BC" },
];

export const OPCIONES_ACEPTACION = [
  { id: "", etiqueta: "Todas" },
  { id: "no_solicitada", etiqueta: "No solicitada" },
  { id: "pendiente", etiqueta: "Pendiente de aceptación" },
  { id: "aceptado", etiqueta: "Aceptado por el cliente" },
];

const buscar = (lista, id) => lista.find((o) => o.id === id)?.etiqueta ?? "";
export const etiquetaEstado = (id) => (id === "pendiente" ? "Pendientes" : ESTADOS_COMPROMISO.find((e) => e.id === id)?.singular ?? "");
export const etiquetaTipo = (id) => buscar(OPCIONES_TIPO, id);
export const etiquetaAceptacion = (id) => buscar(OPCIONES_ACEPTACION, id);