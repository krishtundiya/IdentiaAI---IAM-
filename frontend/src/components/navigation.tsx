import { ReactNode } from "react";
import {
  Activity,
  AppWindow,
  BookOpen,
  CheckSquare,
  FileText,
  GitBranch,
  LayoutDashboard,
  LifeBuoy,
  Server,
  Settings,
  ShieldCheck,
  UserRound,
  Users,
} from "lucide-react";
import type { User } from "../api/types";
import type { Permission } from "../auth/permissions";

export interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  /** Exact match only (the dashboard), otherwise any path under `to` is active. */
  end?: boolean;
  /** Words the command palette also matches. */
  keywords?: string;
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

type Can = (p: Permission) => boolean;
const icon = "h-4 w-4 shrink-0";

/**
 * Navigation grouped by IAM function. Labels follow what the signed-in role can
 * actually do (an employee sees "My access requests", not an admin console).
 * Hiding an entry is a convenience only: the API enforces every permission.
 */
export function buildNavigation(user: User | null, can: Can): NavGroup[] {
  const staff = can("dashboard:view");
  const groups: NavGroup[] = [
    {
      label: "Overview",
      items: [{ to: "/", end: true, label: staff ? "Dashboard" : "Home", icon: <LayoutDashboard className={icon} />, keywords: "home overview" }],
    },
    {
      label: "Identities",
      items: [
        can("employee:read_all")
          ? { to: "/identities", label: "Identities", icon: <Users className={icon} />, keywords: "employees people directory" }
          : user?.employee_id
            ? { to: `/identities/${user.employee_id}`, label: "My profile", icon: <UserRound className={icon} />, keywords: "my access groups" }
            : null,
        can("directory:manage")
          ? { to: "/directory", label: "Directory", icon: <Server className={icon} />, keywords: "active directory accounts groups ou" }
          : null,
        can("workflow:manage")
          ? { to: "/workflows", label: "Joiner · mover · leaver", icon: <GitBranch className={icon} />, keywords: "jml lifecycle workflows onboarding offboarding" }
          : null,
      ].filter(Boolean) as NavItem[],
    },
    {
      label: "Access",
      items: [
        {
          to: "/requests",
          label: can("request:approve") ? "Access requests" : "My access requests",
          icon: <CheckSquare className={icon} />,
          keywords: "approvals roles entitlements request access",
        },
        ...(can("employee:read_all")
          ? [{ to: "/applications", label: "Applications", icon: <AppWindow className={icon} />, keywords: "catalogue groups entitlements systems" }]
          : []),
      ],
    },
    {
      label: "Governance",
      items: can("certification:review")
        ? [
            {
              to: "/governance",
              label: can("certification:manage") ? "Certifications & SoD" : "Access reviews",
              icon: <ShieldCheck className={icon} />,
              keywords: "certification campaigns reviews separation of duties sod",
            },
          ]
        : [],
    },
    {
      label: "Service",
      items: [
        {
          to: "/tickets",
          label: can("ticket:process") ? "Tickets" : "My help tickets",
          icon: <LifeBuoy className={icon} />,
          keywords: "incidents support help service desk",
        },
        { to: "/knowledge", label: "Knowledge base", icon: <BookOpen className={icon} />, keywords: "sop procedures assistant" },
      ],
    },
    {
      label: "Security",
      items: [
        can("security:analytics")
          ? { to: "/analytics", label: "Risk analytics", icon: <Activity className={icon} />, keywords: "risk findings excessive access" }
          : null,
        can("report:view")
          ? { to: "/audit", label: can("report:view_all") ? "Audit & reports" : "Reports", icon: <FileText className={icon} />, keywords: "audit log reports export" }
          : null,
      ].filter(Boolean) as NavItem[],
    },
    {
      label: "Administration",
      items: can("user:admin")
        ? [{ to: "/admin", label: "Administration", icon: <Settings className={icon} />, keywords: "users settings simulation connectors" }]
        : [],
    },
  ];
  return groups.filter((g) => g.items.length > 0);
}

export function isActive(item: NavItem, pathname: string): boolean {
  if (item.end) return pathname === item.to;
  return pathname === item.to || pathname.startsWith(`${item.to}/`);
}

/** Labels for detail pages, by path pattern, used as the last breadcrumb. */
const DETAIL_LABELS: [RegExp, string][] = [
  [/^\/identities\/new$/, "New identity"],
  [/^\/identities\/\d+\/edit$/, "Edit identity"],
  [/^\/identities\/\d+$/, "Identity profile"],
  [/^\/tickets\/\d+$/, "Ticket details"],
  [/^\/workflows\/\d+$/, "Workflow details"],
  [/^\/directory\/users\/\d+$/, "Directory account"],
  [/^\/requests\/\d+$/, "Request details"],
  [/^\/governance\/campaigns\/\d+$/, "Campaign"],
  [/^\/analytics\/identities\/\d+$/, "Identity risk"],
];

export interface Crumb {
  label: string;
  to?: string;
}

/** Group › Section › Detail, from the current path and the role's navigation. */
export function breadcrumbsFor(pathname: string, groups: NavGroup[]): Crumb[] {
  let match: { group: NavGroup; item: NavItem } | null = null;
  for (const group of groups) {
    for (const item of group.items) {
      if (isActive(item, pathname) && (!match || item.to.length > match.item.to.length)) match = { group, item };
    }
  }
  if (!match) return [];
  const crumbs: Crumb[] = [{ label: match.group.label }];
  if (pathname === match.item.to) {
    crumbs.push({ label: match.item.label });
    return crumbs;
  }
  crumbs.push({ label: match.item.label, to: match.item.to });
  const detail = DETAIL_LABELS.find(([re]) => re.test(pathname));
  if (detail) crumbs.push({ label: detail[1] });
  return crumbs;
}
