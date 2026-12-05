import { useEffect, useRef, useState } from "react";
import { fetchAfianzadorasFiltro } from "@/features/dashboard/services/dashboardFianzas.service";
import { extraerMensaje } from "@/shared/utils/errores";
import { fetchReporteCompromisos } from "../services/compromisos.service";
import { exportarReporteCompromisos } from "../utils/exportarReporteCompromisos";

const FILTROS_INICIALES = { afianzadoraId: null, estado: "pendiente", tipo: "", categoria: "", aceptacion: "", desde: "", hasta: "" };

// Lo que se avisa si el servidor no respondió con un reporte (ruta sin registrar, versión distinta...)
const validarRespuesta = (respuesta) => {
  if (Array.isArray(respuesta?.filas) && respuesta?.totales && respuesta?.por_estado) return;
  throw new Error(
    "El servidor no devolvió el reporte de compromisos. Revisa que la ruta reportes/compromisos/ esté registrada " +
      "en saga_urls.py y que el backend y el frontend estén en la misma versión."
  );
};

export default function useReporteCompromisos() {
  const [afianzadoras, setAfianzadoras] = useState([]);
  const [afianzadoraId, setAfianzadoraId] = useState(FILTROS_INICIALES.afianzadoraId);
  const [estado, setEstado] = useState(FILTROS_INICIALES.estado);
  const [tipo, setTipo] = useState(FILTROS_INICIALES.tipo);
  const [categoria, setCategoria] = useState(FILTROS_INICIALES.categoria);
  const [aceptacion, setAceptacion] = useState(FILTROS_INICIALES.aceptacion);
  const [desde, setDesde] = useState(FILTROS_INICIALES.desde);
  const [hasta, setHasta] = useState(FILTROS_INICIALES.hasta);

  const [reporte, setReporte] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [aviso, setAviso] = useState(null); // resultado de la exportación a Excel

  // Evita que una respuesta lenta pise a una consulta más reciente
  const ultimaConsulta = useRef(0);

  useEffect(() => {
    fetchAfianzadorasFiltro(new Date().getFullYear())
      .then(setAfianzadoras)
      .catch(() => setAfianzadoras([])); // sin lista el reporte sigue funcionando con "todas"
  }, []);

  const nombreDe = (id) => afianzadoras.find((a) => a.id === id)?.nombre ?? null;

  const consultar = async (filtros) => {
    if (filtros.desde && filtros.hasta && filtros.desde > filtros.hasta) {
      setError("La fecha inicial no puede ser posterior a la final.");
      return;
    }
    const turno = ++ultimaConsulta.current;
    setLoading(true);
    setError(null);
    setAviso(null);
    try {
      const respuesta = await fetchReporteCompromisos(filtros);
      if (turno !== ultimaConsulta.current) return;
      validarRespuesta(respuesta);
      setReporte({ ...respuesta, nombreAfianzadora: nombreDe(filtros.afianzadoraId) });
    } catch (err) {
      if (turno === ultimaConsulta.current) setError(extraerMensaje(err));
    } finally {
      if (turno === ultimaConsulta.current) setLoading(false);
    }
  };

  // Se abre con los compromisos pendientes
  useEffect(() => {
    consultar(FILTROS_INICIALES);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const filtrosActuales = () => ({ afianzadoraId, estado, tipo, categoria, aceptacion, desde, hasta });
  const generar = () => consultar(filtrosActuales());

  // Clic en un indicador: filtra por ese estado con el resto de filtros tal como están
  const filtrarPorEstado = (nuevo) => {
    setEstado(nuevo);
    consultar({ ...filtrosActuales(), estado: nuevo });
  };

  const exportar = () => {
    if (!reporte) return;
    setAviso(null);
    try {
      const resultado = exportarReporteCompromisos({ reporte });
      if (resultado.vacio) setAviso({ tipo: "info", texto: "No hay compromisos para exportar." });
    } catch (err) {
      setAviso({ tipo: "error", texto: extraerMensaje(err) });
    }
  };

  return {
    afianzadoras, afianzadoraId, setAfianzadoraId, estado, setEstado, tipo, setTipo, categoria, setCategoria,
    aceptacion, setAceptacion, desde, setDesde, hasta, setHasta,
    reporte, loading, error, aviso, generar, filtrarPorEstado, exportar,
  };
}