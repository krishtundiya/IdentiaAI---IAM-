import { useEffect, useState } from "react";
import { api } from "../../api/client";
import type { Employee } from "../../api/types";

/** Search-as-you-type picker for an active identity (a manager by default). */
export function ManagerPicker({
  value,
  initialName,
  excludeId,
  onChange,
  label = "Manager",
}: {
  value: number | null;
  initialName?: string | null;
  excludeId?: number;
  onChange: (id: number | null) => void;
  label?: string;
}) {
  const [term, setTerm] = useState(initialName ?? "");
  const [options, setOptions] = useState<Employee[]>([]);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open || term.trim().length < 2) {
      setOptions([]);
      return;
    }
    const t = setTimeout(() => {
      api
        .employees({ search: term, status: "active", limit: 8 })
        .then((p) => setOptions(p.items.filter((e) => e.id !== excludeId)))
        .catch(() => setOptions([]));
    }, 250);
    return () => clearTimeout(t);
  }, [term, open, excludeId]);

  return (
    <div className="relative">
      <input
        className="input"
        placeholder="Type at least 2 letters"
        value={term}
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          setTerm(e.target.value);
          setOpen(true);
          if (!e.target.value) onChange(null);
        }}
        aria-label={label}
      />
      {value !== null && <span className="mt-1 block text-xs text-slate-500">Selected ID {value}</span>}
      {open && options.length > 0 && (
        <ul className="absolute z-10 mt-1 max-h-56 w-full overflow-auto rounded-md border border-slate-200 bg-white shadow-lg">
          {options.map((o) => (
            <li key={o.id}>
              <button
                type="button"
                className="block w-full px-3 py-2 text-left text-sm hover:bg-slate-50"
                onClick={() => {
                  onChange(o.id);
                  setTerm(o.name);
                  setOpen(false);
                }}
              >
                {o.name} <span className="text-xs text-slate-500">· {o.job_title}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
