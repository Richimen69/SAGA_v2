// xlsx-js-style: misma API que xlsx, pero guarda colores y negritas
import * as XLSX from "xlsx-js-style";
import { ESTADOS_COMPROMISO, etiquetaAceptacion, etiquetaEstado, etiquetaTipo } from "./compromisosEstados";
import { fechaDMA } from "./formatoReportes";

const FORMATO_MONEDA = '"$"#,##0.00';

const gris = { style: "thin", color: { rgb: "BFBFBF" } };
const CUADRICULA = { top: gris, bottom: gris, left: gris, right: gris };
const ORO = { patternType: "solid", fgColor: { rgb: "FFC000" } };
const ESTILOS = {
  titulo: {
    font: { bold: true, sz: 14, color: { rgb: "FFFFFF" } },
    fill: { patternType: "solid", fgColor: { rgb: "1E3A8A" } },
    alignment: { vertical: "center" },
  },
  subtitulo: { font: { italic: true, color: { rgb: "475569" } } },
  encabezado: {
    font: { bold: true, color: { rgb: "000000" } },
    fill: ORO,
    border: CUADRICULA,
    alignment: { horizontal: "center", vertical: "center", wrapText: true },
  },
  celda: { border: CUADRICULA, alignment: { vertical: "top" } },
  texto: { border: CUADRICULA, alignment: { vertical: "top", wrapText: true } }, // observaciones largas
  monto: { border: CUADRICULA, alignment: { horizontal: "right", vertical: "top", indent: 1 } },
  total: { font: { bold: true }, fill: ORO, border: CUADRICULA },
  nota: { font: { color: { rgb: "92400E" } }, fill: { patternType: "solid", fgColor: { rgb: "FEF3C7" } } },
};
const NUMERO_TOTAL = { alignment: { horizontal: "right", indent: 1 } };

