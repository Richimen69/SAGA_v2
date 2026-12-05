#!/usr/bin/env node
/**
 * Detecta diferencias de MAYÚSCULAS/minúsculas entre lo que importa tu código y el nombre real del archivo.
 *
 * Por qué: Windows no distingue mayúsculas, así que  import "./components/tabla"  funciona aunque el archivo
 * se llame Tabla.jsx. Docker (Linux) SÍ distingue y el build falla. Este script lo encuentra ANTES.
 *
 * Uso (desde la raíz del frontend, en tu computadora):   node scripts/comprobar-importaciones.mjs
 * Sale con código 1 si encuentra problemas (sirve también para el CI más adelante).
 */
import fs from "node:fs";
import path from "node:path";

const raiz = process.cwd();
const src = path.join(raiz, "src");
const publico = path.join(raiz, "public");
const CODIGO = [".js", ".jsx", ".ts", ".tsx", ".mjs"];
const EXT = [...CODIGO, ".json", ".css", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"];

if (!fs.existsSync(src)) {
  console.error("No encuentro la carpeta src/. Ejecuta el script desde la raíz del frontend.");
  process.exit(2);
}

function* recorrer(dir) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    if (e.name === "node_modules" || e.name === "dist" || e.name.startsWith(".")) continue;
    const p = path.join(dir, e.name);
    if (e.isDirectory()) yield* recorrer(p);
    else if (CODIGO.includes(path.extname(e.name))) yield p;
  }
}

// ¿Existe esta ruta con EXACTAMENTE esas mayúsculas? (se comprueba segmento por segmento)
function resolverExacto(abs, base = raiz) {
  let actual = base;
  for (const seg of path.relative(base, abs).split(path.sep)) {
    if (seg === "" || seg === ".") continue;
    let nombres;
    try { nombres = fs.readdirSync(actual); } catch { return { ok: false }; }
    if (nombres.includes(seg)) { actual = path.join(actual, seg); continue; }
    const parecido = nombres.find((n) => n.toLowerCase() === seg.toLowerCase());
    return { ok: false, real: parecido ? path.join(actual, parecido) : null };
  }
  return { ok: true };
}

function candidatos(abs) {
  const lista = [abs];
  for (const e of EXT) lista.push(abs + e);
  for (const e of CODIGO) lista.push(path.join(abs, "index" + e));
  return lista;
}

const problemas = [];
const reImport = /(?:import|export)\s+(?:[^"'`;]*?\sfrom\s+)?["']([^"']+)["']|import\(\s*["']([^"']+)["']\s*\)/g;
const rePublic = /["'`](\/[A-Za-z0-9_\-./]+\.(?:svg|png|jpg|jpeg|webp|gif|json|ico))["'`]/g;
const relativo = (p) => path.relative(raiz, p).split(path.sep).join("/");

for (const archivo of recorrer(src)) {
  const texto = fs.readFileSync(archivo, "utf8");
  const lineaDe = (idx) => texto.slice(0, idx).split("\n").length;

  for (const m of texto.matchAll(reImport)) {
    let spec = (m[1] || m[2] || "").split("?")[0];
    let base;
    if (spec.startsWith("./") || spec.startsWith("../")) base = path.resolve(path.dirname(archivo), spec);
    else if (spec.startsWith("@/")) base = path.join(src, spec.slice(2));
    else continue; // paquetes de npm
    const lista = candidatos(base);
    const exacto = lista.find((c) => resolverExacto(c).ok);
    if (exacto) continue;
    const casiIgual = lista.map((c) => resolverExacto(c).real).find(Boolean);
    problemas.push({
      tipo: casiIgual ? "MAYÚSCULAS" : "NO EXISTE",
      donde: `${relativo(archivo)}:${lineaDe(m.index)}`,
      importa: spec,
      real: casiIgual ? relativo(casiIgual) : null,
    });
  }

  // Archivos de public/ citados como "/archivo.svg" en el código
  for (const m of texto.matchAll(rePublic)) {
    const abs = path.join(publico, m[1].slice(1));
    if (resolverExacto(abs, publico).ok) continue;
    const r = resolverExacto(abs, publico);
    problemas.push({
      tipo: r.real ? "MAYÚSCULAS" : "NO EXISTE en public/",
      donde: `${relativo(archivo)}:${lineaDe(m.index)}`,
      importa: m[1],
      real: r.real ? relativo(r.real) : null,
    });
  }
}

if (problemas.length === 0) {
  console.log("OK: todas las importaciones coinciden exactamente con los nombres de archivo.");
  process.exit(0);
}
console.log(`Se encontraron ${problemas.length} problema(s):\n`);
for (const p of problemas) {
  console.log(`  [${p.tipo}] ${p.donde}`);
  console.log(`      importa:  ${p.importa}`);
  if (p.real) console.log(`      el archivo real se llama:  ${p.real}   ← corrige la importación (o el nombre del archivo)`);
  console.log("");
}
console.log("Nota: 'NO EXISTE' puede ser un falso positivo si el alias o la ruta se define fuera de src/ (revísalo a mano).");
process.exit(1);
