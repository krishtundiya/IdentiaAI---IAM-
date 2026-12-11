import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, setAuthToken, setUnauthorizedHandler } from "../api/client";
import type { User } from "../api/types";
import { can, Permission } from "./permissions";

// The token is kept in sessionStorage (per browser tab, cleared when the tab closes)
// so a page refresh does not log the user out. Trade-off documented in docs/security.md.
const STORAGE_KEY = "identia.session";

interface AuthState {
  user: User | null;
  ready: boolean;
  /** True after an explicit sign-out, so the next sign-in starts at the home page. */
  signedOut: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  /** Change your own password. Other sessions end; this tab keeps working with a new token. */
  changePassword: (current: string, next: string) => Promise<void>;
  can: (permission: Permission) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [signedOut, setSignedOut] = useState(false);

  const clear = useCallback(() => {
    sessionStorage.removeItem(STORAGE_KEY);
    setAuthToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(clear);
    const token = sessionStorage.getItem(STORAGE_KEY);
    if (!token) {
      setReady(true);
      return;
    }
    setAuthToken(token);
    api
      .me()
      .then(setUser)
      .catch(clear)
      .finally(() => setReady(true));
    return () => setUnauthorizedHandler(null);
  }, [clear]);

  const login = useCallback(async (email: string, password: string) => {
    const result = await api.login(email, password);
    sessionStorage.setItem(STORAGE_KEY, result.access_token);
    setSignedOut(false);
    setAuthToken(result.access_token);
    setUser(result.user);
  }, []);

  const changePassword = useCallback(async (current: string, next: string) => {
    const result = await api.changePassword(current, next);
    sessionStorage.setItem(STORAGE_KEY, result.access_token);
    setAuthToken(result.access_token);
    setUser(result.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setSignedOut(true);
      clear();
    }
  }, [clear]);

  return (
    <AuthContext.Provider
      value={{ user, ready, signedOut, login, logout, changePassword, can: (p) => can(user?.role, p) }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
