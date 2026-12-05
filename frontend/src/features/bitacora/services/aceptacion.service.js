// Servicio PÚBLICO: lo usa el cliente desde el enlace de su correo, sin iniciar sesión.
// Por eso usa fetch directo y NO tu fetchApi (que agrega el JWT y puede redirigir a /login).
//
// Usa la MISMA variable del .env que el resto de SAGA:
//   VITE_API_BASE_URL=http://127.0.0.1:8000/api      (ya incluye "/api")
const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");

if (!API_BASE) {
  // Ayuda al desarrollar: sin la variable, la petición saldría al puerto del frontend
  console.error("Falta VITE_API_BASE_URL en el .env (y reiniciar `npm run dev`).");
}

const BASE = `${API_BASE}/compromisos/aceptar`;

async function request(path, options) {
  const res = await fetch(`${BASE}/${encodeURIComponent(path)}/`, options);
  let body = null;
  try {
    body = await res.json();
  } catch (e) {
    // respuesta sin cuerpo
  }
  if (!res.ok) {
    const error = new Error(body?.detail || "Error en la solicitud");
    error.status = res.status;
    throw error;
  }
  return body;
}

// GET: datos mínimos del compromiso para mostrarlos al cliente
export const obtenerAceptacion = (token, signal) =>
  request(token, { signal });

// POST: el cliente acepta. Es POST (no GET) a propósito: algunos antivirus y
// clientes de correo "abren" los enlaces automáticamente y aceptarían solos.
export const aceptarCompromiso = (token) =>
  request(token, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });