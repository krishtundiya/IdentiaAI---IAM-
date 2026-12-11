import { FormEvent, useState } from "react";
import { useAuth } from "../auth/AuthContext";
import { Modal } from "./Modal";
import { useToast } from "./Toast";

const MIN_LENGTH = 12;

/** Change your own password. The backend enforces the same rules and ends other sessions. */
export function ChangePasswordDialog({ onClose }: { onClose: () => void }) {
  const { changePassword } = useAuth();
  const { notify } = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const tooShort = next.length > 0 && next.length < MIN_LENGTH;
  const mismatch = confirm.length > 0 && confirm !== next;
  const valid = current.length > 0 && next.length >= MIN_LENGTH && confirm === next;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!valid) return;
    setBusy(true);
    setError(null);
    try {
      await changePassword(current, next);
      notify("Password changed. Your other sessions have been signed out.");
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Password change failed");
      setBusy(false);
    }
  }

  return (
    <Modal
      title="Change password"
      description={`Use at least ${MIN_LENGTH} characters, and not your email name. Other signed-in sessions will end.`}
      onClose={() => !busy && onClose()}
      footer={
        <>
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="submit" form="change-password" className="btn-primary" disabled={!valid || busy}>
            {busy ? "Saving..." : "Change password"}
          </button>
        </>
      }
    >
      <form id="change-password" className="mt-4 space-y-3 text-sm" onSubmit={submit} aria-label="Change password">
        <label className="block">
          <span className="font-medium text-slate-700">Current password</span>
          <input className="input mt-1" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        </label>
        <div>
          <label className="block">
            <span className="font-medium text-slate-700">New password</span>
            <input
              className="input mt-1"
              type="password"
              autoComplete="new-password"
              value={next}
              aria-invalid={tooShort}
              aria-describedby="new-password-hint"
              onChange={(e) => setNext(e.target.value)}
            />
          </label>
          <p id="new-password-hint" className={`mt-1 text-xs ${tooShort ? "text-rose-700" : "text-slate-600"}`}>
            {next.length} of at least {MIN_LENGTH} characters
          </p>
        </div>
        <div>
          <label className="block">
            <span className="font-medium text-slate-700">Confirm new password</span>
            <input
              className="input mt-1"
              type="password"
              autoComplete="new-password"
              value={confirm}
              aria-invalid={mismatch}
              aria-describedby={mismatch ? "confirm-password-error" : undefined}
              onChange={(e) => setConfirm(e.target.value)}
            />
          </label>
          {mismatch && (
            <p id="confirm-password-error" className="mt-1 text-xs text-rose-700">
              The passwords do not match.
            </p>
          )}
        </div>
        {error && (
          <p role="alert" className="rounded-md bg-rose-50 px-3 py-2 text-rose-800">
            {error}
          </p>
        )}
      </form>
    </Modal>
  );
}
