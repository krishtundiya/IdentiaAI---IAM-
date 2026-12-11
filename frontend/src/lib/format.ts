/** Shared date and label formatting so every page shows values the same way. */

const DATE = new Intl.DateTimeFormat(undefined, { year: "numeric", month: "short", day: "numeric" });
const DATE_TIME = new Intl.DateTimeFormat(undefined, {
  year: "numeric",
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

function parse(value: string | Date | null | undefined): Date | null {
  if (!value) return null;
  const d = value instanceof Date ? value : new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function formatDate(value: string | Date | null | undefined, fallback = "—"): string {
  const d = parse(value);
  return d ? DATE.format(d) : fallback;
}

export function formatDateTime(value: string | Date | null | undefined, fallback = "—"): string {
  const d = parse(value);
  return d ? DATE_TIME.format(d) : fallback;
}

/** "in_progress" -> "In progress" */
export function humanize(value: string): string {
  const s = value.replace(/_/g, " ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}
