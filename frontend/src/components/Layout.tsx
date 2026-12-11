import { ReactNode, useEffect, useMemo, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { Bell, ChevronRight, KeyRound, LogOut, Menu, Monitor, Moon, PanelLeftClose, PanelLeftOpen, Search, ShieldCheck, Sun, UserRound } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { useAttention } from "../api/useAttention";
import { useTheme, ThemeChoice } from "../theme/ThemeContext";
import { ChangePasswordDialog } from "./ChangePasswordDialog";
import { CommandPalette } from "./CommandPalette";
import { Drawer } from "./Modal";
import { breadcrumbsFor, buildNavigation, NavGroup } from "./navigation";
import { Popover } from "./Popover";

const COLLAPSE_KEY = "identia.sidebar.collapsed";

function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-2.5 rounded-md text-nav-fg">
      <ShieldCheck className="h-6 w-6 shrink-0 text-sky-400" aria-hidden />
      <span className={compact ? "sr-only" : "leading-tight"}>
        <span className="block text-sm font-bold tracking-wide">IDENTIA AI</span>
        <span className="block text-[11px] text-nav-muted">Identity &amp; access management</span>
      </span>
    </Link>
  );
}

function NavList({ groups, collapsed = false, onNavigate }: { groups: NavGroup[]; collapsed?: boolean; onNavigate?: () => void }) {
  return (
    <div className="space-y-5">
      {groups.map((group) => (
        <div key={group.label}>
          <p className={collapsed ? "sr-only" : "mb-1 px-3 text-[11px] font-semibold uppercase tracking-wider text-nav-muted"}>{group.label}</p>
          <ul className="space-y-0.5">
            {group.items.map((item) => (
              <li key={item.to}>
                <NavLink
                  to={item.to}
                  end={item.end}
                  onClick={onNavigate}
                  title={collapsed ? item.label : undefined}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${collapsed ? "justify-center" : ""} ${
                      isActive ? "bg-nav-active text-nav-fg" : "text-nav-muted hover:bg-nav-active hover:text-nav-fg"
                    }`
                  }
                >
                  {({ isActive }) => (
                    <>
                      <span className={isActive ? "text-sky-400" : ""} aria-hidden>
                        {item.icon}
                      </span>
                      <span className={collapsed ? "sr-only" : "truncate"}>{item.label}</span>
                    </>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function Breadcrumbs({ groups }: { groups: NavGroup[] }) {
  const { pathname } = useLocation();
  const crumbs = breadcrumbsFor(pathname, groups);
  if (crumbs.length === 0) return null;
  return (
    <nav aria-label="Breadcrumb" className="hidden min-w-0 lg:block">
      <ol className="flex items-center gap-1 text-sm text-slate-600">
        {crumbs.map((c, i) => {
          const last = i === crumbs.length - 1;
          return (
            <li key={`${c.label}-${i}`} className="flex min-w-0 items-center gap-1">
              {i > 0 && <ChevronRight className="h-3.5 w-3.5 shrink-0 text-slate-500" aria-hidden />}
              {c.to && !last ? (
                <Link to={c.to} className="truncate hover:text-slate-900 hover:underline">
                  {c.label}
                </Link>
              ) : (
                <span className={`truncate ${last ? "font-medium text-slate-900" : ""}`} aria-current={last ? "page" : undefined}>
                  {c.label}
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function Notifications() {
  const { items, total, loading, refresh } = useAttention();
  const label = total > 0 ? `Notifications, ${total} ${total === 1 ? "item needs" : "items need"} attention` : "Notifications";
  return (
    <Popover
      buttonLabel={label}
      panelLabel="Notifications"
      onOpen={() => void refresh()}
      buttonClassName="relative inline-flex h-10 w-10 items-center justify-center rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
      button={
        <>
          <Bell className="h-4 w-4" aria-hidden />
          {total > 0 && (
            <span aria-hidden className="absolute -right-1 -top-1 min-w-[1.25rem] rounded-full bg-rose-600 px-1 text-center text-[11px] font-semibold leading-5 text-white">
              {total > 99 ? "99+" : total}
            </span>
          )}
        </>
      }
    >
      {(close) => (
        <div>
          <div className="border-b border-slate-200 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-900">Needs your attention</h2>
            <p className="text-xs text-slate-600">Live counts from your work queues.</p>
          </div>
          {items.length === 0 ? (
            <p className="px-4 py-6 text-center text-sm text-slate-600">{loading ? "Checking…" : "Nothing is waiting for you."}</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {items.map((item) => (
                <li key={item.id}>
                  <Link to={item.to} onClick={close} className="flex items-baseline gap-2 px-4 py-3 text-sm text-slate-700 hover:bg-slate-50">
                    <span className="font-semibold tabular-nums text-slate-900">{item.count}</span>
                    <span>{item.label}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Popover>
  );
}

const THEMES: { id: ThemeChoice; label: string; icon: ReactNode }[] = [
  { id: "light", label: "Light", icon: <Sun className="h-4 w-4" aria-hidden /> },
  { id: "dark", label: "Dark", icon: <Moon className="h-4 w-4" aria-hidden /> },
  { id: "system", label: "System", icon: <Monitor className="h-4 w-4" aria-hidden /> },
];

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join("");
}

function ProfileMenu() {
  const { user, logout } = useAuth();
  const { choice, setChoice } = useTheme();
  const [changing, setChanging] = useState(false);
  if (!user) return null;
  return (
    <>
    <Popover
      panelLabel="Account"
      buttonClassName="flex h-10 items-center gap-2 rounded-md border border-slate-300 bg-white pl-1 pr-2 text-sm text-slate-900 hover:bg-slate-50"
      button={
        <>
          <span aria-hidden className="flex h-8 w-8 items-center justify-center rounded-full bg-sky-100 text-xs font-bold text-sky-900">
            {initials(user.full_name)}
          </span>
          <span className="sr-only">Account menu: </span>
          <span className="sr-only text-left leading-tight sm:not-sr-only sm:block">
            <span className="block max-w-[10rem] truncate font-medium">{user.full_name}</span>
            <span className="block text-xs text-slate-600">{user.role}</span>
          </span>
        </>
      }
    >
      {(close) => (
        <div className="text-sm">
          <div className="border-b border-slate-200 px-4 py-3">
            <p className="font-semibold text-slate-900">{user.full_name}</p>
            <p className="truncate text-slate-600">{user.email}</p>
            <p className="mt-1 text-xs text-slate-600">Role: {user.role}</p>
          </div>
          {user.employee_id && (
            <Link to={`/identities/${user.employee_id}`} onClick={close} className="flex items-center gap-2 px-4 py-2.5 text-slate-700 hover:bg-slate-50">
              <UserRound className="h-4 w-4" aria-hidden /> My identity profile
            </Link>
          )}
          <fieldset className="border-t border-slate-200 px-4 py-3">
            <legend className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-600">Theme</legend>
            <div className="grid grid-cols-3 gap-1 rounded-md bg-slate-100 p-1">
              {THEMES.map((t) => (
                <label
                  key={t.id}
                  className={`flex cursor-pointer items-center justify-center gap-1.5 rounded px-2 py-1.5 text-xs font-medium has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-sky-600 ${
                    choice === t.id ? "bg-white text-slate-900 shadow-sm" : "text-slate-700"
                  }`}
                >
                  <input type="radio" name="theme" value={t.id} checked={choice === t.id} onChange={() => setChoice(t.id)} className="sr-only" />
                  {t.icon}
                  {t.label}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="border-t border-slate-200 p-2">
            <button
              type="button"
              onClick={() => {
                close();
                setChanging(true);
              }}
              className="flex w-full items-center gap-2 rounded-md px-2 py-2 text-left text-slate-700 hover:bg-slate-50"
            >
              <KeyRound className="h-4 w-4" aria-hidden /> Change password
            </button>
            <button type="button" onClick={() => void logout()} className="flex w-full items-center gap-2 rounded-md px-2 py-2 text-left text-slate-700 hover:bg-slate-50">
              <LogOut className="h-4 w-4" aria-hidden /> Sign out
            </button>
          </div>
          <p className="border-t border-slate-200 px-4 py-2 text-xs text-slate-600">Simulation · synthetic data only</p>
        </div>
      )}
    </Popover>
    {changing && <ChangePasswordDialog onClose={() => setChanging(false)} />}
    </>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  const { user, can } = useAuth();
  const { pathname } = useLocation();
  // `can` is derived from the user, so the user is the only real dependency.
  const groups = useMemo(() => buildNavigation(user, can), [user]);
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return localStorage.getItem(COLLAPSE_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);

  useEffect(() => {
    try {
      localStorage.setItem(COLLAPSE_KEY, collapsed ? "1" : "0");
    } catch {
      /* preference not persisted */
    }
  }, [collapsed]);

  useEffect(() => setMobileOpen(false), [pathname]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="flex min-h-screen bg-canvas text-slate-900">
      <a href="#main" className="sr-only z-50 rounded-md bg-white px-3 py-2 text-sm font-medium text-sky-700 focus:not-sr-only focus:fixed focus:left-2 focus:top-2">
        Skip to main content
      </a>

      <aside aria-label="Sidebar" className={`hidden shrink-0 flex-col bg-nav lg:flex ${collapsed ? "w-[4.5rem]" : "w-64"}`}>
        <div className={`flex h-16 items-center border-b border-nav-border ${collapsed ? "justify-center px-2" : "px-5"}`}>
          <Brand compact={collapsed} />
        </div>
        <nav aria-label="Main" className="flex-1 overflow-y-auto p-3">
          <NavList groups={groups} collapsed={collapsed} />
        </nav>
        <div className="border-t border-nav-border p-3">
          <button
            type="button"
            onClick={() => setCollapsed((v) => !v)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            className={`flex w-full items-center gap-3 rounded-md px-3 py-2 text-sm font-medium text-nav-muted hover:bg-nav-active hover:text-nav-fg ${collapsed ? "justify-center" : ""}`}
          >
            {collapsed ? <PanelLeftOpen className="h-4 w-4" aria-hidden /> : <PanelLeftClose className="h-4 w-4" aria-hidden />}
            {!collapsed && <span>Collapse</span>}
          </button>
        </div>
      </aside>

      {mobileOpen && (
        <Drawer title="Navigation" side="left" onClose={() => setMobileOpen(false)} hideTitle>
          <div className="flex h-full flex-col bg-nav">
            <div className="flex h-16 items-center border-b border-nav-border px-5">
              <Brand />
            </div>
            <nav aria-label="Main" className="flex-1 overflow-y-auto p-3">
              <NavList groups={groups} onNavigate={() => setMobileOpen(false)} />
            </nav>
          </div>
        </Drawer>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-slate-200 bg-white px-4 md:px-6">
          <button type="button" className="btn-ghost lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open navigation" aria-expanded={mobileOpen}>
            <Menu className="h-5 w-5" aria-hidden />
          </button>
          <Breadcrumbs groups={groups} />
          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSearchOpen(true)}
              className="flex h-10 items-center gap-2 rounded-md border border-slate-300 bg-slate-50 px-3 text-sm text-slate-600 hover:bg-slate-100 sm:w-64"
            >
              <Search className="h-4 w-4" aria-hidden />
              <span className="sr-only flex-1 text-left sm:not-sr-only">Search…</span>
              <kbd className="sr-only rounded border border-slate-300 px-1.5 font-mono text-xs text-slate-600 sm:not-sr-only">Ctrl K</kbd>
            </button>
            <Notifications />
            <ProfileMenu />
          </div>
        </header>
        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1400px] flex-1 p-4 focus:outline-none md:p-6">
          {children}
        </main>
      </div>

      {searchOpen && <CommandPalette groups={groups} onClose={() => setSearchOpen(false)} />}
    </div>
  );
}
