import React, { useEffect, useState } from "react";
import GestionObservaciones from "./GestionObservaciones";
import ListaCompromisos from "./ListaCompromisos";

// Contenido del modal de seguimiento: pestañas Observaciones | Compromisos.
// `tramite` es la fila de la lista (ya trae `compromisos`); `initialTab` decide
// qué pestaña se abre según desde dónde se hizo clic.
export default function TramiteSeguimiento({
  tramite,
  tramiteId,
  usuario,
  initialTab = "observaciones",
  onCompromisoCompletado,
}) {
  const [tab, setTab] = useState(initialTab);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab, tramiteId]);

  const compromisos = tramite?.compromisos || [];
  const pendientes = compromisos.filter((c) => !c.completado);
  const hayVencidos = pendientes.some((c) => c.esta_vencido);

  const tabs = [
    { id: "observaciones", label: "Observaciones" },
    { id: "compromisos", label: "Compromisos", count: pendientes.length },
  ];

  // Flechas izquierda/derecha para cambiar de pestaña
  const onKeyDown = (e) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const i = tabs.findIndex((t) => t.id === tab);
    const next = (i + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
    setTab(tabs[next].id);
  };

  return (
    <div className="space-y-4">
      <div className="pr-8">
        <h2 className="text-xl font-bold text-gray-900">
          {tramite?.folio ? `Folio ${tramite.folio}` : "Seguimiento del trámite"}
        </h2>
        {tramite?.cliente_nombre && (
          <p className="text-sm text-gray-600">{tramite.cliente_nombre}</p>
        )}
      </div>

      <div
        role="tablist"
        aria-label="Seguimiento del trámite"
        onKeyDown={onKeyDown}
        className="flex gap-1 border-b border-gray-200"
      >
        {tabs.map((t) => {
          const on = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              id={`tab-${t.id}`}
              aria-selected={on}
              aria-controls={`panel-${t.id}`}
              tabIndex={on ? 0 : -1}
              onClick={() => setTab(t.id)}
              className={`-mb-px flex h-11 items-center gap-2 border-b-2 px-4 text-sm font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#003f4f] ${
                on
                  ? "border-[#003f4f] text-[#003f4f]"
                  : "border-transparent text-gray-600 hover:text-gray-900"
              }`}
            >
              {t.label}
              {t.count > 0 && (
                <span
                  className={`rounded-full px-2 py-0.5 text-xs font-bold ${
                    t.id === "compromisos" && hayVencidos
                      ? "bg-red-100 text-red-800"
                      : "bg-gray-100 text-gray-800"
                  }`}
                >
                  {t.count}
                </span>
              )}
            </button>
          );
        })}
      </div>

      <div
        role="tabpanel"
        id={`panel-${tab}`}
        aria-labelledby={`tab-${tab}`}
      >
        {tab === "observaciones" ? (
          <GestionObservaciones tramiteId={tramiteId} usuario={usuario} />
        ) : (
          <ListaCompromisos
            compromisos={compromisos}
            tramite={tramite}
            onCompletado={onCompromisoCompletado}
          />
        )}
      </div>
    </div>
  );
}