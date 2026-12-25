"use client";

/**
 * Session hook — resolves the current Supabase session and access token.
 * Used by the authenticated shell and every authed page.
 */

import { useCallback, useEffect, useState } from "react";
import { getSupabaseBrowserClient } from "./supabase";

export interface SessionState {
  loading: boolean;
  userEmail: string | null;
  accessToken: string | null;
  signOut: () => Promise<void>;
}

export function useSession(): SessionState {
  const [loading, setLoading] = useState(true);
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const client = getSupabaseBrowserClient();
    if (!client) {
      setLoading(false);
      return;
    }
    try {
      const { data } = await client.auth.getSession();
      setAccessToken(data.session?.access_token ?? null);
      setUserEmail(data.session?.user?.email ?? null);
    } catch {
      setAccessToken(null);
      setUserEmail(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const signOut = useCallback(async () => {
    const client = getSupabaseBrowserClient();
    if (client) await client.auth.signOut();
    setAccessToken(null);
    setUserEmail(null);
  }, []);

  return { loading, userEmail, accessToken, signOut };
}
