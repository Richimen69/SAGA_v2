import React, { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { format, parseISO } from "date-fns";
import { es } from "date-fns/locale";
import { CheckCircle2, Loader2, TriangleAlert } from "lucide-react";
import LogoPrincipal from "@/assets/logos/LogoPrincipal.svg";
import TipoCompromisoChip from "../components/TipoCompromisoChip";
import {
  obtenerAceptacion,
  aceptarCompromiso,
} from "../services/aceptacion.service";

const fmtFecha = (f) => {
  if (!f) return "—";
  try {
    return format(parseISO(f), "dd 'de' MMMM 'de' yyyy", { locale: es });
  } catch (e) {
    return f;
  }
};

const fmtFechaHora = (f) => {
  if (!f) return "";
  try {
    return format(parseISO(f), "dd/MM/yyyy HH:mm", { locale: es });
  } catch (e) {
    return f;
  }
};

function Fila({ etiqueta, children }) {
  return (
    <div className="grid gap-0.5 sm:grid-cols-[150px_1fr] sm:gap-4">
      <dt className="text-sm font-semibold text-gray-600">{etiqueta}</dt>
      <dd className="text-sm text-gray-900">{children}</dd>
    </div>
  );
}

// Página PÚBLICA (fuera del layout y sin login): /aceptar-compromiso/:token
export default function AceptarCompromiso() {
  const { token } = useParams();
  // "cargando" | "listo" | "aceptado" | "invalido" | "error"
  const [estado, setEstado] = useState("cargando");
  const [datos, setDatos] = useState(null);
  const [enviando, setEnviando] = useState(false);
  const [errorAccion, setErrorAccion] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      try {
        const d = await obtenerAceptacion(token, controller.signal);
        setDatos(d);
        setEstado(d.aceptacion_estado === "ACEPTADO" ? "aceptado" : "listo");
      } catch (e) {
        if (e.name === "AbortError") return;
        setEstado(e.status === 404 || e.status === 410 ? "invalido" : "error");
      }
    })();
    return () => controller.abort();
  }, [token]);

  const aceptar = async () => {
    if (enviando) return;
    setEnviando(true);
    setErrorAccion("");
    try {
      const d = await aceptarCompromiso(token);
      setDatos((prev) => ({ ...prev, ...d }));
      setEstado("aceptado");
    } catch (e) {
      setErrorAccion(
        e.status === 404 || e.status === 410
          ? "Este enlace ya no es válido."
          : "No pudimos registrar tu aceptación. Intenta de nuevo en un momento.",
      );
    } finally {
      setEnviando(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#f4f6f8] p-4">
      <div className="w-full max-w-xl space-y-6 rounded-2xl border border-gray-200 bg-white p-6 shadow-sm sm:p-8">
        <img src={LogoPrincipal} alt="Bilse Consultores" className="h-10 w-auto" />

        <div aria-live="polite">
          {estado === "cargando" && (
            <p className="flex items-center gap-2 text-gray-700">
              <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
              Cargando...
            </p>
          )}

          {(estado === "invalido" || estado === "error") && (
            <div className="space-y-2">
              <h1 className="flex items-center gap-2 text-xl font-bold text-gray-900">
                <TriangleAlert className="h-6 w-6 text-amber-700" aria-hidden="true" />
                {estado === "invalido"
                  ? "Este enlace no es válido"
                  : "No pudimos cargar el compromiso"}
              </h1>
              <p className="text-sm text-gray-700">
                {estado === "invalido"
                  ? "Puede que haya vencido o que ya no esté disponible. Comunícate con tu asesor para que te envíe uno nuevo."
                  : "Intenta abrir el enlace de nuevo en unos minutos."}
              </p>
            </div>
          )}

          {(estado === "listo" || estado === "aceptado") && datos && (
            <div className="space-y-6">
              {estado === "aceptado" ? (
                <div className="space-y-1 rounded-xl bg-emerald-50 p-4 ring-1 ring-emerald-200">
                  <h1 className="flex items-center gap-2 text-xl font-bold text-emerald-900">
                    <CheckCircle2 className="h-6 w-6" aria-hidden="true" />
                    Compromiso aceptado
                  </h1>
                  <p className="text-sm text-emerald-900">
                    Quedó registrado
                    {datos.fecha_aceptacion
                      ? ` el ${fmtFechaHora(datos.fecha_aceptacion)}`
                      : ""}
                    . Ya puedes cerrar esta página.
                  </p>
                </div>
              ) : (
                <div className="space-y-1">
                  <h1 className="text-xl font-bold text-gray-900">
                    Confirmación de compromiso
                  </h1>
                  <p className="text-sm text-gray-700">
                    Revisa los datos y acepta el compromiso si estás de acuerdo.
                  </p>
                </div>
              )}

              <dl className="space-y-3 rounded-xl bg-gray-50 p-4">
                <Fila etiqueta="Folio">{datos.folio}</Fila>
                {datos.cliente_nombre && (
                  <Fila etiqueta="Fiado">{datos.cliente_nombre}</Fila>
                )}
                {datos.tipo_compromiso && (
                  <Fila etiqueta="Tipo">
                    <TipoCompromisoChip tipo={datos.tipo_compromiso} />
                  </Fila>
                )}
                {datos.observaciones && (
                  <Fila etiqueta="Compromiso">
                    <span className="whitespace-pre-wrap">{datos.observaciones}</span>
                  </Fila>
                )}
                <Fila etiqueta="Fecha compromiso">
                  {fmtFecha(datos.fecha_vencimiento)}
                </Fila>
              </dl>

              {estado === "listo" && (
                <div className="space-y-3">
                  <button
                    type="button"
                    onClick={aceptar}
                    disabled={enviando}
                    className="flex h-12 w-full items-center justify-center gap-2 rounded-[10px] bg-[#003f4f] px-5 text-base font-semibold text-white transition-colors hover:bg-[#002b36] focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-[#003f4f] disabled:opacity-70"
                  >
                    {enviando && (
                      <Loader2 className="h-5 w-5 animate-spin" aria-hidden="true" />
                    )}
                    {enviando ? "Registrando..." : "Aceptar compromiso"}
                  </button>
                  {errorAccion && (
                    <p role="alert" className="text-sm font-medium text-red-700">
                      {errorAccion}
                    </p>
                  )}
                  <p className="text-[13px] text-gray-600">
                    Al aceptar, quedará registrada la fecha y hora de tu confirmación.
                  </p>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </main>
  );
}