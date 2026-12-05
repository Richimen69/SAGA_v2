import React from "react";
import { useNavigate } from "react-router-dom";
import ModalShell from "./ModalShell";
import CompletarCompromisoForm from "../CompletarCompromisoForm";

// Modal para completar un compromiso (se usa en VistaTramite).
// Mismas props que antes: onClose, compromiso (id), tramite.
// Nuevas, opcionales:
//  - otrosPendientes: otros compromisos pendientes del trámite (si hay, el estatus no cambia)
//  - onSuccess: qué hacer al terminar; por defecto recarga la vista como antes (navigate(0))
export default function CancelarComp({
  onClose,
  compromiso,
  tramite,
  otrosPendientes = 0,
  onSuccess,
}) {
  const navigate = useNavigate();

  return (
    <ModalShell title="Completar compromiso" onClose={onClose}>
      <CompletarCompromisoForm
        className="p-6"
        compromisoId={compromiso}
        tramite={tramite}
        otrosPendientes={otrosPendientes}
        onCancel={onClose}
        onSuccess={() => {
          onClose();
          if (onSuccess) onSuccess();
          else navigate(0);
        }}
      />
    </ModalShell>
  );
}