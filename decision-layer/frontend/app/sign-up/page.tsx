"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import Link from "next/link";
import { Suspense } from "react";
import { getSupabaseBrowserClient } from "@/lib/supabase";

export default function SignUpPage() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center bg-mist"><p className="text-sm text-slate-500">Loading…</p></div>}>
      <SignUpInner />
    </Suspense>
  );
}

function SignUpInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const next = searchParams?.get("next") ?? "/app";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [awaitingConfirmation, setAwaitingConfirmation] = useState(false);

  const handleSignUp = useCallback(async () => {
    setError(null);
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      const client = getSupabaseBrowserClient();
      if (!client) {
        setError("Auth is not configured for this deployment (missing Supabase environment variables).");
        return;
      }
      const { data, error: signUpError } = await client.auth.signUp({
        email: email.trim(),
        password,
      });
      if (signUpError) {
        setError(signUpError.message);
        return;
      }
      if (data.session) {
        router.replace(next);
        return;
      }
      setAwaitingConfirmation(true);
    } finally {
      setLoading(false);
    }
  }, [email, password, confirmPassword, router, next]);

  if (awaitingConfirmation) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-mist px-4">
        <div className="card w-full max-w-md p-8 text-center">
          <h1 className="font-display text-2xl font-bold text-navy">Check your email</h1>
          <p className="mt-3 text-sm text-slate-600">
            We sent a confirmation link to <strong>{email}</strong>. Confirm it to activate your account, then{" "}
            <Link href="/sign-in" className="font-semibold text-teal hover:underline">
              sign in
            </Link>
            .
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-mist px-4">
      <div className="w-full max-w-md">
        <Link href="/" className="mb-8 inline-flex items-center gap-2 font-display text-xl font-bold text-navy">
          <span className="flex h-8 w-8 items-center justify-center rounded-md bg-navy text-xs font-bold text-cream" aria-hidden="true">DL</span>
          Decision Layer
        </Link>
        <div className="card p-8">
          <h1 className="font-display text-2xl font-bold text-navy">Create your workspace</h1>
          <p className="mt-2 text-sm text-slate-600">
            Sign up, create your company, and start your first case.
          </p>

          <form
            className="mt-6 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              handleSignUp();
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
                minLength={8}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy outline-none transition focus:border-teal focus:ring-2 focus:ring-teal/30"
                placeholder="At least 8 characters"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-navy">Confirm password</span>
              <input
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy outline-none transition focus:border-teal focus:ring-2 focus:ring-teal/30"
                placeholder="Repeat your password"
              />
            </label>

            {error && (
              <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
                {error}
              </p>
            )}

            <button type="submit" disabled={loading} className="btn-primary w-full disabled:opacity-60">
              {loading ? "Creating account…" : "Create account"}
            </button>
          </form>

          <p className="mt-6 text-sm text-slate-600">
            Already have an account?{" "}
            <Link href="/sign-in" className="font-semibold text-teal hover:underline">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </main>
  );
}
