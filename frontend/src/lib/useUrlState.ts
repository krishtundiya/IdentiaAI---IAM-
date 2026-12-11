import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";

/**
 * A string value kept in the page address (?key=value), so filtered views can be
 * linked to, bookmarked and restored with the back button. Empty or default values
 * are removed from the address.
 */
export function useUrlState<T extends string>(key: string, fallback: T, allowed?: readonly T[]): [T, (value: T) => void] {
  const [params, setParams] = useSearchParams();
  const raw = params.get(key);
  const value = raw !== null && (!allowed || (allowed as readonly string[]).includes(raw)) ? (raw as T) : fallback;

  const set = useCallback(
    (next: T) => {
      setParams(
        (current) => {
          const updated = new URLSearchParams(current);
          if (!next || next === fallback) updated.delete(key);
          else updated.set(key, next);
          return updated;
        },
        { replace: true },
      );
    },
    [key, fallback, setParams],
  );
  return [value, set];
}

/** True when the address asks to open a "new" form (?new=1), e.g. from a dashboard shortcut. */
export function useOpenNewFromUrl(): [boolean, () => void] {
  const [params, setParams] = useSearchParams();
  const clear = useCallback(
    () =>
      setParams(
        (current) => {
          const updated = new URLSearchParams(current);
          updated.delete("new");
          return updated;
        },
        { replace: true },
      ),
    [setParams],
  );
  return [params.get("new") === "1", clear];
}
