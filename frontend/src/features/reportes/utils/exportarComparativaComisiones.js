// xlsx-js-style: misma API que xlsx, pero guarda colores y negritas
import * as XLSX from "xlsx-js-style";
import { fechaDMA } from "./formatoReportes";

const FORMATO_MONEDA = '"$"#,##0.00';
const gris = { style: "thin", color: { rgb: "BFBFBF" } };
const CUADRICULA = { top: gris, bottom: gris, left: gris, right: gris };
const ESTILOS = {
  titulo: {
    font: { bold: true, sz: 14, color: { rgb: "FFFFFF" } },
    fill: { patternType: "solid", fgColor: { rgb: "076163" } },
    alignment: { vertical: "center" },
  },
  subtitulo: { font: { italic: true, color: { rgb: "475569" } } },
  encabezado: {
    font: { bold: true, color: { rgb: "000000" } },
    fill: { patternType: "solid", fgColor: { rgb: "FFC000" } },
    border: CUADRICULA,
    alignment: { horizontal: "center", vertical: "center", wrapText: true },
  },
  celda: { border: CUADRICULA, alignment: { vertical: "top" } },
  texto: { border: CUADRICULA, alignment: { vertical: "top", wrapText: true } },
  monto: { border: CUADRICULA, alignment: { horizontal: "right", vertical: "top", indent: 1 } },
};

