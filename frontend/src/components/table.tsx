import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";

export type SortDir = "asc" | "desc";

/** Client-side sorting for tables whose rows are already loaded. */
export function useSort<T, K extends string>(rows: T[], accessors: Record<K, (row: T) => string | number | null | undefined>, initial?: { key: K; dir: SortDir }) {
  const [sort, setSort] = useState<{ key: K; dir: SortDir } | null>(initial ?? null);
  const sorted = useMemo(() => {
    if (!sort) return rows;
    const get = accessors[sort.key];
    const factor = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => {
      const x = get(a);
      const y = get(b);
      if (x === y) return 0;
      if (x === null || x === undefined) return 1;
      if (y === null || y === undefined) return -1;
      return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y))) * factor;
    });
    // accessors are expected to be stable per render of the same table
  }, [rows, sort]);
  const toggle = (key: K) =>
    setSort((s) => (s?.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "asc" }));
  return { rows: sorted, sort, toggle };
}

/** Column header with a real button and aria-sort, so sorting works by keyboard and screen reader. */
export function SortableHeader<K extends string>({
  label,
  column,
  sort,
  onToggle,
  align = "left",
}: {
  label: string;
  column: K;
  sort: { key: K; dir: SortDir } | null;
  onToggle: (key: K) => void;
  align?: "left" | "right";
}) {
  const active = sort?.key === column;
  const Icon = !active ? ArrowUpDown : sort.dir === "asc" ? ArrowUp : ArrowDown;
  return (
    <th scope="col" className={`th ${align === "right" ? "text-right" : ""}`} aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" onClick={() => onToggle(column)} className={`inline-flex items-center gap-1 uppercase tracking-wider hover:text-slate-900 ${active ? "text-slate-900" : ""}`}>
        {label}
        <Icon className="h-3.5 w-3.5" aria-hidden />
      </button>
    </th>
  );
}
