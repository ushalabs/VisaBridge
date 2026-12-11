import Link from "next/link";

export function PublicHeader() {
  return (
    <header className="border-b border-[var(--color-line)] bg-[var(--color-charcoal)] text-white">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <Link href="/" className="text-lg font-semibold text-white no-underline hover:no-underline">
          Visa<span className="text-[var(--color-saffron)]">Bridge</span>
        </Link>
        <nav className="flex items-center gap-4 text-sm" aria-label="Public">
          <Link href="/#pricing" className="text-white">Plans</Link>
          <Link href="/login" className="text-white">Sign in</Link>
          <Link href="/signup" className="btn btn-accent no-underline hover:no-underline">Create account</Link>
        </nav>
      </div>
    </header>
  );
}

export function PublicFooter() {
  return (
    <footer className="mt-16 border-t border-[var(--color-line)] py-6 text-xs text-[var(--color-muted)]">
      <div className="mx-auto max-w-6xl px-4">
        VisaBridge is an independent software service. It is not affiliated with USCIS, the U.S. Department of State or any
        government. It does not provide legal advice, guarantee visas, or speed up government processing. Find authorized
        legal help at{" "}
        <a href="https://www.uscis.gov/scams-fraud-and-misconduct/avoid-scams/find-legal-services" target="_blank" rel="noopener noreferrer">uscis.gov</a>.
      </div>
    </footer>
  );
}
