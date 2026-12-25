"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { apiFetch } from "./api";
import { useSession } from "./useSession";
import type { CompanySummary, MeResponse } from "./types";

interface CompanyContextValue {
  companies: CompanySummary[];
  selected: CompanySummary | null;
  setSelectedId: (id: string) => void;
  loading: boolean;
  me: MeResponse | null;
  accessToken: string | null;
}

const CompanyContext = createContext<CompanyContextValue | null>(null);

export function CompanyProvider({ children }: { children: React.ReactNode }) {
  const { accessToken, loading: sessionLoading } = useSession();
  const [me, setMe] = useState<MeResponse | null>(null);
  const [selectedId, setSelectedIdState] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    if (sessionLoading) return;
    if (!accessToken) {
      setMe(null);
      setLoading(false);
      return;
    }
    apiFetch<MeResponse>("/api/me", accessToken)
      .then((data) => {
        if (cancelled) return;
        setMe(data);
        if (!selectedId && data.companies.length > 0) setSelectedIdState(data.companies[0].id);
      })
      .catch(() => {
        if (!cancelled) setMe(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessToken, sessionLoading]);

  const selected = me?.companies.find((c) => c.id === selectedId) ?? me?.companies[0] ?? null;

  return (
    <CompanyContext.Provider
      value={{
        companies: me?.companies ?? [],
        selected,
        setSelectedId: setSelectedIdState,
        loading,
        me,
        accessToken,
      }}
    >
      {children}
    </CompanyContext.Provider>
  );
}

export function useCompany() {
  const ctx = useContext(CompanyContext);
  if (!ctx) throw new Error("useCompany must be used within CompanyProvider");
  return ctx;
}
