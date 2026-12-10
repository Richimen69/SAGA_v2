// features/rppTramites/pages/RppCatalogos.jsx
import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import AfianzadorasRpp from "../components/AfianzadorasRpp";
import ConfiguracionCorreoRpp from "../components/ConfiguracionCorreoRpp";
import EstadosRpp from "../components/EstadosRpp";
import ParametrosFiscalesRpp from "../components/ParametrosFiscalesRpp";
import TiposTramiteRpp from "../components/TiposTramiteRpp";

const TABS = [
  { id: "afianzadoras", label: "Afianzadoras" },
  { id: "estados", label: "Estados y municipios" },
  { id: "tramites", label: "Trámites, tiempos y costos" },
  { id: "fiscal", label: "Parámetros fiscales" },
  { id: "correo", label: "Correo" },
];

export default function RppCatalogos() {
  const [tab, setTab] = useState("afianzadoras");
  return (
    <main className="mx-auto max-w-7xl px-4 py-6">
      <Link to="/rpp-tramites" className="mb-3 inline-flex items-center gap-1 text-sm text-[#003f4f] hover:underline">
        <ArrowLeft size={14} /> Trámites RPP
      </Link>
      <h1 className="mb-4 text-2xl font-bold text-gray-900">Catálogos RPP</h1>
      <div role="tablist" className="mb-5 flex gap-2 border-b border-gray-200">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} type="button" onClick={() => setTab(t.id)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-semibold ${tab === t.id ? "border-[#003f4f] text-[#003f4f]" : "border-transparent text-gray-500 hover:text-gray-800"}`}>
            {t.label}
          </button>
        ))}
      </div>
      {tab === "afianzadoras" && <AfianzadorasRpp />}
      {tab === "estados" && <EstadosRpp />}
      {tab === "tramites" && <TiposTramiteRpp />}
      {tab === "fiscal" && <ParametrosFiscalesRpp />}
      {tab === "correo" && <ConfiguracionCorreoRpp />}
    </main>
  );
}
