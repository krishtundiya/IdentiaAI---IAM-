import { useState } from "react";
import type { Bucket } from "../api/types";
import { EmptyState } from "./ui";

/**
 * Single-series horizontal bar chart. One hue (magnitude only), labels in text ink,
 * value shown at the bar end, native tooltip on hover, and a table view toggle so the
 * numbers are never available through colour or geometry alone.
 */
export function BarChart({ title, data }: { title: string; data: Bucket[] }) {
  const [asTable, setAsTable] = useState(false);
  const max = Math.max(1, ...data.map((d) => d.count));
  const total = data.reduce((s, d) => s + d.count, 0);

  return (
    <figure className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <figcaption className="mb-4 flex items-center justify-between">
        <span className="text-sm font-semibold text-slate-700">{title}</span>
        <button
          className="text-xs font-medium text-sky-700 hover:underline"
          onClick={() => setAsTable((v) => !v)}
        >
          {asTable ? "Show chart" : "Show table"}
        </button>
      </figcaption>
      {data.length === 0 ? (
        <EmptyState message="No records yet." />
      ) : asTable ? (
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500">
              <th scope="col" className="pb-1 font-medium">Category</th>
              <th scope="col" className="pb-1 text-right font-medium">Count</th>
            </tr>
          </thead>
          <tbody>
            {data.map((d) => (
              <tr key={d.label} className="border-t border-slate-100">
                <td className="py-1 capitalize">{d.label.replace(/_/g, " ")}</td>
                <td className="py-1 text-right tabular-nums">{d.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <ul className="space-y-2" aria-label={title}>
          {data.map((d) => (
            <li
              key={d.label}
              className="grid grid-cols-[8.5rem_1fr_2.5rem] items-center gap-3 rounded px-1 text-sm hover:bg-slate-50"
              title={`${d.label}: ${d.count} (${Math.round((d.count / total) * 100)}%)`}
            >
              <span className="truncate capitalize text-slate-600">
                {d.label.replace(/_/g, " ")}
              </span>
              <span className="h-3 rounded-r bg-slate-100">
                <span
                  className="block h-3 rounded-r bg-sky-600"
                  style={{ width: `${(d.count / max) * 100}%` }}
                />
              </span>
              <span className="text-right tabular-nums text-slate-900">{d.count}</span>
            </li>
          ))}
        </ul>
      )}
    </figure>
  );
}
