import React, { useEffect, useId, useRef } from "react";
import { X } from "lucide-react";

// Modal sin librerías basado en <dialog> nativo + showModal().
// Ventajas: va en la "capa superior" del navegador, así que funciona incluso
// dentro de otro modal (Radix/shadcn) sin quedar recortado, y el navegador ya
// se encarga del foco atrapado, el fondo inerte y de devolver el foco al cerrar.
//
// Props: title, onClose, busy (bloquea cerrar mientras se guarda),
//        size (clase max-w-*), footer (pie fijo, fuera del scroll)
export default function ModalShell({
  title,
  onClose,
  busy = false,
  size = "max-w-lg",
  footer,
  children,
}) {
  const dialogRef = useRef(null);
  const titleId = useId();
  const busyRef = useRef(busy);
  const closeRef = useRef(onClose);
  busyRef.current = busy;
  closeRef.current = onClose;

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg.open) dlg.showModal();

    const overflowPrevio = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    dlg.querySelector("[data-autofocus]")?.focus();

    // Esc en fase de captura sobre window: se atiende aquí y se corta la
    // propagación para que un modal padre (Radix) no se cierre también.
    const onKeyDown = (e) => {
      if (e.key !== "Escape") return;
      e.stopPropagation();
      e.preventDefault();
      if (!busyRef.current) closeRef.current?.();
    };
    window.addEventListener("keydown", onKeyDown, true);

    return () => {
      window.removeEventListener("keydown", onKeyDown, true);
      document.body.style.overflow = overflowPrevio;
      if (dlg.open) dlg.close();
    };
  }, []);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (!busyRef.current) closeRef.current?.();
      }}
      onMouseDown={(e) => {
        // Clic en el fondo oscuro (el propio <dialog>, no el panel)
        if (e.target === e.currentTarget && !busyRef.current) closeRef.current?.();
      }}
      // m-auto: Tailwind v4 quita el margen por defecto del <dialog> y lo descentraría
      className={`m-auto w-[calc(100%-2rem)] ${size} overflow-hidden rounded-2xl bg-white p-0 text-gray-900 shadow-2xl backdrop:bg-black/50`}
    >
      <div className="flex max-h-[90vh] flex-col">
        <div className="flex shrink-0 items-start justify-between gap-4 border-b border-gray-200 px-6 py-5">
          <h2 id={titleId} className="text-xl font-bold text-gray-900">
            {title}
          </h2>
          <button
            type="button"
            onClick={() => closeRef.current?.()}
            disabled={busy}
            aria-label="Cerrar"
            className="-mr-2 -mt-1 flex h-10 w-10 items-center justify-center rounded-xl text-gray-600 transition-colors hover:bg-gray-100 focus:outline-none focus:ring-2 focus:ring-[#003f4f] disabled:opacity-50"
          >
            <X size={20} aria-hidden="true" />
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">{children}</div>

        {footer && (
          <div className="shrink-0 border-t border-gray-200 bg-gray-50 px-6 py-4">
            {footer}
          </div>
        )}
      </div>
    </dialog>
  );
}