import React, { useState } from "react";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";
import { useUsuario } from "../hooks";
import {
  completarCompromiso,
  updateTramite,
} from "@/features/bitacora/services/tramites.service";

// Estatus al que pasa el trámite cuando ya no quedan compromisos pendientes
// (el mismo 18 que usaba CancelarComp).
const ESTATUS_SIN_COMPROMISOS = 18;

// Fecha de hoy yyyy-mm-dd en hora local (no UTC)
const hoy = () => {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 10);
};

/**
 * Formulario para completar un compromiso.
 * - compromisoId: id del compromiso a completar
 * - tramite: objeto del trámite (necesita `id` y `fecha`)
 * - otrosPendientes: cuántos OTROS compromisos pendientes tiene el trámite.
 *   Si es 0 se actualiza el estatus del trámite; si es > 0 el estatus no cambia.
 * - onSuccess / onCancel: callbacks
 */
export default function CompletarCompromisoForm({
  compromisoId,
  tramite,
  otrosPendientes = 0,
  onSuccess,
  onCancel,
  className = "",
}) {
  const usuario = useUsuario();
  const [notas, setNotas] = useState("");
  const [fecha, setFecha] = useState(hoy);
  const [errorFecha, setErrorFecha] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (loading) return;
    if (!fecha) {
      setErrorFecha("Selecciona la fecha.");
      return;
    }
    setLoading(true);

    try {
      // Mismo payload que antes: `completado_por` guarda las notas de cierre
      const result = await completarCompromiso(
        { completado_por: notas.trim(), fecha_completado: fecha },
        compromisoId,
      );
      if (result?.error) throw new Error(result.error);

      // Solo se cambia el estatus si era el último compromiso pendiente
      if (otrosPendientes === 0) {
        const tramiteResult = await updateTramite(
          {
            estatus: ESTATUS_SIN_COMPROMISOS,
            fecha: tramite.fecha,
            creado_por: usuario?.username,
          },
          tramite.id,
        );
        if (!tramiteResult) {
          throw new Error(
            "El compromiso se completó, pero no se pudo actualizar el estatus del trámite.",
          );
        }
      }

      toast.success("Compromiso completado.");
      onSuccess?.();
    } catch (error) {
      console.error("Error al completar el compromiso:", error);
      toast.error(
        error?.message || "Hubo un problema al guardar el compromiso.",
      );
    } finally {
      setLoading(false);
    }
  };

  const idNotas = `notas-${compromisoId}`;
  const idFecha = `fecha-${compromisoId}`;

  return (
    <form onSubmit={handleSubmit} noValidate className={`space-y-4 ${className}`}>
      <div className="space-y-1.5">
        <label htmlFor={idNotas} className="block text-sm font-semibold text-gray-800">
          Notas de cierre <span className="font-normal text-gray-600">(opcional)</span>
        </label>
        <textarea
          id={idNotas}
          autoFocus
          data-autofocus
          rows={3}
          value={notas}
          disabled={loading}
          onChange={(e) => setNotas(e.target.value)}
          placeholder="Describe cómo se cumplió el compromiso..."
          className="w-full resize-none rounded-[10px] border border-gray-300 bg-white px-3 py-2.5 text-sm text-gray-900 placeholder:text-gray-500 focus:outline-none focus:ring-2 focus:ring-[#003f4f] disabled:bg-gray-100"
        />
      </div>

      <div className="space-y-1.5">
        <label htmlFor={idFecha} className="block text-sm font-semibold text-gray-800">
          Fecha en que se completó
        </label>
        <input
          id={idFecha}
          type="date"
          value={fecha}
          disabled={loading}
          aria-invalid={!!errorFecha}
          onChange={(e) => {
            setFecha(e.target.value);
            setErrorFecha("");
          }}
          className={`h-11 w-full rounded-[10px] border bg-white px-3 text-sm text-gray-900 focus:outline-none focus:ring-2 focus:ring-[#003f4f] disabled:bg-gray-100 sm:w-56 ${
            errorFecha ? "border-red-700" : "border-gray-300"
          }`}
        />
        {errorFecha && (
          <p role="alert" className="text-[13px] font-medium text-red-700">
            {errorFecha}
          </p>
        )}
      </div>

      <p className="rounded-lg bg-gray-50 px-3 py-2 text-[13px] text-gray-700">
        {otrosPendientes === 0
          ? "Es el último compromiso pendiente: el trámite cambiará de estatus."
          : `Quedan ${otrosPendientes} compromiso${otrosPendientes === 1 ? "" : "s"} pendiente${otrosPendientes === 1 ? "" : "s"}: el estatus del trámite no cambia.`}
      </p>

      <div className="flex flex-wrap justify-end gap-3">
        {onCancel && (
          <button
            type="button"
            onClick={onCancel}
            disabled={loading}
            className="h-11 rounded-[10px] border border-gray-300 bg-white px-5 text-sm font-semibold text-gray-900 transition-colors hover:bg-gray-100 focus:outline-none focus:ring-2 focus:ring-[#003f4f] disabled:opacity-50"
          >
            Cancelar
          </button>
        )}
        <button
          type="submit"
          disabled={loading}
          className="flex h-11 items-center justify-center gap-2 rounded-[10px] bg-[#003f4f] px-5 text-sm font-semibold text-white transition-colors hover:bg-[#002b36] focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-[#003f4f] disabled:opacity-70"
        >
          {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
          {loading ? "Guardando..." : "Completar compromiso"}
        </button>
      </div>
    </form>
  );
}