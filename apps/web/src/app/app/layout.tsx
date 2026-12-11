"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Loading } from "@/components/ui";
import { api } from "@/lib/api";
import { LANGS, Lang, t } from "@/lib/i18n";
import { useSession } from "@/lib/session";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, loading, mfaPending, lang, setLang } = useSession();
  const router = useRouter();
  const path = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (!loading && (!user || mfaPending)) router.replace("/login");
  }, [loading, user, mfaPending, router]);

  if (loading || !user) return <main className="p-8"><Loading /></main>;

  const nav = [
    { href: "/app", label: t(lang, "cases") },
    { href: "/app/notifications", label: t(lang, "notifications") },
    { href: "/app/billing", label: t(lang, "billing") },
    { href: "/app/account", label: t(lang, "account") },
    ...(user.roles.some((r) => r === "reviewer" || r === "attorney") ? [{ href: "/app/reviewer", label: t(lang, "reviewer") }] : []),
    ...(user.roles.some((r) => r === "admin" || r === "ops") ? [{ href: "/app/admin", label: t(lang, "admin") }] : []),
  ];

  async function signOut() {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    window.location.href = "/login";
  }

  return (
    <div className="min-h-screen md:flex">
      <header className="flex items-center justify-between bg-[var(--color-charcoal)] px-4 py-3 text-white md:hidden">
        <Link href="/app" className="font-semibold text-white">Visa<span className="text-[var(--color-saffron)]">Bridge</span></Link>
        <button className="btn btn-secondary" aria-expanded={menuOpen} aria-controls="sidenav" onClick={() => setMenuOpen(!menuOpen)}>Menu</button>
      </header>
      <aside id="sidenav" className={`${menuOpen ? "block" : "hidden"} w-full shrink-0 bg-[var(--color-charcoal)] text-white md:block md:min-h-screen md:w-60`}>
        <div className="hidden px-5 py-5 text-lg font-semibold md:block">Visa<span className="text-[var(--color-saffron)]">Bridge</span></div>
        <nav aria-label="Main" className="flex flex-col px-2 pb-4">
          {nav.map((n) => {
            const active = n.href === "/app" ? path === "/app" || path.startsWith("/app/cases") : path.startsWith(n.href);
            return (
              <Link key={n.href} href={n.href} onClick={() => setMenuOpen(false)} aria-current={active ? "page" : undefined}
                className={`rounded px-3 py-2 text-sm text-white no-underline hover:bg-white/10 hover:no-underline ${active ? "border-s-4 border-[var(--color-saffron)] bg-white/10" : ""}`}>
                {n.label}
              </Link>
            );
          })}
        </nav>
        <div className="border-t border-white/15 px-5 py-4 text-xs text-white/80">
          <p className="truncate">{user.display_name}</p>
          {user.is_synthetic && <p className="text-[var(--color-saffron)]">Synthetic demo account</p>}
          <label className="mt-3 block" htmlFor="lang">Language</label>
          <select id="lang" value={lang} onChange={(e) => setLang(e.target.value as Lang)} className="mt-1 w-full rounded bg-white/10 p-1 text-white">
            {LANGS.map((l) => <option key={l.code} value={l.code} className="text-black">{l.label}</option>)}
          </select>
          <button onClick={signOut} className="mt-3 text-white underline">{t(lang, "signOut")}</button>
        </div>
      </aside>
      <main id="main" className="min-w-0 flex-1 px-4 py-6 md:px-8">
        {children}
        <p className="mt-10 border-t border-[var(--color-line)] pt-3 text-xs text-[var(--color-muted)]">{t(lang, "disclaimer")}</p>
      </main>
    </div>
  );
}
