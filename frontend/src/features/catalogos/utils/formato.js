const moneda = new Intl.NumberFormat("es-MX", {
  style: "currency",
  currency: "MXN",
  minimumFractionDigits: 2,
});

export const formatoMoneda = (valor) => moneda.format(Number(valor) || 0);

export const formatoPorcentaje = (valor) =>
  `${(Number(valor) || 0).toLocaleString("es-MX", { maximumFractionDigits: 2 })}%`;

export const MESES_CORTOS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];

// [{ mes: 3, factor: 2 }, { mes: 4, factor: 2 }] -> "Mar ×2, Abr ×2"
export const textoMeses = (meses = []) =>
  meses.map((m) => `${MESES_CORTOS[m.mes - 1] ?? m.mes} ×${Number(m.factor)}`).join(", ");

// +$1,500.00 / −$500.00 (con signo)
export const formatoMonedaConSigno = (valor) => {
  const v = Number(valor) || 0;
  return `${v < 0 ? "−" : "+"}${formatoMoneda(Math.abs(v))}`;
};