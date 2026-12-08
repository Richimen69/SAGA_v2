import React, { useState, useEffect, useMemo, useCallback } from "react";
import Select from "react-select";
import DatePicker from "react-datepicker";
import "react-datepicker/dist/react-datepicker.css";
import { Toaster, toast } from "sonner";
import { format, parseISO } from "date-fns";
import { Info, Calendar, CheckCircle, FileText, Trash2 } from "lucide-react";

// Componentes propios
import GestionObservaciones from "../components/GestionObservaciones";
import FormPrimas from "../components/forms/FormPrimas";
import InfoTramite from "../components/InfoTramite";
import { PendientesBC } from "@/features/bitacora/components/modals/PendientesBC";

// Hooks y utilidades
import { useUsuario, useCatalogos } from "../hooks";
import { parseDateFromBackend } from "@/shared/utils/dateHelpers";
import { fetchTramitesId } from "../services/tramites.service";
import {
  obtenerTareas,
  obtenerTareasCompletas,
} from "@/features/bitacora/services/tareas";

import {
  estatusTerminados,
  movimientosPermitidos,
  estatus_pagos,
  estadoTramite,
  estadoTramiteAseguradora,
  agente,
} from "@/shared/utils/Constans";

// Estilos y clases estáticas fuera del componente
const selectTheme = (theme) => ({
  ...theme,
  colors: {
    ...theme.colors,
    primary: "#003f4f",
  },
});

const selectStyles = {
  control: (base) => ({
    ...base,
    borderColor: "#d1d5db",
    padding: "2px",
    borderRadius: "0.375rem",
  }),
  menu: (base) => ({ ...base, zIndex: 9999 }),
  menuPortal: (base) => ({ ...base, zIndex: 9999 }),
};

const LABEL_CLASS =
  "block text-xs font-bold text-gray-400 uppercase tracking-wider mb-2";
const CARD_CLASS =
  "bg-white rounded-xl shadow-sm border border-gray-100 p-6 relative";

