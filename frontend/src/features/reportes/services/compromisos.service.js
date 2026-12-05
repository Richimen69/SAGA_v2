import fetchApi from "@/shared/services/apiNew";

// Todos los filtros son opcionales.
//   estado:     pendiente | vencido | por_vencer | vigente | cumplido   (vacío = todos)
//   tipo:       DOCUMENTOS | PAGO | SIN_TIPO
//   categoria:  BC-AFIANZADORA | CLIENTES-AFIANZADORA | CLIENTES-BC
//   aceptacion: no_solicitada | pendiente | aceptado
//   desde / hasta (AAAA-MM-DD): fecha de vencimiento del compromiso
export const fetchReporteCompromisos = ({ afianzadoraId, estado, tipo, categoria, aceptacion, desde, hasta } = {}) => {
  const params = new URLSearchParams();
  if (afianzadoraId) params.append("afianzadora_id", String(afianzadoraId));
  if (estado) params.append("estado", estado);
  if (tipo) params.append("tipo", tipo);
  if (categoria) params.append("categoria", categoria);
  if (aceptacion) params.append("aceptacion", aceptacion);
  if (desde) params.append("fecha_inicio", desde);
  if (hasta) params.append("fecha_fin", hasta);
  const consulta = params.toString();
  return fetchApi(`reportes/compromisos/${consulta ? `?${consulta}` : ""}`);
};