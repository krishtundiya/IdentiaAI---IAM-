import { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  Bot,
  CheckSquare,
  FileText,
  FolderKanban,
  GitBranch,
  LayoutDashboard,
  LogOut,
  Server,
  Settings,
  ShieldAlert,
  Users,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import type { Permission } from "../auth/permissions";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  requires?: Permission;
}

const navItems: NavItem[] = [
  { to: "/", label: "Dashboard", icon: <LayoutDashboard className="h-4 w-4" /> },
  { to: "/identities", label: "Identity Management", icon: <Users className="h-4 w-4" /> },
  { to: "/tickets", label: "IAM Ticket Intelligence", icon: <Bot className="h-4 w-4" /> },
  {
    to: "/workflows",
    label: "JML Workflows",
    icon: <GitBranch className="h-4 w-4" />,
    requires: "workflow:manage",
  },
  {
    to: "/directory",
    label: "Directory Management",
    icon: <Server className="h-4 w-4" />,
    requires: "directory:manage",
  },
  { to: "/requests", label: "Access Requests", icon: <CheckSquare className="h-4 w-4" /> },
  {
    to: "/governance",
    label: "Access Governance",
    icon: <ShieldAlert className="h-4 w-4" />,
    requires: "certification:review",
  },
  { to: "/knowledge", label: "Knowledge Assistant", icon: <FolderKanban className="h-4 w-4" /> },
  {
    to: "/analytics",
    label: "Security Analytics",
    icon: <Activity className="h-4 w-4" />,
    requires: "security:analytics",
  },
  {
    to: "/audit",
    label: "Audit & Reports",
    icon: <FileText className="h-4 w-4" />,
    requires: "report:view",
  },
  {
    to: "/admin",
    label: "Administration",
    icon: <Settings className="h-4 w-4" />,
    requires: "user:admin",
  },
];

export function Layout({ children }: { children: ReactNode }) {
  const { user, logout, can } = useAuth();
  const items = navItems.filter((i) => !i.requires || can(i.requires));

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-slate-900 text-slate-100 md:block">
        <div className="flex h-16 items-center gap-2 border-b border-slate-800 px-5">
          <ShieldAlert className="h-6 w-6 text-sky-400" />
          <div>
            <div className="text-sm font-bold tracking-wide">IDENTIA AI</div>
            <div className="text-[11px] text-slate-400">IAM Simulation Platform</div>
          </div>
        </div>
        <nav className="space-y-1 p-3" aria-label="Main">
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-sky-600 text-white"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`
              }
            >
              {item.icon}
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 md:px-6">
          <div className="truncate text-sm font-medium text-slate-600">
            Enterprise IAM Simulation (Synthetic Data Only)
          </div>
          {user && (
            <div className="flex items-center gap-3">
              <div className="text-right">
                <div className="text-sm font-medium text-slate-900">{user.full_name}</div>
                <div className="text-xs text-slate-500">{user.role}</div>
              </div>
              <button className="btn-secondary" onClick={() => logout()} aria-label="Sign out">
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          )}
        </header>
        <nav
          className="flex gap-1 overflow-x-auto border-b border-slate-200 bg-slate-900 p-2 md:hidden"
          aria-label="Main (mobile)"
        >
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `whitespace-nowrap rounded px-3 py-1.5 text-xs font-medium ${
                  isActive ? "bg-sky-600 text-white" : "text-slate-300"
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        <main className="flex-1 p-4 md:p-6">{children}</main>
      </div>
    </div>
  );
}
