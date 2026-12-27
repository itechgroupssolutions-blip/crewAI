"use client";

import AuthGate from "@/components/AuthGate";
import Sidebar from "@/components/Sidebar";
import TopBar from "@/components/TopBar";
import { CompanyProvider } from "@/lib/CompanyContext";
import { useSession } from "@/lib/useSession";
import { usePathname } from "next/navigation";

const TITLES: Record<string, string> = {
  "/app": "Overview",
  "/app/cases": "Cases",
  "/app/agent-operations": "Agent Operations",
  "/app/data-intelligence": "Data Intelligence",
  "/app/team": "Team",
  "/app/settings": "Settings",
};

export default function AuthenticatedLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthGate>
      <CompanyProvider>
        <Shell>{children}</Shell>
      </CompanyProvider>
    </AuthGate>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  const { userEmail } = useSession();
  const pathname = usePathname();

  const title = Object.entries(TITLES).find(([path]) => pathname.startsWith(path))?.[1] ?? "Workspace";

  return (
    <div className="flex min-h-screen bg-mist">
      <Sidebar userEmail={userEmail} />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar title={title} userEmail={userEmail} />
        <main className="page-shell flex-1 py-6">{children}</main>
      </div>
    </div>
  );
}
