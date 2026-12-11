import { FormEvent, useState } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { ErrorBanner } from "../components/ui";

/** Seeded local accounts (public in this repo by design). Shown only in development builds. */
const DEMO_ACCOUNTS = [
  { role: "Administrator", email: "admin@identia.local", password: "Admin-Demo-2026!" },
  { role: "IAM Analyst", email: "analyst@identia.local", password: "Analyst-Demo-2026!" },
  { role: "Manager", email: "manager@identia.local", password: "Manager-Demo-2026!" },
  { role: "Employee", email: "employee@identia.local", password: "Employee-Demo-2026!" },
];

export function LoginPage() {
  const { user, login } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const from = (location.state as { from?: string } | null)?.from ?? "/";
  if (user) return <Navigate to={from} replace />;

  async function signIn(address: string, secret: string) {
    setBusy(true);
    setError(null);
    try {
      await login(address, secret);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    void signIn(email, password);
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-nav p-4">
      <form
        onSubmit={submit}
        className="w-full max-w-sm space-y-4 rounded-xl border border-slate-200 bg-white p-8 shadow-overlay"
        aria-label="Sign in"
      >
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-7 w-7 text-sky-600" aria-hidden />
          <div>
            <div className="text-lg font-bold">IDENTIA AI</div>
            <div className="text-xs text-slate-600">IAM simulation — synthetic data only</div>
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
        {import.meta.env.DEV ? (
          <div className="border-t border-slate-200 pt-4">
            <p className="mb-2 text-xs font-medium text-slate-600">Quick sign-in (local demo accounts)</p>
            <div className="grid grid-cols-2 gap-2">
              {DEMO_ACCOUNTS.map((a) => (
                <button
                  key={a.email}
                  type="button"
                  className="btn-secondary justify-center text-xs"
                  disabled={busy}
                  onClick={() => {
                    setEmail(a.email);
                    setPassword(a.password);
                    void signIn(a.email, a.password);
                  }}
                >
                  {a.role}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-600">
            Local demo accounts are listed in <code>docs/security.md</code>.
          </p>
        )}
      </form>
    </div>
  );
}
