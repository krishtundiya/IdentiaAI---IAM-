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
  Server,
  Settings,
  ShieldAlert,
  Users,
} from "lucide-react";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
}

const navItems: NavItem[] = [
  { to: "/", label: "Dashboard", icon: <LayoutDashboard className="h-4 w-4" /> },
  { to: "/identities", label: "Identity Management", icon: <Users className="h-4 w-4" /> },
  { to: "/tickets", label: "IAM Ticket Intelligence", icon: <Bot className="h-4 w-4" /> },
  { to: "/workflows", label: "JML Workflows", icon: <GitBranch className="h-4 w-4" /> },
  { to: "/directory", label: "Directory Management", icon: <Server className="h-4 w-4" /> },
  { to: "/requests", label: "Access Requests", icon: <CheckSquare className="h-4 w-4" /> },
  { to: "/governance", label: "Access Governance", icon: <ShieldAlert className="h-4 w-4" /> },
  { to: "/knowledge", label: "Knowledge Assistant", icon: <FolderKanban className="h-4 w-4" /> },
  { to: "/analytics", label: "Security Analytics", icon: <Activity className="h-4 w-4" /> },
  { to: "/audit", label: "Audit & Reports", icon: <FileText className="h-4 w-4" /> },
  { to: "/admin", label: "Administration", icon: <Settings className="h-4 w-4" /> },
];

export function Layout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="w-64 shrink-0 border-r border-slate-200 bg-slate-900 text-slate-100">
        <div className="flex h-16 items-center gap-2 border-b border-slate-800 px-5">
          <ShieldAlert className="h-6 w-6 text-sky-400" />
          <div>
            <div className="text-sm font-bold tracking-wide">IDENTIA AI</div>
            <div className="text-[11px] text-slate-400">IAM Simulation Platform</div>
          </div>
        </div>
        <nav className="space-y-1 p-3">
          {navItems.map((item) => (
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

      <div className="flex flex-1 flex-col">
        <header className="flex h-16 items-center justify-between border-b border-slate-200 bg-white px-6">
          <div className="text-sm font-medium text-slate-600">
            Enterprise IAM Simulation Environment (Synthetic Data Only)
          </div>
          <div className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-700">
            Phase 1: Foundation
          </div>
        </header>
        <main className="flex-1 p-6">{children}</main>
      </div>
    </div>
  );
}
