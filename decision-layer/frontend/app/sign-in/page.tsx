"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import Link from "next/link";
import { Suspense } from "react";
import { getSupabaseBrowserClient } from "@/lib/supabase";

export default function SignInPage() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center bg-mist"><p className="text-sm text-slate-500">Loading…</p></div>}>
      <SignInInner />
    </Suspense>
  );
}

function SignInInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = searchParams?.get("next") ?? "/app";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSignIn = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const client = getSupabaseBrowserClient();
      if (!client) {
        setError("Auth is not configured for this deployment (missing Supabase environment variables).");
        return;
      }
      const { error: signInError } = await client.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (signInError) {
        setError(signInError.message);
        return;
      }
      router.replace(next);
    } finally {
      setLoading(false);
    }
  }, [email, password, router, next]);

  return (
    <main className="flex min-h-screen items-center justify-center bg-mist px-4">
      <div className="w-full max-w-md">
        <Link href="/" className="mb-8 inline-flex items-center gap-2 font-display text-xl font-bold text-navy">
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-navy text-xs font-bold text-cream" aria-hidden="true">DL</span>
          Decision Layer
        </Link>
        <div className="card p-8">
          <h1 className="font-display text-2xl font-bold text-navy">Sign in</h1>
          <p className="mt-2 text-sm text-slate-600">Access your workspace.</p>

          <form
            className="mt-6 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              handleSignIn();
            }}
          >
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-navy">Email</span>
              <input
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy outline-none transition focus:border-teal focus:ring-2 focus:ring-teal/30"
                placeholder="you@example.com"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-navy">Password</span>
              <input
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy outline-none transition focus:border-teal focus:ring-2 focus:ring-teal/30"
                placeholder="••••••••"
              />
            </label>

            {error && (
              <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
                {error}
              </p>
            )}

            <button type="submit" disabled={loading} className="btn-primary w-full disabled:opacity-60">
              {loading ? "Signing in…" : "Sign in"}
            </button>
          </form>

          <p className="mt-6 text-sm text-slate-600">
            No account yet?{" "}
            <Link href="/sign-up" className="font-semibold text-teal hover:underline">
              Create one
            </Link>
          </p>
        </div>
      </div>
    </main>
  );
}
