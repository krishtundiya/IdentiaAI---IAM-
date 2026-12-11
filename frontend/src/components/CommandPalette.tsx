import { KeyboardEvent, ReactNode, useEffect, useId, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { LifeBuoy, Search, UserRound } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { useDialogFocus } from "./Modal";
import type { NavGroup } from "./navigation";

interface Result {
  id: string;
  section: string;
  label: string;
  detail?: string;
  to: string;
  icon: ReactNode;
}

/**
 * Global search (Ctrl+K). Pages come from the role's navigation; identities and
 * tickets come from the API's own search, so results respect server-side scoping.
 */
export function CommandPalette({ groups, onClose }: { groups: NavGroup[]; onClose: () => void }) {
  const { can } = useAuth();
  const navigate = useNavigate();
  const dialog = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const listId = useId();
  const [query, setQuery] = useState("");
  const [remote, setRemote] = useState<Result[]>([]);
  const [searching, setSearching] = useState(false);
  const [active, setActive] = useState(0);
  useDialogFocus(dialog, onClose, input);

  const pages = useMemo<Result[]>(() => {
    const q = query.trim().toLowerCase();
    return groups
      .flatMap((g) => g.items.map((item) => ({ g, item })))
      .filter(({ g, item }) => !q || `${item.label} ${g.label} ${item.keywords ?? ""}`.toLowerCase().includes(q))
      .map(({ g, item }) => ({ id: `page:${item.to}`, section: "Pages", label: item.label, detail: g.label, to: item.to, icon: item.icon }));
  }, [groups, query]);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setRemote([]);
      setSearching(false);
      return;
    }
    setSearching(true);
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      const lookups: Promise<Result[]>[] = [];
      if (can("employee:read_all")) {
        lookups.push(
          api
            .employees({ search: q, limit: 5 })
            .then((r) =>
              r.items.map((e) => ({
                id: `emp:${e.id}`,
                section: "Identities",
                label: e.name,
                detail: `${e.employee_number} · ${e.job_title}`,
                to: `/identities/${e.id}`,
                icon: <UserRound className="h-4 w-4" />,
              })),
            )
            .catch(() => []),
        );
      }
      lookups.push(
        api
          .tickets({ search: q, limit: 5 })
          .then((r) =>
            r.items.map((t) => ({
              id: `ticket:${t.id}`,
              section: "Tickets",
              label: t.ticket_number,
              detail: t.short_description ?? t.category,
              to: `/tickets/${t.id}`,
              icon: <LifeBuoy className="h-4 w-4" />,
            })),
          )
          .catch(() => []),
      );
      const found = (await Promise.all(lookups)).flat();
      if (!cancelled) {
        setRemote(found);
        setSearching(false);
      }
    }, 250);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
    // `can` only changes with the user, which cannot change while the palette is open.
  }, [query]);

  const results = useMemo(() => [...pages, ...remote], [pages, remote]);
  useEffect(() => setActive(0), [query]);

  function go(r: Result) {
    onClose();
    navigate(r.to);
  }

  function onKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => Math.min(results.length - 1, i + 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => Math.max(0, i - 1));
    } else if (e.key === "Enter" && results[active]) {
      e.preventDefault();
      go(results[active]);
    }
  }

  const sections = results.reduce<{ name: string; rows: { r: Result; i: number }[] }[]>((acc, r, i) => {
    const last = acc[acc.length - 1];
    if (last && last.name === r.section) last.rows.push({ r, i });
    else acc.push({ name: r.section, rows: [{ r, i }] });
    return acc;
  }, []);

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 p-4 pt-[12vh]" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={dialog} role="dialog" aria-modal="true" aria-label="Search" className="w-full max-w-xl overflow-hidden rounded-xl border border-slate-200 bg-white shadow-overlay">
        <div className="flex items-center gap-2 border-b border-slate-200 px-4">
          <Search className="h-4 w-4 text-slate-500" aria-hidden />
          <input
            ref={input}
            role="combobox"
            aria-expanded="true"
            aria-controls={listId}
            aria-activedescendant={results[active] ? `${listId}-${active}` : undefined}
            aria-autocomplete="list"
            aria-label="Search pages, identities and tickets"
            placeholder={can("employee:read_all") ? "Search pages, identities and tickets" : "Search pages and your tickets"}
            className="h-12 flex-1 bg-transparent text-sm text-slate-900 placeholder:text-slate-500 focus:outline-none"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKeyDown}
          />
          <kbd className="rounded border border-slate-300 px-1.5 font-mono text-xs text-slate-600">Esc</kbd>
        </div>
        <ul id={listId} role="listbox" aria-label="Results" className="max-h-[50vh] overflow-y-auto py-2">
          {sections.map((section) => (
            <li key={section.name} role="presentation">
              <div role="group" aria-labelledby={`${listId}-${section.name}`}>
                <div id={`${listId}-${section.name}`} role="presentation" className="px-4 pb-1 pt-2 text-xs font-semibold uppercase tracking-wider text-slate-600">
                  {section.name}
                </div>
                {section.rows.map(({ r, i }) => (
                  <div
                    key={r.id}
                    id={`${listId}-${i}`}
                    role="option"
                    aria-selected={i === active}
                    onMouseMove={() => setActive(i)}
                    onClick={() => go(r)}
                    className={`mx-2 flex cursor-pointer items-center gap-3 rounded-md px-3 py-2 text-sm ${i === active ? "bg-sky-50 text-sky-800" : "text-slate-700"}`}
                  >
                    <span className="text-slate-500" aria-hidden>
                      {r.icon}
                    </span>
                    <span className="font-medium">{r.label}</span>
                    {r.detail && <span className="truncate text-slate-600">{r.detail}</span>}
                  </div>
                ))}
              </div>
            </li>
          ))}
          {results.length === 0 && !searching && <li role="presentation" className="px-4 py-6 text-center text-sm text-slate-600">No matches.</li>}
          {searching && <li role="presentation" className="px-4 py-2 text-sm text-slate-600">Searching…</li>}
        </ul>
      </div>
    </div>
  );
}
