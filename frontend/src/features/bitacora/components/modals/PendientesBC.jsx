import React, { useState, useEffect } from "react";
import { toast } from "sonner";
import { ChevronDown, Loader2, Plus, Trash2 } from "lucide-react";
import { estatusTerminados } from "@/shared/utils/Constans";
import { formatToISO } from "@/shared/utils/dateHelpers";
import {
  updateTramite,
  addCompromiso,
  putCompromiso,
  getCompromiso,
} from "../../services/tramites.service";
import { guardarTareaCompletada } from "@/features/bitacora/services/tareas";
import { useUsuario } from "../../hooks";
import ModalShell from "./ModalShell";
import { TIPOS_COMPROMISO } from "../compromisoTipos";

const ESTATUS_COMPROMISO = 16; // "TERMINADO/COMPROMISO"
const CATEGORIAS = ["BC-AFIANZADORA", "CLIENTES-AFIANZADORA", "CLIENTES-BC"];
const TIPO_PAGO = "PAGO"; // en este tipo no se pide categoría
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const nuevoCompromiso = () => ({
  _key: crypto.randomUUID?.() ?? String(Math.random()), // solo para React, no se envía
  id: null,
  categoria: "",
  tipo_compromiso: "",
  nombre_persona: "",
  observaciones: "",
  fecha_vencimiento: "", // yyyy-mm-dd
  completado: false,
  // Aceptación del cliente por correo (opcional)
  solicitar_aceptacion: false, // casilla de este formulario (no viene del servidor)
  email_cliente: "",
  aceptacion_estado: "", // "" | "PENDIENTE" | "ACEPTADO"
  fecha_aceptacion: null,
});

const obtenerFechaActual = () => {
  const hoy = new Date();
  const dia = String(hoy.getDate()).padStart(2, "0");
  const mes = String(hoy.getMonth() + 1).padStart(2, "0");
  return `${dia}/${mes}/${hoy.getFullYear()}`;
};

const inputBase =
  "w-full rounded-[10px] border bg-white px-3 text-sm text-gray-900 placeholder:text-gray-500 focus:outline-none focus:ring-2 focus:ring-[#003f4f] disabled:cursor-not-allowed disabled:bg-gray-100 disabled:text-gray-600";

function Field({ id, label, error, children }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-semibold text-gray-800">
        {label}
      </label>
      {children}
      {error && (
        <p role="alert" className="text-[13px] font-medium text-red-700">
          {error}
        </p>
      )}
    </div>
  );
}

// Sección opcional: pedir al cliente que acepte el compromiso desde su correo
function AceptacionCliente({ c, base, disabled, error, onChange }) {
  if (c.completado) return null;

  if (c.aceptacion_estado === "ACEPTADO") {
    return (
      <p className="rounded-[10px] bg-emerald-50 px-3 py-2.5 text-sm font-medium text-emerald-900 ring-1 ring-emerald-200">
        El cliente aceptó este compromiso
        {c.fecha_aceptacion
          ? ` el ${new Date(c.fecha_aceptacion).toLocaleDateString("es-MX")}`
          : ""}
        .
      </p>
    );
  }

  const reenviar = c.aceptacion_estado === "PENDIENTE";
  return (
    <div className="space-y-3 rounded-[10px] border border-gray-200 bg-gray-50 p-3">
      {reenviar && (
        <p className="text-[13px] font-medium text-amber-900">
          Solicitud enviada a {c.email_cliente || "el cliente"}. Pendiente de
          aceptación.
        </p>
      )}
      <label className="flex cursor-pointer items-start gap-2.5 text-sm font-semibold text-gray-900">
        <input
          type="checkbox"
          checked={c.solicitar_aceptacion}
          disabled={disabled}
          onChange={(ev) => onChange("solicitar_aceptacion", ev.target.checked)}
          className="mt-0.5 h-5 w-5 shrink-0 cursor-pointer rounded accent-[#003f4f]"
        />
        <span>
          {reenviar
            ? "Reenviar la solicitud al cliente"
            : "Enviar al cliente para que lo acepte por correo"}
          <span className="block text-[13px] font-normal text-gray-600">
            Opcional. El cliente recibirá un enlace para aceptar el compromiso.
          </span>
        </span>
      </label>
      {c.solicitar_aceptacion && (
        <Field id={`mail-${base}`} label="Correo del cliente" error={error}>
          <input
            id={`mail-${base}`}
            type="email"
            inputMode="email"
            autoComplete="off"
            value={c.email_cliente}
            disabled={disabled}
            aria-invalid={!!error}
            placeholder="cliente@empresa.com"
            onChange={(ev) => onChange("email_cliente", ev.target.value)}
            className={`${inputBase} h-11 ${error ? "border-red-700" : "border-gray-300"}`}
          />
        </Field>
      )}
    </div>
  );
}

