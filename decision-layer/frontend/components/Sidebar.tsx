"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

interface NavItem {
  href: string;
  label: string;
  phase: string; // "Live" means built this phase
  icon: React.ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/app", label: "Overview", phase: "Live", icon: <IconOverview /> },
  { href: "/app/cases", label: "Cases", phase: "Live", icon: <IconCases /> },
  { href: "/app/intelligence-centre", label: "Intelligence Centre", phase: "Phase 2", icon: <IconSpark /> },
  { href: "/app/investigation-centre", label: "Investigations", phase: "Phase 2", icon: <IconInvestigation /> },
  { href: "/app/financial-analysis", label: "Financial Analysis", phase: "Phase 4", icon: <IconChart /> },
  { href: "/app/risk-and-forecasts", label: "Risk & Forecasts", phase: "Phase 6", icon: <IconRisk /> },
  { href: "/app/decisions", label: "Decisions", phase: "Phase 6", icon: <IconDecision /> },
  { href: "/app/reports", label: "Reports", phase: "Phase 7", icon: <IconReport /> },
  { href: "/app/agent-operations", label: "Agent Operations", phase: "Live", icon: <IconAgent /> },
  { href: "/app/data-intelligence", label: "Data Intelligence", phase: "Live", icon: <IconData /> },
  { href: "/app/workflow", label: "Workflow", phase: "Phase 7", icon: <IconWorkflow /> },
  { href: "/app/decision-ledger", label: "Decision Ledger", phase: "Phase 6", icon: <IconLedger /> },
  { href: "/app/team", label: "Team", phase: "Live", icon: <IconTeam /> },
  { href: "/app/settings", label: "Settings", phase: "Live", icon: <IconSettings /> },
];

export default function Sidebar({ userEmail }: { userEmail: string | null }) {
  const pathname = usePathname();

  return (
    <aside className="flex h-screen w-64 shrink-0 flex-col bg-navy text-mist">
      {/* Brand */}
      <div className="flex items-center gap-3 px-5 py-6">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gold text-navy">
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="currentColor" aria-hidden="true">
            <path d="M12 2l2.6 6.9L22 9.3l-5.6 4.3L18.2 21 12 17.3 5.8 21l1.8-7.4L2 9.3l7.4-.4L12 2z" />
          </svg>
        </div>
        <div>
          <p className="font-display text-lg font-bold leading-tight text-white">Decision Layer</p>
          <p className="text-[11px] uppercase tracking-[0.18em] text-mist/60">Financial Intelligence</p>
        </div>
      </div>

      {/* Navigation */}
      <nav aria-label="Primary" className="flex-1 overflow-y-auto px-3 pb-4">
        <ul className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const isLive = item.phase === "Live";
            const active = pathname === item.href || (item.href !== "/app" && pathname.startsWith(item.href));
            return (
              <li key={item.href}>
                {isLive ? (
                  <Link href={item.href} className="nav-item" data-active={active ? "true" : undefined}>
                    <span className="grid h-6 w-6 place-items-center" aria-hidden="true">{item.icon}</span>
                    <span className="flex-1">{item.label}</span>
                  </Link>
                ) : (
                  <span className="nav-item nav-item-locked cursor-not-allowed" title={`Available in ${item.phase}`}>
                    <span className="grid h-6 w-6 place-items-center" aria-hidden="true">{item.icon}</span>
                    <span className="flex-1">{item.label}</span>
                    <span className="rounded-full border border-mist/30 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-mist/70">
                      {item.phase}
                    </span>
                  </span>
                )}
              </li>
            );
          })}
        </ul>
      </nav>

      {/* User footer */}
      <div className="border-t border-white/10 px-4 py-4">
        <p className="truncate text-xs text-mist/70" title={userEmail ?? ""}>
          {userEmail ?? "…"}
        </p>
      </div>
    </aside>
  );
}

/* —— Inline SVG icons (minimal geometric set) —— */
const svgProps = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  className: "h-4 w-4",
};

function IconOverview() {
  return <svg {...svgProps} aria-hidden="true"><rect x="3" y="3" width="8" height="8" rx="1.5" /><rect x="13" y="3" width="8" height="8" rx="1.5" /><rect x="3" y="13" width="8" height="8" rx="1.5" /><rect x="13" y="13" width="8" height="8" rx="1.5" /></svg>;
}
function IconCases() {
  return <svg {...svgProps} aria-hidden="true"><path d="M3 7h6l2 2h10v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" /></svg>;
}
function IconSpark() {
  return <svg {...svgProps} aria-hidden="true"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M5.6 18.4l2.8-2.8M15.6 8.4l2.8-2.8" /></svg>;
}
function IconInvestigation() {
  return <svg {...svgProps} aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-4.5-4.5" /></svg>;
}
function IconChart() {
  return <svg {...svgProps} aria-hidden="true"><path d="M4 20V6M4 20h16M8 16v-5M12 16V9M16 16v-8M20 16V4" /></svg>;
}
function IconRisk() {
  return <svg {...svgProps} aria-hidden="true"><path d="M12 3l9 16H3L12 3z" /><path d="M12 10v4M12 17h.01" /></svg>;
}
function IconDecision() {
  return <svg {...svgProps} aria-hidden="true"><path d="M4 4h16v16H4z" /><path d="m8 10 3 3 5-6" /></svg>;
}
function IconReport() {
  return <svg {...svgProps} aria-hidden="true"><path d="M6 3h9l4 4v14H6z" /><path d="M9 12h6M9 16h6M9 8h3" /></svg>;
}
function IconAgent() {
  return <svg {...svgProps} aria-hidden="true"><rect x="5" y="7" width="14" height="11" rx="2" /><path d="M9 7V4h6v3M9 12h.01M15 12h.01M12 12v3" /></svg>;
}
function IconWorkflow() {
  return <svg {...svgProps} aria-hidden="true"><circle cx="6" cy="6" r="2.5" /><circle cx="6" cy="18" r="2.5" /><circle cx="18" cy="12" r="2.5" /><path d="M8.5 6.5 15.6 11M8.5 17.5l7.1-3.5" /></svg>;
}
function IconLedger() {
  return <svg {...svgProps} aria-hidden="true"><path d="M6 3h12v18H6z" /><path d="M9 8h6M9 12h6M9 16h6" /></svg>;
}
function IconData() {
  return <svg {...svgProps} aria-hidden="true"><ellipse cx="12" cy="6" rx="8" ry="3" /><path d="M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6" /><path d="M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" /></svg>;
}
function IconTeam() {
  return <svg {...svgProps} aria-hidden="true"><circle cx="9" cy="8" r="3" /><path d="M3.5 20a5.5 5.5 0 0 1 11 0" /><circle cx="17" cy="9" r="2.5" /><path d="M15.5 15.5A5 5 0 0 1 21 20" /></svg>;
}
function IconSettings() {
  return <svg {...svgProps} aria-hidden="true"><circle cx="12" cy="12" r="3" /><path d="M19.4 13.5a7.8 7.8 0 0 0 0-3l2-1.5-2-3.4-2.3 1a7.7 7.7 0 0 0-2.6-1.5L14.2 2h-4l-.3 2.6a7.7 7.7 0 0 0-2.6 1.5l-2.3-1-2 3.4 2 1.5a7.8 7.8 0 0 0 0 3l-2 1.5 2 3.4 2.3-1a7.7 7.7 0 0 0 2.6 1.5l.3 2.6h4l.3-2.6a7.7 7.7 0 0 0 2.6-1.5l2.3 1 2-3.4-2-1.5z" /></svg>;
}
