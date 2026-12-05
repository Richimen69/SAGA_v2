import React, { useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { Check, Copy, Download, Loader2, ShieldAlert, ShieldCheck } from "lucide-react";
import fetchApi from "@/shared/services/apiNew";

const btnPrimary =
  "flex h-11 items-center justify-center gap-2 whitespace-nowrap rounded-[10px] bg-[#003f4f] px-5 text-sm font-semibold text-white transition-colors hover:bg-[#002b36] focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-[#003f4f] disabled:cursor-not-allowed disabled:opacity-50";
const btnOutline =
  "flex h-11 items-center justify-center gap-2 whitespace-nowrap rounded-[10px] border border-gray-300 bg-white px-4 text-sm font-semibold text-gray-900 transition-colors hover:bg-gray-100 focus:outline-none focus:ring-2 focus:ring-[#003f4f]";

// "ABCDEFGHIJKLMNOP" -> "ABCD EFGH IJKL MNOP" (más fácil de teclear)
const agruparClave = (s = "") => s.replace(/(.{4})/g, "$1 ").trim();

// Pantalla "Seguridad": activar la verificación en dos pasos (TOTP) con QR.
export default function Seguridad() {
  const [estado, setEstado] = useState("cargando"); // cargando | listo | error
  const [status, setStatus] = useState({ mfa_enabled: false, mfa_setup_required: false });
  const [paso, setPaso] = useState("inicio"); // inicio | escanear | respaldo
  const [setup, setSetup] = useState(null); // { otpauth_url, secret }
  const [code, setCode] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [backup, setBackup] = useState([]);
  const [guardado, setGuardado] = useState(false);
  const [copiado, setCopiado] = useState(false);

  const cargar = async () => {
    setEstado("cargando");
    try {
      const r = await fetchApi("mfa/configurar/");
      setStatus({
        mfa_enabled: !!r?.mfa_enabled,
        mfa_setup_required: !!r?.mfa_setup_required,
      });
      setEstado("listo");
    } catch (e) {
      console.error("Error al consultar el estado de MFA:", e);
      setEstado("error");
    }
  };

  useEffect(() => {
    cargar();
  }, []);

  const iniciarActivacion = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await fetchApi("mfa/configurar/", { method: "POST", body: JSON.stringify({}) });
      if (r?.otpauth_url) {
        setSetup(r);
        setCode("");
        setPaso("escanear");
      } else {
        setError(r?.detail || "No se pudo iniciar la activación.");
      }
    } catch (e) {
      console.error(e);
      setError("No se pudo iniciar la activación.");
    } finally {
      setBusy(false);
    }
  };

  const confirmar = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await fetchApi("mfa/confirmar/", {
        method: "POST",
        body: JSON.stringify({ code }),
      });
      if (r?.backup_codes) {
        setBackup(r.backup_codes);
        setGuardado(false);
        setStatus((s) => ({ ...s, mfa_enabled: true, mfa_setup_required: false }));
        setSetup(null); // el secreto ya no se muestra
        setPaso("respaldo");
      } else {
        setError(r?.detail || "Código incorrecto.");
        setCode("");
      }
    } catch (err) {
      console.error(err);
      setError("No se pudo confirmar el código.");
    } finally {
      setBusy(false);
    }
  };

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(backup.join("\n"));
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2000);
    } catch (e) {
      setError("No se pudo copiar. Selecciónalos y cópialos a mano.");
    }
  };

  const descargar = () => {
    const texto = [
      "SAGA - Códigos de respaldo",
      "Cada código sirve una sola vez. Guárdalos en un lugar seguro.",
      "",
      ...backup,
    ].join("\n");
    const url = URL.createObjectURL(new Blob([texto], { type: "text/plain" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "saga-codigos-respaldo.txt";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="p-4 md:p-8">
      <div className="mx-auto max-w-2xl space-y-5">
        <h1 className="text-3xl font-bold tracking-tight text-gray-900">Seguridad de la cuenta</h1>

        {estado === "cargando" && (
          <p className="flex items-center gap-2 text-sm text-gray-700">
            <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
            Cargando...
          </p>
        )}

        {estado === "error" && (
          <div role="alert" className="space-y-3 rounded-2xl border border-red-200 bg-red-50 p-5">
            <p className="text-sm font-medium text-red-800">No se pudo cargar la información de seguridad.</p>
            <button type="button" onClick={cargar} className={btnOutline}>
              Reintentar
            </button>
          </div>
        )}

        {estado === "listo" && (
          <>
            {status.mfa_setup_required && !status.mfa_enabled && (
              <div role="alert" className="flex gap-3 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
                <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                <p>
                  <span className="font-semibold">Tu cuenta requiere verificación en dos pasos.</span>{" "}
                  Actívala ahora para seguir usando el sistema con normalidad.
                </p>
              </div>
            )}

            {error && (
              <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm font-medium text-red-800">
                {error}
              </p>
            )}

            {/* Estado: activada */}
            {status.mfa_enabled && paso === "inicio" && (
              <section className="space-y-2 rounded-2xl border border-emerald-200 bg-emerald-50 p-5">
                <h2 className="flex items-center gap-2 text-lg font-bold text-emerald-900">
                  <ShieldCheck className="h-6 w-6" aria-hidden="true" />
                  Verificación en dos pasos activada
                </h2>
                <p className="text-sm text-emerald-900">
                  Al iniciar sesión se te pedirá el código de tu app de autenticación. Si pierdes tu celular y tus
                  códigos de respaldo, pide a un administrador que la restablezca.
                </p>
              </section>
            )}

            {/* Estado: sin activar */}
            {!status.mfa_enabled && paso === "inicio" && (
              <section className="space-y-4 rounded-2xl border border-gray-200 bg-white p-5">
                <h2 className="text-lg font-bold text-gray-900">Verificación en dos pasos</h2>
                <p className="text-sm text-gray-700">
                  Agrega una capa extra de seguridad: además de tu contraseña, se pedirá un código que cambia cada
                  30 segundos en tu celular. Necesitas una app como Google Authenticator o Microsoft Authenticator.
                </p>
                <button type="button" onClick={iniciarActivacion} disabled={busy} className={btnPrimary}>
                  {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                  Activar verificación en dos pasos
                </button>
              </section>
            )}

            {/* Paso: escanear el QR y confirmar */}
            {paso === "escanear" && setup && (
              <section className="space-y-5 rounded-2xl border border-gray-200 bg-white p-5">
                <h2 className="text-lg font-bold text-gray-900">1. Escanea el código QR</h2>
                <p className="text-sm text-gray-700">
                  Abre tu app de autenticación, elige agregar una cuenta y escanea este código.
                </p>
                <div className="flex justify-center rounded-xl bg-white p-3 ring-1 ring-gray-200" data-testid="qr">
                  <QRCodeSVG value={setup.otpauth_url} size={192} level="M" title="Código QR para activar la verificación en dos pasos" />
                </div>
                <div className="space-y-1 text-sm text-gray-700">
                  <p>¿No puedes escanearlo? Escribe esta clave en tu app:</p>
                  <p className="select-all rounded-lg bg-gray-50 px-3 py-2 font-mono text-base font-semibold tracking-wider text-gray-900">
                    {agruparClave(setup.secret)}
                  </p>
                </div>

                <form onSubmit={confirmar} className="space-y-3">
                  <h2 className="text-lg font-bold text-gray-900">2. Escribe el código de 6 dígitos</h2>
                  <div className="space-y-1.5">
                    <label htmlFor="mfa-codigo" className="block text-sm font-semibold text-gray-800">
                      Código de tu app
                    </label>
                    <input
                      id="mfa-codigo"
                      type="text"
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      autoFocus
                      maxLength={6}
                      placeholder="000000"
                      value={code}
                      onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                      className="h-11 w-44 rounded-[10px] border border-gray-300 bg-white px-3 text-center font-mono text-lg tracking-widest text-gray-900 focus:outline-none focus:ring-2 focus:ring-[#003f4f]"
                    />
                  </div>
                  <div className="flex flex-wrap gap-3">
                    <button type="submit" disabled={busy || code.length !== 6} className={btnPrimary}>
                      {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
                      Confirmar y activar
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setPaso("inicio");
                        setSetup(null);
                        setError(null);
                      }}
                      disabled={busy}
                      className={btnOutline}
                    >
                      Cancelar
                    </button>
                  </div>
                </form>
              </section>
            )}

            {/* Paso: códigos de respaldo */}
            {paso === "respaldo" && (
              <section className="space-y-4 rounded-2xl border border-gray-200 bg-white p-5">
                <h2 className="flex items-center gap-2 text-lg font-bold text-emerald-900">
                  <ShieldCheck className="h-6 w-6" aria-hidden="true" />
                  ¡Verificación activada!
                </h2>
                <div className="space-y-1 text-sm text-gray-700">
                  <p className="font-semibold text-gray-900">Guarda tus códigos de respaldo.</p>
                  <p>
                    Si pierdes tu celular, cada uno de estos códigos te permite entrar una sola vez. Se muestran
                    únicamente ahora.
                  </p>
                </div>
                <ul className="grid grid-cols-2 gap-2 sm:grid-cols-5" aria-label="Códigos de respaldo">
                  {backup.map((c) => (
                    <li key={c} className="rounded-lg bg-gray-50 px-3 py-2 text-center font-mono text-sm font-semibold tracking-wider text-gray-900">
                      {c}
                    </li>
                  ))}
                </ul>
                <div className="flex flex-wrap gap-3">
                  <button type="button" onClick={copiar} className={btnOutline}>
                    {copiado ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />}
                    {copiado ? "Copiados" : "Copiar"}
                  </button>
                  <button type="button" onClick={descargar} className={btnOutline}>
                    <Download size={16} aria-hidden="true" />
                    Descargar .txt
                  </button>
                </div>
                <label className="flex cursor-pointer items-start gap-2.5 text-sm font-medium text-gray-900">
                  <input
                    type="checkbox"
                    checked={guardado}
                    onChange={(e) => setGuardado(e.target.checked)}
                    className="mt-0.5 h-5 w-5 shrink-0 cursor-pointer rounded accent-[#003f4f]"
                  />
                  Ya guardé mis códigos en un lugar seguro
                </label>
                <button
                  type="button"
                  disabled={!guardado}
                  onClick={() => {
                    setBackup([]);
                    setPaso("inicio");
                  }}
                  className={btnPrimary}
                >
                  Listo
                </button>
              </section>
            )}
          </>
        )}
      </div>
    </div>
  );
}