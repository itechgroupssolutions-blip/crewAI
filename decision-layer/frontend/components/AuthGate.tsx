"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getSupabaseBrowserClient } from "@/lib/supabase";

export default function AuthGate({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const client = getSupabaseBrowserClient();
    if (!client) {
      // Auth client not configured — don't pretend to be authenticated.
      setReady(false);
      router.replace("/sign-in");
      return;
    }
    client.auth.getSession().then(({ data }) => {
      if (cancelled) return;
      if (!data.session) {
        router.replace(`/sign-in?next=${encodeURIComponent(pathname)}`);
      } else {
        setReady(true);
      }
    });
    const unsubscribe = client.auth.onAuthStateChange((_event, session) => {
      if (cancelled) return;
      if (!session) {
        router.replace(`/sign-in?next=${encodeURIComponent(pathname)}`);
      }
    });
    return () => {
      cancelled = true;
      unsubscribe?.data?.subscription?.unsubscribe();
    };
  }, [pathname, router]);

  if (!ready) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-mist">
        <p className="text-sm text-slate-500">Checking your session…</p>
      </div>
    );
  }
  return <>{children}</>;
}
