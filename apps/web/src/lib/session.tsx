"use client";
import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiError } from "./api";
import { dirFor, Lang } from "./i18n";

export type User = {
  id: string; email: string; display_name: string; email_verified: boolean; roles: string[];
  mfa_enabled: boolean; mfa_verified: boolean; language: Lang; onboarded: boolean; is_synthetic: boolean;
  destination_country: string | null; pathway: string | null; current_stage: string | null;
  chargeability_country: string | null; consular_post: string | null;
};

type Ctx = { user: User | null; loading: boolean; mfaPending: boolean; refresh: () => Promise<void>; lang: Lang; setLang: (l: Lang) => void };
const SessionCtx = createContext<Ctx>({ user: null, loading: true, mfaPending: false, refresh: async () => {}, lang: "en", setLang: () => {} });

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [mfaPending, setMfaPending] = useState(false);
  const [lang, setLangState] = useState<Lang>(() =>
    (typeof window !== "undefined" ? (localStorage.getItem("vb_lang") as Lang | null) : null) ?? "en");

  const refresh = useCallback(async () => {
    try {
      const r = await api<{ user: User; mfa_required: boolean }>("/api/auth/me");
      setUser(r.user);
      setMfaPending(r.mfa_required);
      setLangState(r.user.language);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) console.warn("session check failed");
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial session fetch
    refresh();
  }, [refresh]);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = dirFor(lang);
  }, [lang]);

  const setLang = (l: Lang) => {
    localStorage.setItem("vb_lang", l);
    setLangState(l);
  };

  return <SessionCtx.Provider value={{ user, loading, mfaPending, refresh, lang, setLang }}>{children}</SessionCtx.Provider>;
}

export const useSession = () => useContext(SessionCtx);

export function useLoad<T>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const key = JSON.stringify([path, ...deps]);
  const load = useCallback(async () => {
    if (!path) { setLoading(false); return; }
    // `loading` is only true until the first response; later reloads keep showing current data (no unmount).
    setError(null);
    try {
      setData(await api<T>(path));
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` captures path and caller deps
  }, [key]);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- data fetching on mount/dependency change
  useEffect(() => { load(); }, [load]);
  return { data, error, loading, reload: load, setData };
}