// Selector de tipo: dos opciones tipo tarjeta (radios nativos, accesibles por teclado)
function TipoCompromiso({ name, value, onChange, disabled, error }) {
  return (
    <fieldset disabled={disabled} className="space-y-1.5">
      <legend className="mb-1.5 text-sm font-semibold text-gray-800">
        Tipo de compromiso
      </legend>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {TIPOS_COMPROMISO.map(({ value: v, label, Icon }) => {
          const on = value === v;
          return (
            <label
              key={v}
              className={`flex min-h-11 cursor-pointer items-center gap-2.5 rounded-[10px] border px-3 py-2.5 text-sm font-semibold transition-colors focus-within:ring-2 focus-within:ring-[#003f4f] ${
                on
                  ? "border-[#003f4f] bg-[#e6f0f2] text-[#003f4f]"
                  : "border-gray-300 bg-white text-gray-900 hover:bg-gray-50"
              } ${disabled ? "cursor-not-allowed opacity-70" : ""} ${
                error && !on ? "border-red-700" : ""
              }`}
            >
              <input
                type="radio"
                name={name}
                value={v}
                checked={on}
                onChange={() => onChange(v)}
                className="sr-only"
              />
              <Icon size={18} aria-hidden="true" />
              {label}
            </label>
          );
        })}
      </div>
      {error && (
        <p role="alert" className="text-[13px] font-medium text-red-700">
          {error}
        </p>
      )}
    </fieldset>
  );
}

