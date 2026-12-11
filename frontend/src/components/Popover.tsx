import { ReactNode, useEffect, useId, useRef, useState } from "react";

/**
 * Disclosure popover: a button that shows a panel below it. Closes on Escape, on a
 * click outside, and when focus leaves. Not an ARIA menu, so links and buttons inside
 * keep their normal Tab behaviour.
 */
export function Popover({
  button,
  buttonLabel,
  buttonClassName,
  children,
  panelLabel,
  onOpen,
  align = "right",
}: {
  button: ReactNode;
  /** Only for icon-only buttons; buttons with visible text are named by that text. */
  buttonLabel?: string;
  buttonClassName: string;
  children: (close: () => void) => ReactNode;
  panelLabel: string;
  onOpen?: () => void;
  align?: "left" | "right";
}) {
  const [open, setOpen] = useState(false);
  const wrapper = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    function onDown(e: MouseEvent) {
      if (!wrapper.current?.contains(e.target as Node)) setOpen(false);
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setOpen(false);
        trigger.current?.focus();
      }
    }
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div
      ref={wrapper}
      className="relative"
      onBlur={(e) => {
        if (open && e.relatedTarget && !wrapper.current?.contains(e.relatedTarget as Node)) setOpen(false);
      }}
    >
      <button
        ref={trigger}
        type="button"
        aria-label={buttonLabel}
        aria-expanded={open}
        aria-controls={panelId}
        className={buttonClassName}
        onClick={() => {
          if (!open) onOpen?.();
          setOpen((v) => !v);
        }}
      >
        {button}
      </button>
      {open && (
        <div
          id={panelId}
          role="region"
          aria-label={panelLabel}
          className={`absolute z-40 mt-2 w-80 max-w-[calc(100vw-1rem)] rounded-xl border border-slate-200 bg-white shadow-overlay ${align === "right" ? "right-0" : "left-0"}`}
        >
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  );
}