const limpiarNombre = (texto) => texto.replace(/[\\/:*?"<>|]/g, "").trim();
const dmy = (iso) => iso.split("-").reverse().join("-");

/** Hoja con título, subtítulo, encabezados con filtro y una fila por registro. */
const hojaTabla = (titulo, subtitulo, columnas, filas) => {
  const ws = {};
  const merges = [];
  const poner = (r, c, celda) => {
    ws[XLSX.utils.encode_cell({ r, c })] = celda;
  };
  const ultima = columnas.length - 1;

  for (let c = 0; c <= ultima; c++) poner(0, c, { t: "s", v: "", s: ESTILOS.titulo });
  poner(0, 0, { t: "s", v: titulo, s: ESTILOS.titulo });
  merges.push({ s: { r: 0, c: 0 }, e: { r: 0, c: ultima } });
  poner(1, 0, { t: "s", v: subtitulo, s: ESTILOS.subtitulo });
  merges.push({ s: { r: 1, c: 0 }, e: { r: 1, c: ultima } });

  const encabezado = 3;
  columnas.forEach((col, c) => poner(encabezado, c, { t: "s", v: col.titulo, s: ESTILOS.encabezado }));
  let r = encabezado + 1;
  for (const fila of filas) {
    columnas.forEach((col, c) => {
      const valor = col.valor(fila);
      if (col.moneda) poner(r, c, { t: "n", v: Number(valor) || 0, z: FORMATO_MONEDA, s: ESTILOS.monto });
      else poner(r, c, { t: "s", v: String(valor ?? ""), s: col.largo ? ESTILOS.texto : ESTILOS.celda });
    });
    r++;
  }
  if (filas.length === 0) {
    poner(r, 0, { t: "s", v: "Sin registros", s: ESTILOS.celda });
    r++;
  }

  ws["!ref"] = XLSX.utils.encode_range({ s: { r: 0, c: 0 }, e: { r: r - 1, c: ultima } });
  ws["!autofilter"] = { ref: XLSX.utils.encode_range({ s: { r: encabezado, c: 0 }, e: { r: Math.max(r - 1, encabezado), c: ultima } }) };
  ws["!merges"] = merges;
  ws["!rows"] = [{ hpt: 26 }, , , { hpt: 30 }];
  ws["!cols"] = columnas.map((col) => {
    const mayor = Math.max(col.titulo.length, ...filas.map((f) => String(col.valor(f) ?? "").length), col.moneda ? 14 : 0);
    return { wch: Math.min(Math.max(mayor + 2, 12), col.largo ? 60 : 36) };
  });
  return ws;
};

const hojaResumen = (comparativa, nombreAfianzadora) => {
  const { resumen } = comparativa;
  const filas = [
    ["Fianzas en el archivo", resumen.fianzas_archivo],
    ["Fianzas en el reporte del sistema", resumen.fianzas_sistema],
    ["Coinciden", resumen.coinciden],
    ["Coinciden con diferencia de importe o de renglones", resumen.con_diferencia],
    ["Faltan en el sistema (vienen en el archivo)", resumen.faltan_en_sistema],
    ["Sobran en el sistema (no vienen en el archivo)", resumen.sobran_en_sistema],
    ["Trámites del sistema sin número de fianza", resumen.sistema_sin_numero],
    ["Comisión total del archivo", resumen.comision_total_archivo, true],
    ["Comisión total del sistema", resumen.comision_total_sistema, true],
    ["Diferencia (sistema − archivo)", resumen.comision_total_sistema - resumen.comision_total_archivo, true],
  ];
  const columnas = [
    { titulo: "Concepto", valor: (f) => f[0] },
    { titulo: "Valor", valor: (f) => f[1], moneda: false },
  ];
  const ws = hojaTabla(
    "COMPARATIVA CON LA AFIANZADORA",
    `Afianzadora: ${nombreAfianzadora || "Todas"} · Periodo: ${fechaDMA(comparativa.desde)} al ${fechaDMA(comparativa.hasta)} · Archivos: ${comparativa.archivos
      .map((a) => a.nombre)
      .join(", ")}`,
    columnas,
    filas
  );
  // Los importes de este resumen llevan formato de moneda; los conteos, no
  filas.forEach((f, i) => {
    const celda = ws[XLSX.utils.encode_cell({ r: 4 + i, c: 1 })];
    celda.t = "n";
    celda.v = Number(f[1]) || 0;
    celda.s = ESTILOS.monto;
    if (f[2]) celda.z = FORMATO_MONEDA;
  });
  return ws;
};

export const exportarComparativaComisiones = ({ comparativa, nombreAfianzadora }) => {
  const subtitulo = `Afianzadora: ${nombreAfianzadora || "Todas"} · Periodo: ${fechaDMA(comparativa.desde)} al ${fechaDMA(comparativa.hasta)}`;
  const fianza = { titulo: "No. de fianza", valor: (f) => f.numero_fianza };

  const libro = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(libro, hojaResumen(comparativa, nombreAfianzadora), "Resumen");
  XLSX.utils.book_append_sheet(
    libro,
    hojaTabla("FALTAN EN EL SISTEMA · vienen en el archivo y no están en el reporte", subtitulo, [
      fianza,
      { titulo: "Fiado", valor: (f) => f.fiado },
      { titulo: "Movimiento (archivo)", valor: (f) => f.movimientos },
      { titulo: "Renglones", valor: (f) => f.renglones },
      { titulo: "Prima total", valor: (f) => f.prima_total, moneda: true },
      { titulo: "Comisión total (archivo)", valor: (f) => f.comision_total_archivo, moneda: true },
      { titulo: "Archivo", valor: (f) => f.archivos },
      { titulo: "Folio en el sistema", valor: (f) => f.folio_sistema },
      { titulo: "Por qué no está en el reporte", valor: (f) => f.motivo, largo: true },
    ], comparativa.faltan_en_sistema),
    "Faltan en el sistema"
  );
  XLSX.utils.book_append_sheet(
    libro,
    hojaTabla("SOBRAN EN EL SISTEMA · están en el reporte y no vienen en el archivo", subtitulo, [
      fianza,
      { titulo: "Folio", valor: (f) => f.folio },
      { titulo: "Cliente", valor: (f) => f.cliente_nombre },
      { titulo: "Movimiento", valor: (f) => f.movimientos },
      { titulo: "Fecha de pago", valor: (f) => fechaDMA(f.fecha_pago) },
      { titulo: "Prima total", valor: (f) => f.prima_total, moneda: true },
      { titulo: "Comisión total (sistema)", valor: (f) => f.comision_total_sistema, moneda: true },
    ], comparativa.sobran_en_sistema),
    "Sobran en el sistema"
  );
  const columnasCoinciden = [
    fianza,
    { titulo: "Folio", valor: (f) => f.folio },
    { titulo: "Cliente", valor: (f) => f.cliente_nombre },
    { titulo: "Movimiento (sistema)", valor: (f) => f.movimientos_sistema },
    { titulo: "Movimiento (archivo)", valor: (f) => f.movimientos_archivo },
    { titulo: "Renglones sistema", valor: (f) => f.renglones_sistema },
    { titulo: "Renglones archivo", valor: (f) => f.renglones_archivo },
    { titulo: "Comisión sistema", valor: (f) => f.comision_total_sistema, moneda: true },
    { titulo: "Comisión archivo", valor: (f) => f.comision_total_archivo, moneda: true },
    { titulo: "Diferencia", valor: (f) => f.diferencia, moneda: true },
    { titulo: "Observación", valor: (f) => f.motivo_diferencia, largo: true },
  ];
  XLSX.utils.book_append_sheet(
    libro,
    hojaTabla("COINCIDEN CON DIFERENCIA", subtitulo, columnasCoinciden, comparativa.coinciden.filter((c) => c.difiere)),
    "Con diferencia"
  );
  XLSX.utils.book_append_sheet(libro, hojaTabla("COINCIDEN", subtitulo, columnasCoinciden, comparativa.coinciden), "Coinciden");

  const quien = nombreAfianzadora ? limpiarNombre(nombreAfianzadora) : "Todas";
  const archivo = `Comparativa_comisiones_${quien}_${dmy(comparativa.desde)}_al_${dmy(comparativa.hasta)}.xlsx`;
  XLSX.writeFile(libro, archivo);
  return { archivo };
};
