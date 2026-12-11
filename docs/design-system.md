# Design system

IDENTIA AI uses one small design system for every page. It is implemented with Tailwind CSS and CSS variables, so light and dark themes share the same classes.

## Principles

- **Calm and dense.** A neutral background, white (or dark) surfaces and one blue accent for actions.
- **Colour carries meaning.** Red, orange, amber and green are used only for risk and status, and always with a text label.
- **Accessible by default.** Text meets WCAG AA (4.5:1) in both themes; every control works with the keyboard; focus is always visible.
- **Real data only.** Metrics, counts and notifications come from the API. Nothing on screen is decorative data.

## Tokens

Tokens live in [`frontend/src/index.css`](../frontend/src/index.css) as space-separated RGB values and are mapped to Tailwind colours in [`frontend/tailwind.config.js`](../frontend/tailwind.config.js).

| Token | Use | Light | Dark |
|---|---|---|---|
| `canvas` | Page background | `#F6F7F9` | `#0B1120` |
| `surface` (`bg-white`) | Cards, panels, dialogs | `#FFFFFF` | `#111827` |
| `nav` | Sidebar and sign-in background | `#0F172A` | `#080C18` |
| `slate-*` | Neutral text, borders and tints | Tailwind slate | Inverted scale |
| `sky-*` | Accent: buttons, links, selection | Blue (`#2563EB` fill, `#1D4ED8` text) | Same fill, light blue text |
| `emerald-*`, `amber-*`, `rose-*` | Success, warning, danger and risk | Tailwind values, darkened where text needs 4.5:1 | Dark tints with light text |
| `violet-*` | AI suggestions only | Tailwind violet | Dark tint with light text |

How the dark theme works: each palette keeps its meaning by shade. Shades 50–200 are backgrounds, 600 is a solid fill that carries white text, and 700 and above are text colours. The dark values follow the same rule, so a class such as `bg-rose-50 text-rose-700` is readable in both themes without page changes.

`sky` is the product accent: the class name is kept so existing pages adopt the new blue without edits.

## Type, spacing and shape

- **Font:** Inter (self-hosted through `@fontsource-variable/inter`, no external requests). Monospace for identifiers such as `INC-SYN-1001`.
- **Scale:** page title 24 px semibold, section title 16 px semibold, body 14 px, labels 12 px.
- **Spacing:** 4 px base (Tailwind's scale). Cards use 16–20 px padding and 16–24 px gaps.
- **Radius:** 6 px for inputs and chips, 12 px (`rounded-xl`) for cards, panels and dialogs.
- **Elevation:** borders first; the `shadow-overlay` shadow is used only for menus, dialogs and toasts.

## Theme

Users choose Light, Dark or System in the account menu. The choice is stored in `localStorage` (`identia.theme`). A small script in `index.html` applies it before the first paint, so pages never flash.

## Application shell

[`components/Layout.tsx`](../frontend/src/components/Layout.tsx)

- **Sidebar** grouped by IAM function: Overview, Identities, Access, Governance, Service, Security, Administration. Labels follow the role: an employee sees "My profile", "My access requests" and "My help tickets". The sidebar collapses to icons (the choice is remembered), and on phones it opens as a drawer.
- **Top bar:** breadcrumbs, global search, notifications and the account menu.
- **Global search** (`Ctrl+K` or `⌘K`): pages from the role's navigation, plus identities and tickets from the API's own search, so results respect server-side permissions.
- **Notifications:** live counts of work waiting for the user (approvals, assigned reviews, failed workflows, new tickets, own pending requests), read from the same endpoints the pages use. Zero counts are not shown.
- **Account menu:** name, e-mail and role, link to the user's identity profile, theme choice and sign out.
- A **skip link** goes straight to the main content.

Hiding navigation is a convenience only: the API enforces every permission.

## Components

| Component | File | Notes |
|---|---|---|
| `PageHeader`, `Card`, `Badge`, `EmptyState`, `Loading`, `ErrorBanner`, `SuccessBanner`, `Pagination` | `components/ui.tsx` | Existing components, restyled to the tokens |
| `StatCard` | `components/ui.tsx` | A metric that links to the list it counts |
| `Skeleton` | `components/ui.tsx` | Placeholder while a section loads |
| `Modal`, `Drawer` | `components/Modal.tsx` | Focus is trapped inside; Escape closes; focus returns to the opener |
| `ConfirmDialog` | `components/ui.tsx` | Built on `Modal`; optional mandatory reason |
| `Tabs`, `TabPanel` | `components/Tabs.tsx` | WAI-ARIA tabs: one tab stop, arrow keys, Home/End |
| `Popover` | `components/Popover.tsx` | Disclosure panel for the notifications and account menus |
| `ToastProvider`, `useToast` | `components/Toast.tsx` | Short confirmations; errors stay until dismissed |
| `useSort`, `SortableHeader` | `components/table.tsx` | Client-side sorting with `aria-sort` and real buttons |
| `formatDate`, `formatDateTime`, `humanize` | `lib/format.ts` | One way to show dates and labels |
| `useUrlState`, `useOpenNewFromUrl` | `lib/useUrlState.ts` | Keeps tabs and filters in the address so views can be linked |
| `BarChart` | `components/BarChart.tsx` | Single-series bars with a table view |

## Adoption status

The tokens, theme, shell, dashboard and shared components are in place (transformation Phase 3). In Phase 4 every page moved to the shared `Tabs` and date formatters, and the identity, ticket, access request and campaign screens adopted the detail layout: a header section, a main column and a labelled side panel (`<aside aria-label=...>`). `SortableHeader` is so far used only on the identity access table.

## Responsive behaviour

- **Breakpoints:** the full sidebar is shown from `lg` (1024 px). Below that, the header shows a menu button that opens the navigation drawer (ADR-054).
- **Grids:** grid items can shrink below their content width, so put wide content (tables, code) in an `overflow-x-auto` container inside the card. Do not give grid children a fixed minimum width.
- **Tables:** wrap every table in `<div className="overflow-x-auto" tabIndex={0}>` so it scrolls inside its card and can be reached with the keyboard.
- **Long values:** distinguished names, IDs and paths should use `[overflow-wrap:anywhere]` so they wrap instead of widening the page.
- **Checked:** every page, for every role, at 390 px and 768 px, with no sideways overflow (transformation Phase 6).

