"use client";

import { useRouter } from "next/navigation";
import { useCallback } from "react";
import { getSupabaseBrowserClient } from "@/lib/supabase";

export default function TopBar({
  userEmail,
  title,
}: {
  userEmail: string | null;
  title: string;
}) {
  const router = useRouter();

  const signOut = useCallback(async () => {
    const client = getSupabaseBrowserClient();
    if (client) await client.auth.signOut();
    router.replace("/");
  }, [router]);

  return (
    <header className="flex items-center justify-between border-b border-line bg-white px-6 py-3">
      <h1 className="font-display text-lg font-bold text-navy">{title}</h1>
      <div className="flex items-center gap-3">
        <span className="hidden text-sm text-slate-500 sm:inline">{userEmail}</span>
        <button
          type="button"
          onClick={signOut}
          className="rounded-lg border border-line px-3 py-1.5 text-sm font-medium text-navy transition hover:border-danger hover:text-danger"
        >
          Sign out
        </button>
      </div>
    </header>
  );
}
