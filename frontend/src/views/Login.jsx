import React, { useState } from "react";
import LogoPrincipal from "../assets/logos/LogoPrincipal.svg";
import Next from "../assets/botones/next.svg";
import LogoPrincipalBlanco from "../assets/logos/LogoPrincipalBlanco.png";
import { useNavigate } from "react-router-dom";
import fetchApi from "../shared/services/apiNew"; // Usamos tu wrapper

const inputClass =
  "block px-6 py-3 text-base text-black bg-white border border-gray-200 rounded-[19px] appearance-none placeholder:text-gray-400 focus:border-primary focus:outline-hidden focus:ring-primary w-[300px]";

// Convierte lo que responda el servidor en un mensaje entendible
function mensajeDeError(response, porDefecto) {
  const detalle = response?.detail || response?.message || "";
  if (/throttl|too many/i.test(detalle)) {
    return "Demasiados intentos. Espera un momento e inténtalo de nuevo.";
  }
  return detalle || porDefecto;
}

function Login() {
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  // Paso 2 (verificación en dos pasos)
  const [mfaToken, setMfaToken] = useState(null);
  const [code, setCode] = useState("");
  const navigate = useNavigate();

  // Guarda la sesión y entra al sistema
  const terminarLogin = (response) => {
    localStorage.setItem("token", response.access);
    // Si tu vista en Django envía datos de usuario, los guardamos también
    if (response.user) {
      localStorage.setItem("user", JSON.stringify(response.user));
    }
    // Si la política exige MFA y aún no lo tiene, se le lleva a configurarlo
    navigate(response.mfa_setup_required ? "/seguridad" : "/");
  };

  const volverAlInicio = (mensaje = null) => {
    setMfaToken(null);
    setCode("");
    setPassword("");
    setError(mensaje);
  };

  // Paso 1: usuario y contraseña
  const handleLogin = async (e) => {
    e.preventDefault();

    if (!user || !password) {
      setError("Todos los campos son obligatorios.");
      return;
    }

    setError(null);
    setLoading(true);

    try {
      // Django requiere los nombres "username" y "password"
      const response = await fetchApi("login/", {
        method: "POST",
        body: JSON.stringify({
          username: user,
          password: password,
        }),
      });

      if (response.mfa_required && response.mfa_token) {
        // La contraseña ya no se necesita: se borra de la memoria
        setMfaToken(response.mfa_token);
        setPassword("");
        setCode("");
      } else if (response.access) {
        terminarLogin(response);
      } else {
        // SimpleJWT suele devolver el mensaje de error en 'detail'
        setError(mensajeDeError(response, "Credenciales incorrectas."));
      }
    } catch (error) {
      console.error("Error al iniciar sesión:", error);
      setError("Hubo un problema al intentar iniciar sesión.");
    } finally {
      setLoading(false);
    }
  };

  // Paso 2: código de la app de autenticación (o código de respaldo)
  const handleMfa = async (e) => {
    e.preventDefault();

    if (!code.trim()) {
      setError("Escribe el código.");
      return;
    }

    setError(null);
    setLoading(true);

    try {
      const response = await fetchApi("login/mfa/", {
        method: "POST",
        body: JSON.stringify({ mfa_token: mfaToken, code: code.trim() }),
      });

      if (response.access) {
        terminarLogin(response);
      } else {
        const mensaje = mensajeDeError(response, "Código incorrecto.");
        if (/venci/i.test(mensaje)) {
          // El paso intermedio dura 5 minutos: hay que volver a empezar
          volverAlInicio(mensaje);
        } else {
          setError(mensaje);
          setCode("");
        }
      }
    } catch (error) {
      console.error("Error en la verificación:", error);
      setError("Hubo un problema al verificar el código.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="flex flex-col items-center justify-center min-h-screen bg-contain"
      style={{
        backgroundImage: `url(${LogoPrincipalBlanco})`,
        backgroundRepeat: "no-repeat",
      }}
    >
      <img src={LogoPrincipal} alt="Logo Principal" className="w-[440px]" />
      <p className="text-primary font-bold text-2xl sm:text-xl md:text-3xl lg:text-4xl">
        {mfaToken ? "Verificación en dos pasos" : "Iniciar sesión"}
      </p>

      {!mfaToken ? (
        <form
          onSubmit={handleLogin}
          className="p-5 space-y-3 flex flex-col justify-center items-center w-full"
        >
          {error && (
            <p role="alert" className="text-red-700 text-sm">
              {error}
            </p>
          )}
          <div>
            <label htmlFor="login-usuario" className="block p-1 text-primary font-semibold">
              Usuario
            </label>
            <input
              id="login-usuario"
              className={inputClass}
              placeholder="Ingrese su usuario"
              type="text"
              autoComplete="username"
              value={user}
              onChange={(e) => setUser(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="login-password" className="block p-1 text-primary font-semibold">
              Contraseña
            </label>
            <input
              id="login-password"
              className={inputClass}
              placeholder="•••••••••"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            aria-label="Iniciar sesión"
            className="hover:opacity-60 cursor-pointer"
          >
            {loading ? "Cargando..." : <img src={Next} alt="" className="w-[47px]" />}
          </button>
        </form>
      ) : (
        <form
          onSubmit={handleMfa}
          className="p-5 space-y-3 flex flex-col justify-center items-center w-full"
        >
          <p className="max-w-[300px] text-center text-sm text-gray-700">
            Escribe el código de 6 dígitos que muestra tu app de autenticación.
          </p>
          {error && (
            <p role="alert" className="text-red-700 text-sm">
              {error}
            </p>
          )}
          <div>
            <label htmlFor="login-codigo" className="block p-1 text-primary font-semibold">
              Código
            </label>
            <input
              id="login-codigo"
              className={`${inputClass} text-center tracking-widest`}
              placeholder="000000"
              type="text"
              autoFocus
              autoComplete="one-time-code"
              maxLength={16}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </div>
          <p className="max-w-[300px] text-center text-[13px] text-gray-600">
            ¿Sin acceso a tu celular? Escribe uno de tus códigos de respaldo.
          </p>
          <button
            type="submit"
            disabled={loading}
            aria-label="Verificar código"
            className="hover:opacity-60 cursor-pointer"
          >
            {loading ? "Verificando..." : <img src={Next} alt="" className="w-[47px]" />}
          </button>
          <button
            type="button"
            onClick={() => volverAlInicio()}
            className="text-sm font-medium text-gray-700 underline hover:text-gray-900"
          >
            Usar otra cuenta
          </button>
        </form>
      )}
    </div>
  );
}

export default Login;