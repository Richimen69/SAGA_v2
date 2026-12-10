// features/rppTramites/services/rppTramites.service.js
// Base de fetchApi = .../api  →  aquí todo cuelga de "rpp/".
import fetchApi from "@/shared/services/apiNew";

const BASE = "rpp";
const json = (method, data) => ({ method, body: JSON.stringify(data) });

/** DRF puede responder con arreglo o con paginación {results}; normaliza a arreglo. */
export const lista = (d) => (Array.isArray(d) ? d : d?.results ?? []);

/** Extrae un mensaje legible de lo que lance fetchApi (varía según su implementación). */
export const mensajeError = (err, porDefecto = "Ocurrió un error") => {
  const d = err?.data ?? err?.response?.data ?? err?.body ?? null;
  if (d) {
    if (typeof d === "string") return d;
    if (d.detail) return d.detail;
    const partes = Object.entries(d).map(([k, v]) => `${k}: ${[].concat(v).join(" ")}`);
    if (partes.length) return partes.join(" · ");
  }
  return err?.message || porDefecto;
};

const qs = (obj = {}) => {
  const p = new URLSearchParams();
  Object.entries(obj).forEach(([k, v]) => v !== "" && v != null && p.append(k, v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

// ---------- Trámites ----------
export const getTramitesRpp = (filtros = {}) => fetchApi(`${BASE}/tramites/${qs(filtros)}`);
export const getTramiteRpp = (id) => fetchApi(`${BASE}/tramites/${id}/`);
export const crearTramiteRpp = (formData) =>
  fetchApi(`${BASE}/tramites/`, { method: "POST", body: formData });
export const cotizarRpp = (params) => fetchApi(`${BASE}/tramites/cotizar/${qs(params)}`);
// bruto, IVA, retenciones y neto de varios trámites como UNA factura
export const getTotalesRpp = (ids) => fetchApi(`${BASE}/tramites/totales/?ids=${ids.join(",")}`);
export const getResumenRpp = (filtros = {}) => fetchApi(`${BASE}/tramites/resumen/${qs(filtros)}`);

// ---------- Lotes (envío de varios trámites en un solo correo) ----------
// FormData: tramites (repetido), certificado_<id> por trámite y, si no es local, factura_pdf + factura_xml.
export const enviarLoteRpp = (formData) =>
  fetchApi(`${BASE}/lotes/enviar/`, { method: "POST", body: formData });
export const getLoteRpp = (id) => fetchApi(`${BASE}/lotes/${id}/`);
export const subirComprobanteLoteRpp = (id, formData) =>
  fetchApi(`${BASE}/lotes/${id}/subir-comprobante/`, { method: "POST", body: formData });
export const reenviarCorreoLoteRpp = (id) =>
  fetchApi(`${BASE}/lotes/${id}/reenviar-correo/`, { method: "POST" });
export const cancelarLoteRpp = (id) => fetchApi(`${BASE}/lotes/${id}/cancelar/`, { method: "POST" });

// ---------- Catálogos ----------
// Parámetros de la fórmula de honorarios (IVA, retención de ISR, retención de IVA). Fracciones: 0.16 = 16 %.
export const getParametrosFiscalesRpp = () => fetchApi(`${BASE}/parametros-fiscales/`);
export const saveParametrosFiscalesRpp = (data) => fetchApi(`${BASE}/parametros-fiscales/`, json("PUT", data));

// Remitente, Reply-To, BCC y firma HTML de todos los correos del RPP
export const getConfiguracionCorreoRpp = () => fetchApi(`${BASE}/configuracion-correo/`);
export const saveConfiguracionCorreoRpp = (data) => fetchApi(`${BASE}/configuracion-correo/`, json("PUT", data));

export const getAfianzadorasRpp = () => fetchApi(`${BASE}/afianzadoras/`);
export const saveAfianzadoraRpp = (data, id) =>
  fetchApi(id ? `${BASE}/afianzadoras/${id}/` : `${BASE}/afianzadoras/`, json(id ? "PUT" : "POST", data));
export const deleteAfianzadoraRpp = (id) => fetchApi(`${BASE}/afianzadoras/${id}/`, { method: "DELETE" });

export const crearOficinaRpp = (data) => fetchApi(`${BASE}/oficinas/`, json("POST", data));
export const deleteOficinaRpp = (id) => fetchApi(`${BASE}/oficinas/${id}/`, { method: "DELETE" });

export const getTiposTramiteRpp = () => fetchApi(`${BASE}/tipos-tramite/`);
export const saveTipoTramiteRpp = (data, id) =>
  fetchApi(id ? `${BASE}/tipos-tramite/${id}/` : `${BASE}/tipos-tramite/`, json(id ? "PUT" : "POST", data));
export const deleteTipoTramiteRpp = (id) => fetchApi(`${BASE}/tipos-tramite/${id}/`, { method: "DELETE" });

export const saveTiempoEntregaRpp = (data, id) =>
  fetchApi(id ? `${BASE}/tiempos-entrega/${id}/` : `${BASE}/tiempos-entrega/`, json(id ? "PUT" : "POST", data));
export const deleteTiempoEntregaRpp = (id) => fetchApi(`${BASE}/tiempos-entrega/${id}/`, { method: "DELETE" });

export const getEstadosRpp = () => fetchApi(`${BASE}/estados/`);
export const saveEstadoRpp = (data, id) =>
  fetchApi(id ? `${BASE}/estados/${id}/` : `${BASE}/estados/`, json(id ? "PUT" : "POST", data));
export const deleteEstadoRpp = (id) => fetchApi(`${BASE}/estados/${id}/`, { method: "DELETE" });

export const crearMunicipioRpp = (data) => fetchApi(`${BASE}/municipios/`, json("POST", data));
export const deleteMunicipioRpp = (id) => fetchApi(`${BASE}/municipios/${id}/`, { method: "DELETE" });
export const cargaMasivaMunicipiosRpp = (estado, nombres) =>
  fetchApi(`${BASE}/municipios/carga-masiva/`, json("POST", { estado, nombres }));

export const saveCostoMunicipioRpp = (data, id) =>
  fetchApi(id ? `${BASE}/costos-municipio/${id}/` : `${BASE}/costos-municipio/`, json(id ? "PUT" : "POST", data));
export const deleteCostoMunicipioRpp = (id) => fetchApi(`${BASE}/costos-municipio/${id}/`, { method: "DELETE" });
