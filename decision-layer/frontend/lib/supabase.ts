/**
 * Browser Supabase client.
 *
 * Uses the public publishable anon key — safe to expose to the browser by
 * design. The backend never ships service-role credentials to the frontend.
 */

import { createBrowserClient } from "@supabase/ssr";
import { createClient } from "@supabase/supabase-js";

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "";
const supabaseAnonKey = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "";

function isValidSupabaseUrl(url: string): boolean {
  return /^https:\/\/.+\.supabase\.co/.test(url);
}

export function getSupabaseBrowserClient() {
  if (!supabaseUrl || !supabaseAnonKey || !isValidSupabaseUrl(supabaseUrl)) {
    // Not configured — the app still renders; auth calls will surface a clear error.
    return null;
  }
  try {
    return createBrowserClient(supabaseUrl, supabaseAnonKey);
  } catch {
    return null;
  }
}

/** Sync fallback factory (kept for convenience in tests/tools). */
export function createSupabaseAppClient() {
  if (!supabaseUrl || !supabaseAnonKey || !isValidSupabaseUrl(supabaseUrl)) {
    return null;
  }
  return createClient(supabaseUrl, supabaseAnonKey);
}
