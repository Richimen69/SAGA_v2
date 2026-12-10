import API_CONFIG from '@/shared/config/apiConfig';

const REFRESH_ENDPOINT = 'login/refresh/';

// Las rutas de login no llevan token, y un 401 ahí significa "datos incorrectos"
const esRutaDeLogin = (endpoint) => endpoint.replace(/^\/+/, '').startsWith('login');

const mensajeLogin401 = (endpoint) =>
  endpoint.includes('mfa')
    ? 'La verificación expiró. Inicia sesión de nuevo.'
    : 'Usuario o contraseña incorrectos';

const cerrarSesion = () => {
  localStorage.removeItem('token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user');
  window.location.href = '/login';
};

// Una sola renovación a la vez: el refresh rota y solo sirve una vez,
// así que las peticiones que fallan juntas comparten el mismo intento.
let renovacionEnCurso = null;

// Devuelve el token nuevo, null si el refresh fue rechazado, o false si no hubo conexión
const renovarToken = (tokenUsado) => {
  // Otra pestaña ya renovó mientras tanto: usa el token nuevo
  const actual = localStorage.getItem('token');
  if (actual && actual !== tokenUsado) return Promise.resolve(actual);

  const refresh = localStorage.getItem('refresh_token');
  if (!refresh) return Promise.resolve(null);

  if (!renovacionEnCurso) {
    renovacionEnCurso = fetch(`${API_CONFIG.BASE_URL}/${REFRESH_ENDPOINT}`, {
      method: 'POST',
      headers: API_CONFIG.DEFAULT_HEADERS,
      body: JSON.stringify({ refresh }),
      credentials: 'omit',
    })
      .then(async (res) => {
        if (!res.ok) return null;
        const data = await res.json();
        if (!data.access) return null;
        localStorage.setItem('token', data.access);
        if (data.refresh) localStorage.setItem('refresh_token', data.refresh);
        return data.access;
      })
      .catch(() => false)
      .finally(() => { renovacionEnCurso = null; });
  }
  return renovacionEnCurso;
};

const fetchApi = async (endpoint, options = {}, reintento = false) => {
  const url = `${API_CONFIG.BASE_URL}/${endpoint}`;
  const esLogin = esRutaDeLogin(endpoint);

  const headers = {
    ...API_CONFIG.DEFAULT_HEADERS,
    ...options.headers,
  };

  const token = localStorage.getItem('token');
  if (token && !esLogin) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  if (options.body instanceof FormData) {
    delete headers['Content-Type'];
  }

  const config = {
    ...options,
    headers,
    credentials: 'omit',
  };

  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), API_CONFIG.TIMEOUT);

    const response = await fetch(url, {
      ...config,
      signal: controller.signal,
    });

    clearTimeout(timeoutId);

    if (response.status === 401) {
      // En el login, un 401 son datos incorrectos: se avisa, sin recargar la página
      if (esLogin) {
        return { success: false, status: 401, message: mensajeLogin401(endpoint), errors: {} };
      }
      // Token vencido: se intenta renovar una vez y se repite la petición
      if (!reintento) {
        const nuevo = await renovarToken(token);
        if (nuevo) return fetchApi(endpoint, options, true);
        if (nuevo === false) {
          return { success: false, message: 'No se pudo contactar al servidor', errors: {} };
        }
      }
      cerrarSesion();
      return { success: false, message: 'Sesión expirada' };
    }

    if (response.status === 204) {
      return { success: true, message: 'Operación exitosa', data: null };
    }

    let data;
    try {
      data = await response.json();
    } catch {
      data = { success: false, message: 'La respuesta del servidor no es válida', errors: {} };
    }

    // Al iniciar sesión (con o sin MFA) se guarda el refresh
    if (esLogin && data && data.refresh) {
      localStorage.setItem('refresh_token', data.refresh);
    }
    return data;

  } catch (error) {
    if (error.name === 'AbortError') {
      return { success: false, message: 'La solicitud ha excedido el tiempo de espera', errors: {} };
    }
    return { success: false, message: error.message || 'Error de conexión', errors: {} };
  }
};

export default fetchApi;