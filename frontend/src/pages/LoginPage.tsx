import { FormEvent, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { ErrorBanner } from "../components/ui";

export function LoginPage() {
  const { user, login } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const from = (location.state as { from?: string } | null)?.from ?? "/";
  if (user) return <Navigate to={from} replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-900 p-4">
      <form
        onSubmit={submit}
        className="w-full max-w-sm space-y-4 rounded-lg bg-white p-8 shadow-xl"
        aria-label="Sign in"
      >
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-7 w-7 text-sky-600" />
          <div>
            <div className="text-lg font-bold">IDENTIA AI</div>
            <div className="text-xs text-slate-500">IAM simulation — synthetic data only</div>
          </div>
        </div>
        <label className="block text-sm">
          <span className="font-medium text-slate-700">Email</span>
          <input
            className="input mt-1"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label className="block text-sm">
          <span className="font-medium text-slate-700">Password</span>
          <input
            className="input mt-1"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {error && <ErrorBanner message={error} />}
        <button type="submit" className="btn-primary w-full justify-center" disabled={busy}>
          {busy ? "Signing in..." : "Sign in"}
        </button>
        <p className="text-xs text-slate-500">
          Local demo accounts are listed in <code>docs/security.md</code>.
        </p>
      </form>
    </div>
  );
}