export function PendientesBC({
  onClose,
  id,
  datosCliente,
  tareas,
  idMovimiento,
  cliente,
}) {
  const usuario = useUsuario();
  const [loading, setLoading] = useState(false);
  const [compromisosList, setCompromisosList] = useState(() => [
    nuevoCompromiso(),
  ]);
  const [errores, setErrores] = useState({}); // { [_key]: { categoria?, tipo_compromiso? } }

  const estatusValue = datosCliente?.estatusSeleccionado?.value;
  const esCompromiso = estatusValue === ESTATUS_COMPROMISO;

  // Cancelar/cerrar: el padre espera `false` (antes lo recibía de onOpenChange)
  const cerrar = () => onClose(false);

  useEffect(() => {
    const fetchCompromisos = async () => {
      try {
        const data = await getCompromiso(id, cliente.cliente_id);
        if (Array.isArray(data) && data.length > 0) {
          setCompromisosList(
            data.map((c) => ({
              _key: `srv-${c.id}`,
              id: c.id,
              categoria: c.categoria || "",
              tipo_compromiso: c.tipo_compromiso || "",
              nombre_persona:
                c.nombre_persona && c.nombre_persona !== "none"
                  ? c.nombre_persona
                  : "",
              observaciones: c.observaciones || "",
              // Se deja como texto yyyy-mm-dd: new Date("2026-11-15") se interpretaba
              // en UTC y en México mostraba un día antes.
              fecha_vencimiento: c.fecha_vencimiento
                ? String(c.fecha_vencimiento).slice(0, 10)
                : "",
              completado: c.completado || false,
              solicitar_aceptacion: false,
              email_cliente: c.email_cliente || "",
              aceptacion_estado: c.aceptacion_estado || "",
              fecha_aceptacion: c.fecha_aceptacion || null,
            })),
          );
        } else {
          setCompromisosList([nuevoCompromiso()]);
        }
      } catch (error) {
        console.error("Error al obtener compromisos:", error);
        toast.error("Hubo un problema al obtener los compromisos.");
      }
    };
    fetchCompromisos();
  }, [id]);

  const cambiar = (key, campo, valor) => {
    setCompromisosList((lista) =>
      lista.map((c) => (c._key === key ? { ...c, [campo]: valor } : c)),
    );
    setErrores((prev) => {
      if (!prev[key]) return prev;
      // Al elegir "pago" la categoría deja de ser obligatoria: se limpia su error también
      const quitar = [campo];
      if (campo === "tipo_compromiso" && valor === TIPO_PAGO) quitar.push("categoria");
      const resto = { ...prev[key] };
      quitar.forEach((q) => delete resto[q]);
      return { ...prev, [key]: resto };
    });
  };

  const agregarCompromiso = () =>
    setCompromisosList((lista) => [...lista, nuevoCompromiso()]);

  const eliminarCompromiso = (key) =>
    setCompromisosList((lista) => lista.filter((c) => c._key !== key));

  const guardarTarea = async () => {
    const fecha = obtenerFechaActual();
    const promesas = idMovimiento.map((tareaId) => {
      const completado = tareas.includes(tareaId) ? 1 : 0;
      return guardarTareaCompletada({
        tramite_id: id,
        tarea_id: tareaId,
        completado,
        fecha_completado: fecha,
      });
    });

    const resultados = await Promise.allSettled(promesas);
    resultados.forEach((resultado, index) => {
      if (resultado.status === "rejected") {
        toast.error(
          `Hubo un problema al guardar la tarea ID ${idMovimiento[index]}`,
        );
      }
    });
  };

  const handleSubmit = async () => {
    if (loading) return;

    // --- Validaciones (antes de guardar nada) ---
    const terminado = estatusTerminados.includes(estatusValue);
    if (!terminado && !datosCliente?.estadoTramite?.value) {
      toast.error("Selecciona estatus de trámite");
      return;
    }

    if (esCompromiso) {
      const nuevos = {};
      compromisosList.forEach((c) => {
        if (c.completado) return; // los completados están bloqueados
        const e = {};
        if (!c.categoria && c.tipo_compromiso !== TIPO_PAGO)
          e.categoria = "Selecciona la categoría.";
        if (!c.tipo_compromiso) e.tipo_compromiso = "Selecciona el tipo de compromiso.";
        if (c.solicitar_aceptacion && !EMAIL_RE.test(c.email_cliente.trim()))
          e.email_cliente = "Escribe un correo válido.";
        if (Object.keys(e).length) nuevos[c._key] = e;
      });
      setErrores(nuevos);
      if (Object.keys(nuevos).length > 0) {
        toast.error("Completa los datos de los compromisos marcados.");
        return;
      }
    }

    setLoading(true);
    try {
      await guardarTarea();

      const estadoTramite = terminado ? "" : datosCliente.estadoTramite.value;

      const data = {
        fecha: formatToISO(datosCliente.fecha) || "",
        agente_nombre: datosCliente.agenteSeleccionado?.value || "",
        beneficiario_id: datosCliente.beneficiario?.value || "",
        beneficiario_nombre: datosCliente.beneficiario?.label || "",
        movimiento: datosCliente.movimientoSeleccionado.value || "",
        afianzadora_id: datosCliente.afianzadora?.value || "",
        afianzadora_nombre: datosCliente.afianzadora?.label || "",
        estatus: datosCliente.estatusSeleccionado.value || "",
        observaciones_pago: datosCliente.observaciones || "",
        numero_fianza: datosCliente.fianza || "",
        prima_inicial: datosCliente.prima_inicial
          ? parseFloat(Number(datosCliente.prima_inicial).toFixed(2))
          : null,
        prima_futura: datosCliente.prima_futura
          ? parseFloat(Number(datosCliente.prima_futura).toFixed(2))
          : null,
        prima_total: parseFloat(Number(datosCliente.prima_total || 0).toFixed(2)),
        importe_total: datosCliente.importe_total
          ? parseFloat(Number(datosCliente.importe_total).toFixed(2))
          : null,
        fecha_termino: formatToISO(datosCliente.fecha_termino) || null,
        fecha_pago: formatToISO(datosCliente.fechaPago) || null,
        fecha_emision: formatToISO(datosCliente.fecha_emision) || null,
        estatus_pago: datosCliente.estatusPago || null,
        tiene_compromiso: esCompromiso ? "SI" : "NO",
        observacion_compromiso: compromisosList[0]?.observaciones || null,
        creado_por: usuario.username,
        tipo_proceso: estadoTramite || "",
        tipo_fianza: datosCliente.tipo_fianza || "",
        relativo_a: datosCliente.relativo_a || "",
      };

      const result = await updateTramite(data, id);
      if (!result?.success) {
        toast.error("Error al guardar el trámite");
        return;
      }

      if (esCompromiso) {
        // Los completados no se vuelven a enviar (están bloqueados y un PUT
        // sin sus campos de cierre podría pisarlos).
        const promesas = compromisosList
          .filter((c) => !c.completado)
          .map((c) => {
            const compromisoData = {
              tramite: id,
              nombre_persona: c.nombre_persona || "none",
              categoria: c.tipo_compromiso === TIPO_PAGO ? "" : c.categoria,
              tipo_compromiso: c.tipo_compromiso,
              observaciones: c.observaciones,
              fecha_vencimiento: c.fecha_vencimiento || null,
              creado_por: usuario.username,
              // Solo si el usuario marcó la casilla; si no, no se manda nada
              ...(c.solicitar_aceptacion
                ? { enviar_aceptacion: true, email_cliente: c.email_cliente.trim() }
                : {}),
            };
            return c.id
              ? putCompromiso(compromisoData, c.id)
              : addCompromiso(compromisoData);
          });
        await Promise.all(promesas);
      }

      const pidioAceptacion =
        esCompromiso && compromisosList.some((c) => !c.completado && c.solicitar_aceptacion);
      toast.success(
        pidioAceptacion
          ? "Guardado. Se solicitó la aceptación del cliente por correo."
          : "Guardado exitosamente.",
      );
      onClose(true);
    } catch (error) {
      console.error("Error al enviar la solicitud:", error);
      toast.error("Hubo un problema al guardar el trámite.");
    } finally {
      setLoading(false);
    }
  };

  const footer = (
    <div className="flex flex-wrap items-center justify-between gap-3">
      {esCompromiso ? (
        <button
          type="button"
          onClick={agregarCompromiso}
          disabled={loading}
          className="flex h-11 items-center gap-2 rounded-[10px] border-2 border-dashed border-gray-400 bg-white px-4 text-sm font-semibold text-gray-900 transition-colors hover:border-[#003f4f] hover:bg-[#e6f0f2] focus:outline-none focus:ring-2 focus:ring-[#003f4f] disabled:opacity-50"
        >
          <Plus size={16} aria-hidden="true" />
          Agregar otro compromiso
        </button>
      ) : (
        <span />
      )}
      <div className="flex gap-3">
        <button
          type="button"
          onClick={cerrar}
          disabled={loading}
          className="h-11 rounded-[10px] border border-gray-300 bg-white px-5 text-sm font-semibold text-gray-900 transition-colors hover:bg-gray-100 focus:outline-none focus:ring-2 focus:ring-[#003f4f] disabled:opacity-50"
        >
          Cancelar
        </button>
        <button
          type="button"
          onClick={handleSubmit}
          disabled={loading}
          className="flex h-11 min-w-[150px] items-center justify-center gap-2 rounded-[10px] bg-[#003f4f] px-5 text-sm font-semibold text-white transition-colors hover:bg-[#002b36] focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-[#003f4f] disabled:opacity-70"
        >
          {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
          {loading ? "Guardando..." : "Guardar trámite"}
        </button>
      </div>
    </div>
  );

  return (
    <ModalShell
      title={esCompromiso ? "Compromisos del trámite" : "Guardar cambios"}
      onClose={cerrar}
      busy={loading}
      size={esCompromiso ? "max-w-2xl" : "max-w-md"}
      footer={footer}
    >
      {!esCompromiso ? (
        <p className="p-6 text-sm text-gray-700">
          ¿Desea guardar los cambios del trámite?
        </p>
      ) : (
        <div className="space-y-4 p-6">
          {compromisosList.map((c, index) => {
            const e = errores[c._key] || {};
            const bloqueado = c.completado;
            const base = `${c._key}`;
            const pideCategoria = c.tipo_compromiso !== TIPO_PAGO;
            return (
              <section
                key={c._key}
                aria-label={`Compromiso ${index + 1}`}
                className={`space-y-4 rounded-xl border p-4 ${
                  bloqueado
                    ? "border-gray-200 bg-gray-50"
                    : "border-gray-300 bg-white"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <h3 className="text-sm font-bold text-gray-900">
                      Compromiso {index + 1}
                    </h3>
                    {bloqueado && (
                      <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-bold text-emerald-800 ring-1 ring-emerald-200">
                        Completado
                      </span>
                    )}
                  </div>
                  {/* Solo los nuevos se pueden quitar: quitar uno ya guardado no lo borraba del servidor */}
                  {!bloqueado && c.id === null && compromisosList.length > 1 && (
                    <button
                      type="button"
                      onClick={() => eliminarCompromiso(c._key)}
                      disabled={loading}
                      className="flex h-9 items-center gap-1.5 rounded-lg px-2.5 text-sm font-semibold text-red-800 transition-colors hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-red-700 disabled:opacity-50"
                    >
                      <Trash2 size={15} aria-hidden="true" />
                      Quitar
                    </button>
                  )}
                </div>

                <TipoCompromiso
                  name={`tipo-${base}`}
                  value={c.tipo_compromiso}
                  disabled={bloqueado || loading}
                  error={e.tipo_compromiso}
                  onChange={(v) => cambiar(c._key, "tipo_compromiso", v)}
                />

                {/* En "Compromiso de pago" no hay categoría: se oculta */}
                <div
                  className={`grid grid-cols-1 gap-4 ${
                    pideCategoria ? "sm:grid-cols-2" : ""
                  }`}
                >
                  {pideCategoria && (
                  <Field
                    id={`cat-${base}`}
                    label="Categoría"
                    error={e.categoria}
                  >
                    <div className="relative">
                      <select
                        id={`cat-${base}`}
                        value={c.categoria}
                        disabled={bloqueado || loading}
                        aria-invalid={!!e.categoria}
                        onChange={(ev) => cambiar(c._key, "categoria", ev.target.value)}
                        className={`${inputBase} h-11 cursor-pointer appearance-none pr-10 ${
                          e.categoria ? "border-red-700" : "border-gray-300"
                        }`}
                      >
                        <option value="">Selecciona categoría</option>
                        {CATEGORIAS.map((cat) => (
                          <option key={cat} value={cat}>
                            {cat}
                          </option>
                        ))}
                      </select>
                      <ChevronDown
                        size={16}
                        aria-hidden="true"
                        className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-gray-500"
                      />
                    </div>
                  </Field>
                  )}

                  <Field id={`resp-${base}`} label="Responsable">
                    <input
                      id={`resp-${base}`}
                      type="text"
                      value={c.nombre_persona}
                      disabled={bloqueado || loading}
                      placeholder="Nombre de la persona"
                      onChange={(ev) => cambiar(c._key, "nombre_persona", ev.target.value)}
                      className={`${inputBase} h-11 border-gray-300`}
                    />
                  </Field>
                </div>

                <Field id={`obs-${base}`} label="Observaciones">
                  <textarea
                    id={`obs-${base}`}
                    rows={3}
                    value={c.observaciones}
                    disabled={bloqueado || loading}
                    placeholder="Escribe las observaciones..."
                    onChange={(ev) => cambiar(c._key, "observaciones", ev.target.value)}
                    className={`${inputBase} resize-none border-gray-300 py-2.5`}
                  />
                </Field>

                <Field id={`fecha-${base}`} label="Fecha de vencimiento">
                  <input
                    id={`fecha-${base}`}
                    type="date"
                    value={c.fecha_vencimiento}
                    disabled={bloqueado || loading}
                    onChange={(ev) => cambiar(c._key, "fecha_vencimiento", ev.target.value)}
                    className={`${inputBase} h-11 border-gray-300 sm:w-56`}
                  />
                </Field>

                <AceptacionCliente
                  c={c}
                  base={base}
                  disabled={loading}
                  error={e.email_cliente}
                  onChange={(campo, valor) => cambiar(c._key, campo, valor)}
                />
              </section>
            );
          })}
        </div>
      )}
    </ModalShell>
  );
}