const limpiarNombre = (texto) => texto.replace(/[\\/:*?"<>|]/g, "").trim();
const dmy = (iso) => iso.split("-").reverse().join("-");

const textoFiltros = (reporte) => {
  const f = reporte.filtros || {};
  const partes = [`Afianzadora: ${reporte.nombreAfianzadora || "Todas"}`, `Estado: ${etiquetaEstado(f.estado) || "Todos"}`];
  if (f.tipo) partes.push(`Tipo: ${etiquetaTipo(f.tipo)}`);
  if (f.categoria) partes.push(`Categoría: ${f.categoria}`);
  if (f.aceptacion) partes.push(`Aceptación: ${etiquetaAceptacion(f.aceptacion)}`);
  if (f.desde || f.hasta) partes.push(`Vencen del ${f.desde ? fechaDMA(f.desde) : "inicio"} al ${f.hasta ? fechaDMA(f.hasta) : "fin"}`);
  partes.push(`Corte: ${fechaDMA(reporte.corte)}`);
  return partes.join(" · ");
};

/**
 * Hoja de compromisos: un renglón por compromiso, con su tipo, persona, vencimiento, cumplimiento y aceptación.
 * El total (conteo) es una fórmula; tiene filtros en el encabezado. La prima es la del trámite y se repite si un
 * trámite tiene varios compromisos, por eso no se suma.
 */
export const construirHojaCompromisos = (reporte) => {
  const conAfianzadora = reporte.filtros?.afianzadora_id == null;
  const col = (titulo, get, extra = {}) => ({ titulo, get, ...extra });
  const columnas = [
    ...(conAfianzadora ? [col("Afianzadora", (f) => f.afianzadora_nombre)] : []),
    col("Folio", (f) => f.folio),
    col("No. de fianza", (f) => f.numero_fianza),
    col("Cliente", (f) => f.cliente_nombre),
    col("Movimiento", (f) => f.movimiento_nombre),
    col("Tipo de compromiso", (f) => f.tipo_etiqueta),
    col("Categoría", (f) => f.categoria),
    col("Persona", (f) => f.nombre_persona),
    col("Observaciones", (f) => f.observaciones, { texto: true, ancho: 46 }),
    col("Vencimiento", (f) => fechaDMA(f.fecha_vencimiento)),
    col("Estado", (f) => etiquetaEstado(f.estado)),
    col("Fecha de cumplimiento", (f) => fechaDMA(f.fecha_completado)),
    col("Cumplido por", (f) => f.completado_por),
    col("Aceptación del cliente", (f) => f.aceptacion_etiqueta),
    col("Email del cliente", (f) => f.email_cliente),
    col("Aceptación enviada", (f) => fechaDMA(f.fecha_envio_aceptacion)),
    col("Aceptación recibida", (f) => fechaDMA(f.fecha_aceptacion)),
    col("Creado por", (f) => f.creado_por),
    col("Fecha de creación", (f) => fechaDMA(f.fecha_creacion)),
    col("Prima total del trámite", (f) => f.prima_total, { moneda: true }),
    col("Estatus de pago", (f) => f.estatus_pago),
  ];
  const ultima = columnas.length - 1;

  const ws = {};
  const merges = [];
  const alturas = [];
  const poner = (r, c, celda) => {
    ws[XLSX.utils.encode_cell({ r, c })] = celda;
  };

  let r = 0;
  for (let c = 0; c <= ultima; c++) poner(r, c, { t: "s", v: "", s: ESTILOS.titulo });
  poner(r, 0, { t: "s", v: "REPORTE DE COMPROMISOS", s: ESTILOS.titulo });
  merges.push({ s: { r, c: 0 }, e: { r, c: ultima } });
  alturas[r] = { hpt: 26 };
  r++;
  poner(r, 0, { t: "s", v: textoFiltros(reporte), s: ESTILOS.subtitulo });
  merges.push({ s: { r, c: 0 }, e: { r, c: ultima } });
  r += 2;

  const filaEncabezado = r;
  columnas.forEach((c, i) => poner(r, i, { t: "s", v: c.titulo, s: ESTILOS.encabezado }));
  alturas[r] = { hpt: 30 };
  r++;

  const primera = r;
  for (const fila of reporte.filas) {
    columnas.forEach((c, i) => {
      const valor = c.get(fila);
      if (c.moneda) poner(r, i, { t: "n", v: Number(valor) || 0, z: FORMATO_MONEDA, s: ESTILOS.monto });
      else poner(r, i, { t: "s", v: String(valor ?? ""), s: c.texto ? ESTILOS.texto : ESTILOS.celda });
    });
    r++;
  }
  const ultimaFila = r - 1;

  // Total: cuántos compromisos hay en el archivo, con fórmula (cuenta los folios)
  for (let c = 0; c <= ultima; c++) poner(r, c, { t: "s", v: "", s: ESTILOS.total });
  const folioCol = XLSX.utils.encode_col(columnas.findIndex((c) => c.titulo === "Folio"));
  poner(r, 0, { t: "s", v: "TOTAL de compromisos", s: ESTILOS.total });
  poner(r, columnas.findIndex((c) => c.titulo === "Folio"), {
    t: "n",
    f: `COUNTA(${folioCol}${primera + 1}:${folioCol}${ultimaFila + 1})`,
    v: reporte.filas.length,
    s: { ...ESTILOS.total, ...NUMERO_TOTAL },
  });
  r++;

  if (reporte.truncado) {
    r++;
    for (let c = 0; c <= ultima; c++) poner(r, c, { t: "s", v: "", s: ESTILOS.nota });
    poner(r, 0, {
      t: "s",
      v: `Nota: hay ${reporte.totales.compromisos} compromisos; este archivo incluye los primeros ${reporte.filas.length}. Acota con los filtros para ver el resto.`,
      s: ESTILOS.nota,
    });
    merges.push({ s: { r, c: 0 }, e: { r, c: ultima } });
    r++;
  }

  ws["!ref"] = XLSX.utils.encode_range({ s: { r: 0, c: 0 }, e: { r: r - 1, c: ultima } });
  ws["!autofilter"] = { ref: XLSX.utils.encode_range({ s: { r: filaEncabezado, c: 0 }, e: { r: ultimaFila, c: ultima } }) };
  ws["!merges"] = merges;
  ws["!rows"] = alturas;
  ws["!cols"] = columnas.map((c) => {
    const mayor = Math.max(c.titulo.length, ...reporte.filas.map((f) => String(c.get(f) ?? "").length), c.moneda ? 14 : 0);
    return { wch: Math.min(Math.max(mayor + 2, 11), c.ancho ?? 32) };
  });
  return ws;
};

/** Hoja de resumen: por estado, por tipo, por aceptación y por afianzadora. */
export const construirHojaResumen = (reporte) => {
  const ws = {};
  const merges = [];
  const poner = (r, c, celda) => {
    ws[XLSX.utils.encode_cell({ r, c })] = celda;
  };
  const tabla = (r, encabezados, filas) => {
    encabezados.forEach((t, c) => poner(r, c, { t: "s", v: t, s: ESTILOS.encabezado }));
    r++;
    for (const fila of filas) {
      fila.forEach((v, c) => poner(r, c, typeof v === "number" ? { t: "n", v, s: ESTILOS.celda } : { t: "s", v: String(v), s: ESTILOS.celda }));
      r++;
    }
    return r + 1;
  };

  let r = 0;
  for (let c = 0; c <= 3; c++) poner(r, c, { t: "s", v: "", s: ESTILOS.titulo });
  poner(r, 0, { t: "s", v: "RESUMEN DE COMPROMISOS", s: ESTILOS.titulo });
  merges.push({ s: { r, c: 0 }, e: { r, c: 3 } });
  r++;
  poner(r, 0, { t: "s", v: textoFiltros(reporte), s: ESTILOS.subtitulo });
  merges.push({ s: { r, c: 0 }, e: { r, c: 3 } });
  r += 2;

  // Por estado: todos los compromisos de los demás filtros, sin importar el filtro de estado
  r = tabla(r, ["Estado (sin filtrar por estado)", "Compromisos"], ESTADOS_COMPROMISO.map((e) => [e.singular, reporte.por_estado[e.id] ?? 0]));
  // Lo demás: el listado ya filtrado
  r = tabla(r, ["Tipo (del listado)", "Compromisos"], [
    ["Por documentos", reporte.por_tipo?.DOCUMENTOS ?? 0],
    ["Compromiso de pago", reporte.por_tipo?.PAGO ?? 0],
    ["Sin tipo", reporte.por_tipo?.SIN_TIPO ?? 0],
  ]);
  r = tabla(r, ["Aceptación del cliente (del listado)", "Compromisos"], [
    ["No solicitada", reporte.por_aceptacion?.no_solicitada ?? 0],
    ["Pendiente de aceptación", reporte.por_aceptacion?.pendiente ?? 0],
    ["Aceptado por el cliente", reporte.por_aceptacion?.aceptado ?? 0],
  ]);

  // Por afianzadora, con total (fórmulas de suma)
  ["Afianzadora (del listado)", "Compromisos", "Vencidos", "Trámites"].forEach((t, c) => poner(r, c, { t: "s", v: t, s: ESTILOS.encabezado }));
  r++;
  const primera = r;
  for (const a of reporte.por_afianzadora) {
    poner(r, 0, { t: "s", v: a.afianzadora_nombre, s: ESTILOS.celda });
    poner(r, 1, { t: "n", v: a.compromisos, s: ESTILOS.celda });
    poner(r, 2, { t: "n", v: a.vencidos, s: ESTILOS.celda });
    poner(r, 3, { t: "n", v: a.tramites, s: ESTILOS.celda });
    r++;
  }
  if (reporte.por_afianzadora.length > 0) {
    const ultimaFila = r - 1;
    for (let c = 0; c <= 3; c++) poner(r, c, { t: "s", v: "", s: ESTILOS.total });
    poner(r, 0, { t: "s", v: "TOTAL", s: ESTILOS.total });
    [["B", 1, reporte.por_afianzadora.reduce((s, a) => s + a.compromisos, 0)], ["C", 2, reporte.por_afianzadora.reduce((s, a) => s + a.vencidos, 0)]].forEach(
      ([letra, c, valor]) =>
        poner(r, c, { t: "n", f: `SUM(${letra}${primera + 1}:${letra}${ultimaFila + 1})`, v: valor, s: { ...ESTILOS.total, ...NUMERO_TOTAL } })
    );
    poner(r, 3, { t: "n", v: reporte.totales.tramites, s: { ...ESTILOS.total, ...NUMERO_TOTAL } }); // trámites distintos: no se suma por afianzadora
    r++;
  }

  ws["!ref"] = XLSX.utils.encode_range({ s: { r: 0, c: 0 }, e: { r: r - 1, c: 3 } });
  ws["!merges"] = merges;
  ws["!cols"] = [{ wch: 40 }, { wch: 14 }, { wch: 12 }, { wch: 12 }];
  return ws;
};

export const exportarReporteCompromisos = ({ reporte }) => {
  if (!reporte?.filas?.length) return { vacio: true };

  const libro = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(libro, construirHojaCompromisos(reporte), "Compromisos");
  XLSX.utils.book_append_sheet(libro, construirHojaResumen(reporte), "Resumen");

  const quien = reporte.nombreAfianzadora ? limpiarNombre(reporte.nombreAfianzadora) : "Todas";
  const archivo = `Reporte_compromisos_${quien}_${dmy(reporte.corte)}.xlsx`;
  XLSX.writeFile(libro, archivo);
  return { vacio: false, archivo };
};