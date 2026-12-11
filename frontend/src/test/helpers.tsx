import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../auth/AuthContext";
import { ToastProvider } from "../components/Toast";
import { ThemeProvider } from "../theme/ThemeContext";

type Handler = (url: string, init?: RequestInit) => unknown;

/** Route fetch calls to handlers keyed by "METHOD /path" prefix. */
export function mockApi(routes: Record<string, Handler>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input).replace(/^https?:\/\/[^/]+\/api\/v1/, "");
    const method = (init?.method ?? "GET").toUpperCase();
    const key = Object.keys(routes)
      .filter((k) => {
        const [m, p] = k.split(" ");
        return m === method && url.startsWith(p);
      })
      .sort((a, b) => b.length - a.length)[0];
    if (!key) return new Response(JSON.stringify({ message: "not mocked" }), { status: 404 });
    const result = routes[key](url, init);
    if (result instanceof Response) return result;
    return new Response(JSON.stringify(result), { status: 200 });
  });
}

export const analyst = {
  id: 2,
  email: "analyst@identia.local",
  full_name: "Synthetic IAM Analyst",
  role: "IAM Analyst",
  employee_id: null,
  is_active: true,
};

export const employeeUser = {
  id: 4,
  email: "employee@identia.local",
  full_name: "Synthetic Employee",
  role: "Employee",
  employee_id: 8,
  is_active: true,
};

export function renderApp(path: string, { loggedInAs }: { loggedInAs?: object } = {}) {
  if (loggedInAs) sessionStorage.setItem("identia.session", "test-token");
  return render(
    <ThemeProvider>
      <ToastProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={[path]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
            <AppRoutes />
          </MemoryRouter>
        </AuthProvider>
      </ToastProvider>
    </ThemeProvider>,
  );
}