export default function TramiteCliente({ idTramite: id, onClose }) {
  const usuario = useUsuario();
  const { catalogos, loading: catalogosLoading } = useCatalogos();

  const [cliente, setCliente] = useState(null);
  const [estatusPagoSeleccionado, setEstatusPago] = useState(null);
  const [showDialog, setShowDialog] = useState(false);
  const [tareas, setTareas] = useState([]);
  const [seleccionadas, setSeleccionadas] = useState([]);

  const [formData, setFormData] = useState({
    id,
    estatusSeleccionado: null,
    movimientoSeleccionado: null,
    estatusPago: null,
    fechaPago: null,
    fecha_termino: null,
    fecha_emision: null,
    observaciones: "",
    fianza: "",
    prima_inicial: "",
    prima_futura: "",
    prima_total: "",
    importe_total: "",
    estadoTramite: "",
    afianzadora: "",
    beneficiario: "",
    fecha: "",
    tipo_fianza: "",
    agenteSeleccionado: null,
  });

  // Carga principal de datos
  useEffect(() => {
    if (catalogosLoading || !id) return;

    const { afianzadoras, beneficiarios, estatus, movimientos } = catalogos;
    if (!afianzadoras?.length || !beneficiarios?.length) return;

    let isMounted = true;

    const fetchData = async () => {
      try {
        const { data } = await fetchTramitesId(id);
        if (!data || !isMounted) return;

        setCliente(data);

        const catalogoTramites =
          data.movimiento === "SEGURO RC"
            ? estadoTramiteAseguradora
            : estadoTramite;

        const movimientoInfoNombre = data.movimiento_info?.nombre
          ?.toLowerCase()
          .trim();

        setFormData((prev) => ({
          ...prev,
          id,
          prima_inicial: data.prima_inicial || "",
          prima_futura: data.prima_futura || "",
          prima_total: data.prima_total || "",
          importe_total: data.importe_total || "",
          fianza: data.numero_fianza || "",
          relativo_a: data.relativo_a || "",
          fecha: parseDateFromBackend(data.fecha),
          fechaPago: parseDateFromBackend(data.fecha_pago),
          fecha_termino: parseDateFromBackend(data.fecha_termino),
          fecha_emision: parseDateFromBackend(data.fecha_emision),
          tipo_fianza: data.tipo_fianza_id || "",
          observaciones: data.observaciones_pago || "",
          estatusSeleccionado:
            estatus?.find((opt) => opt.value === data.estatus_info?.id) || null,
          movimientoSeleccionado:
            movimientos.find(
              (opt) => opt.label.toLowerCase().trim() === movimientoInfoNombre
            ) || null,
          agenteSeleccionado:
            agente?.find((opt) => opt.value === data.agente_nombre) || null,
          estadoTramite:
            catalogoTramites.find((opt) => opt.value === data.tipo_proceso) ||
            "",
          afianzadora:
            afianzadoras.find((opt) => opt.value === data.afianzadora_id) ||
            null,
          beneficiario:
            beneficiarios.find(
              (opt) => opt.label === data.beneficiario_nombre
            ) || null,
        }));

        const estatusPagoPorDefecto = data.estatus_pago;
        setEstatusPago(
          estatusPagoPorDefecto === "PAGADA"
            ? { value: "PAGADA", label: "PAGADA" }
            : estatus_pagos.find(
                (opt) => opt.value === estatusPagoPorDefecto
              ) || { value: "PENDIENTE", label: "PENDIENTE" }
        );
      } catch (error) {
        console.error("Error al obtener los datos:", error);
        toast.error("Error al cargar los datos del trámite");
      }
    };

    fetchData();
    return () => {
      isMounted = false;
    };
  }, [catalogos, catalogosLoading, id]);

  const idMovimientoSeleccionado = useMemo(() => {
    if (!cliente || !catalogos?.movimientos) return null;
    const nombreMovimiento = cliente.movimiento_info?.nombre
      ?.toLowerCase()
      .trim();
    const mov = catalogos.movimientos.find(
      (m) => m.label.toLowerCase().trim() === nombreMovimiento
    );
    return mov?.value ?? null;
  }, [cliente, catalogos?.movimientos]);

  useEffect(() => {
    if (!idMovimientoSeleccionado) return;
    obtenerTareas(idMovimientoSeleccionado)
      .then(setTareas)
      .catch(console.error);
  }, [idMovimientoSeleccionado]);

  useEffect(() => {
    if (!id) return;
    obtenerTareasCompletas(id).then(setSeleccionadas).catch(console.error);
  }, [id]);

  // Reutilizable tanto para react-select como para react-datepicker
  const handleChange = useCallback(
    (field) => (value) => {
      setFormData((prev) => ({ ...prev, [field]: value }));
    },
    []
  );

  const handleLimpiarFechaPago = useCallback(() => {
    setFormData((prev) => ({ ...prev, fechaPago: null }));
    setEstatusPago(estatus_pagos[2]);
  }, []);

  const handleSubmit = (e) => {
    e.preventDefault();

    const estatusPagoFinal =
      formData.fechaPago === null ? estatusPagoSeleccionado?.value : "PAGADA";
    const nuevaPrimaTotal =
      (Number(formData.prima_inicial) || 0) +
      (Number(formData.prima_futura) || 0);

    setFormData((prev) => ({
      ...prev,
      estatusPago: estatusPagoFinal || null,
      prima_total: nuevaPrimaTotal,
    }));

    setShowDialog(true);
  };

  // Valores derivados (evitan evaluar las mismas condiciones varias veces en el JSX)
  const esSeguroRC = cliente?.movimiento === "SEGURO RC";
  const esEstatusTerminado = estatusTerminados.includes(
    formData.estatusSeleccionado?.value
  );
  const esMovimientoPermitido = movimientosPermitidos.includes(
    formData.movimientoSeleccionado?.value
  );
  const idsTareas = useMemo(() => tareas.map((t) => t.id), [tareas]);

  if (!id) {
    return (
      <div className="p-8 text-center text-red-500 font-bold">
        Error: No se encontró el ID del cliente.
      </div>
    );
  }

  if (!cliente) {
    return (
      <div className="flex items-center justify-center h-64 bg-gray-50 rounded-xl">
        <lottie-player
          autoplay
          loop
          mode="normal"
          src="/loader.json"
          style={{ width: "150px", height: "150px" }}
        />
      </div>
    );
  }

  return (
    <div className="max-h-[95vh] overflow-y-auto bg-[#f4f6f8] p-4 font-sans text-gray-800 rounded-b-xl">
      <div className="max-w-11/12 mx-auto space-y-6">
        {/* ENCABEZADO */}
        <div className="flex justify-between items-start">
          <div className="space-y-2">
            <div className="flex items-center gap-4">
              <h1 className="text-3xl font-extrabold text-[#003f4f]">
                Folio {cliente.folio}
              </h1>
              <span className="bg-gray-200 text-gray-700 px-3 py-1 rounded-full text-xs font-semibold uppercase tracking-wider">
                {cliente.estatus_info?.nombre}
              </span>
            </div>
            <div className="flex gap-4 md:gap-8 text-sm text-gray-700">
              <div className="flex items-center gap-2">
                <span className="font-bold text-[#003f4f]">Inicio:</span>
                <DatePicker
                  selected={formData.fecha}
                  onChange={(date) =>
                    date && setFormData((prev) => ({ ...prev, fecha: date }))
                  }
                  dateFormat="dd/MM/yyyy"
                  className="bg-transparent focus:outline-none w-24 cursor-pointer"
                />
              </div>
              {cliente.fecha_termino && (
                <p>
                  <span className="font-bold text-[#003f4f]">Término:</span>{" "}
                  {format(parseISO(cliente.fecha_termino), "dd/MM/yyyy")}
                </p>
              )}
              <p>
                <span className="font-bold text-[#003f4f]">Fianza:</span>{" "}
                {cliente.numero_fianza}
              </p>
            </div>
          </div>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* COLUMNA IZQUIERDA */}
            <div className="lg:col-span-2 space-y-6">
              {/* Información General */}
              <div className={CARD_CLASS}>
                <div className="absolute top-0 left-0 w-full h-1 bg-[#003f4f]" />
                <div className="flex items-center gap-2 mb-6 text-[#003f4f]">
                  <Info size={20} />
                  <h2 className="text-lg font-bold">Información General</h2>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-y-6 gap-x-8">
                  <div className="md:col-span-1">
                    <label className={LABEL_CLASS}>Fiado</label>
                    <div className="p-2 border border-gray-300 rounded-md bg-gray-50 text-gray-700 font-medium h-[42px] flex items-center">
                      {cliente.cliente_nombre}
                    </div>
                  </div>
                  <div>
                    <label className={LABEL_CLASS}>
                      {esSeguroRC ? "Aseguradora" : "Afianzadora"}
                    </label>
                    <Select
                      options={catalogos.afianzadoras}
                      value={formData.afianzadora}
                      onChange={handleChange("afianzadora")}
                      placeholder="Seleccionar..."
                      styles={selectStyles}
                      theme={selectTheme}
                    />
                  </div>

                  <div className="md:col-span-2 border-t border-gray-100 pt-4" />

                  <div className="md:col-span-2">
                    <label className={LABEL_CLASS}>Beneficiario</label>
                    <Select
                      options={catalogos.beneficiarios}
                      value={formData.beneficiario}
                      onChange={handleChange("beneficiario")}
                      placeholder="Seleccionar..."
                      styles={selectStyles}
                      theme={selectTheme}
                    />
                  </div>

                  <div className="md:col-span-2 border-t border-gray-100 pt-4" />

                  <div>
                    <label className={LABEL_CLASS}>Agente</label>
                    <Select
                      options={agente}
                      value={formData.agenteSeleccionado}
                      onChange={handleChange("agenteSeleccionado")}
                      placeholder="Seleccionar..."
                      styles={selectStyles}
                      theme={selectTheme}
                    />
                  </div>
                  <div>
                    <label className={LABEL_CLASS}>Movimiento</label>
                    <Select
                      options={catalogos.movimientos}
                      value={formData.movimientoSeleccionado}
                      onChange={handleChange("movimientoSeleccionado")}
                      placeholder="Seleccionar..."
                      styles={selectStyles}
                      theme={selectTheme}
                    />
                  </div>

                  <div>
                    <label className={LABEL_CLASS}>Estatus</label>
                    <Select
                      options={catalogos.estatus}
                      value={formData.estatusSeleccionado}
                      onChange={handleChange("estatusSeleccionado")}
                      placeholder="Seleccionar..."
                      styles={selectStyles}
                      theme={selectTheme}
                    />
                  </div>
                  {formData.estatusSeleccionado?.value !== 18 && (
                    <div>
                      <label className={LABEL_CLASS}>Estatus Trámite</label>
                      <Select
                        options={
                          esSeguroRC ? estadoTramiteAseguradora : estadoTramite
                        }
                        value={formData.estadoTramite}
                        onChange={handleChange("estadoTramite")}
                        placeholder="Seleccionar..."
                        styles={selectStyles}
                        theme={selectTheme}
                      />
                    </div>
                  )}
                </div>
              </div>

              {/* Fechas e Importes */}
              {esEstatusTerminado && (
                <div className={CARD_CLASS}>
                  <div className="flex items-center gap-2 mb-6 text-[#003f4f]">
                    <Calendar size={20} />
                    <h2 className="text-lg font-bold">Fechas e Importes</h2>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-6">
                    <div>
                      <label className={LABEL_CLASS}>Fecha de Término</label>
                      <DatePicker
                        showIcon
                        toggleCalendarOnIconClick
                        selected={formData.fecha_termino}
                        onChange={handleChange("fecha_termino")}
                        dateFormat="dd/MM/yyyy"
                        className="w-full border border-gray-300 rounded-md p-2 focus:border-[#003f4f] focus:ring-1 focus:ring-[#003f4f] outline-none z-[9999]"
                        wrapperClassName="w-full"
                      />
                    </div>
                  </div>

                  {esMovimientoPermitido && (
                    <div className="border-t border-gray-100 pt-6">
                      <FormPrimas
                        formData={formData}
                        setFormData={setFormData}
                      />
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* COLUMNA DERECHA */}
            <div className="space-y-6">
              {/* Estado de Pago */}
              {esEstatusTerminado && (
                <div className={CARD_CLASS}>
                  <div className="flex items-center gap-2 mb-6 text-[#003f4f]">
                    <CheckCircle size={20} />
                    <h2 className="text-lg font-bold">Estado de Pago</h2>
                  </div>

                  <div className="space-y-6">
                    <div className="flex justify-between items-center">
                      <label className="text-xs font-bold text-gray-400 uppercase tracking-wider">
                        Estado
                      </label>
                      {formData.fechaPago !== null ? (
                        <div className="flex items-center gap-3">
                          <span className="bg-[#107c41] text-white px-3 py-1 rounded text-xs font-bold">
                            PAGADA
                          </span>
                          <button
                            type="button"
                            className="text-gray-400 hover:text-red-500 transition-colors"
                            onClick={handleLimpiarFechaPago}
                          >
                            <Trash2 size={16} />
                          </button>
                        </div>
                      ) : (
                        <div className="w-40">
                          <Select
                            options={estatus_pagos}
                            value={estatusPagoSeleccionado}
                            onChange={setEstatusPago}
                            placeholder="Estado..."
                            styles={selectStyles}
                            theme={selectTheme}
                          />
                        </div>
                      )}
                    </div>

                    {esMovimientoPermitido && (
                      <>
                        <div className="flex justify-between items-center">
                          <label className="text-xs font-bold text-gray-400 uppercase tracking-wider">
                            Fecha de Pago
                          </label>
                          <div className="w-40">
                            <DatePicker
                              selected={formData.fechaPago}
                              onChange={handleChange("fechaPago")}
                              dateFormat="dd/MM/yyyy"
                              className="w-full border border-gray-300 rounded-md p-1.5 text-sm text-right focus:border-[#003f4f] outline-none"
                              placeholderText="Seleccionar..."
                            />
                          </div>
                        </div>

                        {estatusPagoSeleccionado?.label === "NO PAGADA" && (
                          <div className="pt-2">
                            <label className={LABEL_CLASS}>
                              Observaciones de pago
                            </label>
                            <textarea
                              value={formData.observaciones}
                              onChange={(e) =>
                                setFormData((prev) => ({
                                  ...prev,
                                  observaciones: e.target.value,
                                }))
                              }
                              className="w-full border border-gray-300 rounded-md p-3 text-sm focus:border-[#003f4f] focus:ring-1 focus:ring-[#003f4f] outline-none resize-none"
                              rows="3"
                              placeholder="Escriba aquí sus observaciones..."
                            />
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </div>
              )}

              {/* Datos de Fianza / InfoTramite */}
              <div className={CARD_CLASS}>
                <div className="flex items-center gap-2 mb-6 text-[#003f4f]">
                  <FileText size={20} />
                  <h2 className="text-lg font-bold">Datos de Fianza</h2>
                </div>
                <div className="text-gray-800">
                  <InfoTramite formData={formData} setFormData={setFormData} />
                </div>
              </div>
            </div>
          </div>

          {/* ACCIONES (BOTONES) */}
          <div className="flex justify-end gap-4 mt-8 pt-6 border-t border-gray-200 bg-[#f4f6f8] sticky bottom-0 pb-4 z-10">
            <button
              type="button"
              onClick={onClose}
              className="px-6 py-2.5 border border-gray-300 bg-white rounded-lg font-medium text-gray-700 hover:bg-gray-50 transition-colors shadow-sm"
            >
              Cancelar
            </button>
            <button
              type="submit"
              className="px-6 py-2.5 bg-[#003f4f] hover:bg-[#002b36] text-white rounded-lg font-medium transition-colors shadow-sm"
            >
              Guardar cambios
            </button>
          </div>
        </form>

        {/* OBSERVACIONES GENERALES */}
        <div className="mt-8 pb-8">
          <GestionObservaciones tramiteId={id} usuario={usuario} />
        </div>
      </div>

      {/* MODAL ANIDADO: PendientesBC */}
      {showDialog && (
        <PendientesBC
          onClose={(guardadoExitoso) => {
            setShowDialog(false);
            if (guardadoExitoso === true) onClose();
          }}
          id={id}
          compromiso={null}
          datosCliente={formData}
          cliente={cliente}
          tareas={seleccionadas.length > 0 ? seleccionadas : ""}
          idMovimiento={idsTareas}
        />
      )}

      <Toaster position="top-center" richColors />
    </div>
  );
}