"use client";
import { ReactNode, useEffect, useRef } from "react";
import { statusLabel, StatusTone } from "@/lib/format";

const TONES: Record<StatusTone, string> = {
  neutral: "bg-[var(--color-paper)] text-[var(--color-slate)] border-[var(--color-line)]",
  info: "bg-[var(--color-info-soft)] text-[var(--color-info)] border-[var(--color-info-soft)]",
  warn: "bg-[var(--color-warn-soft)] text-[var(--color-warn)] border-[var(--color-warn-soft)]",
  danger: "bg-[var(--color-danger-soft)] text-[var(--color-danger)] border-[var(--color-danger-soft)]",
  ok: "bg-[var(--color-ok-soft)] text-[var(--color-ok)] border-[var(--color-ok-soft)]",
  accent: "bg-[var(--color-saffron-soft)] text-[var(--color-saffron-deep)] border-[var(--color-saffron-soft)]",
};

export function Badge({ status, children, tone }: { status?: string; children?: ReactNode; tone?: StatusTone }) {
  const s = status ? statusLabel(status) : { label: "", tone: tone ?? "neutral" };
  return (
    <span className={`inline-block rounded border px-2 py-0.5 text-xs font-semibold ${TONES[tone ?? s.tone]}`}>
      {children ?? s.label}
    </span>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3 border-b border-[var(--color-line)] pb-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-[var(--color-muted)]">{subtitle}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  );
}

export function Section({ title, children, actions, id }: { title: string; children: ReactNode; actions?: ReactNode; id?: string }) {
  return (
    <section className="panel mb-6 p-5" aria-labelledby={id}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 id={id} className="text-lg font-semibold">{title}</h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

export function Alert({ tone = "info", title, children }: { tone?: StatusTone; title?: string; children: ReactNode }) {
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={`mb-4 rounded-md border p-3 text-sm ${TONES[tone]}`}>
      {title && <p className="font-semibold">{title}</p>}
      <div>{children}</div>
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return <p role="status" className="py-6 text-sm text-[var(--color-muted)]">{label}</p>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-md border border-dashed border-[var(--color-line)] p-4 text-sm text-[var(--color-muted)]">{children}</p>;
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const msg = error instanceof Error ? error.message : "Something went wrong.";
  return (
    <Alert tone="danger" title="Could not load this section">
      <p>{msg}</p>
      {onRetry && <button className="btn btn-secondary mt-2" onClick={onRetry}>Try again</button>}
    </Alert>
  );
}

export function Field({ label, name, error, hint, children }: { label: string; name: string; error?: string; hint?: string; children: ReactNode }) {
  return (
    <div className="field">
      <label htmlFor={name}>{label}</label>
      {children}
      {hint && !error && <span className="hint" id={`${name}-hint`}>{hint}</span>}
      {error && <span className="error" id={`${name}-error`} role="alert">{error}</span>}
    </div>
  );
}

export function SourceLine({ url, title, effective, fetched, status }: { url?: string | null; title?: string; effective?: string | null; fetched?: string | null; status?: string }) {
  return (
    <p className="mt-2 text-xs text-[var(--color-muted)]">
      Source: {url ? <a href={url} target="_blank" rel="noopener noreferrer">{title ?? url}</a> : "—"}
      {effective && <> · effective {effective}</>}
      {fetched && <> · retrieved {fetched.slice(0, 10)}</>}
      {status && <> · {status}</>}
    </p>
  );
}

export function ConfirmDialog({ open, title, body, confirmLabel, onConfirm, onCancel, danger }: {
  open: boolean; title: string; body: ReactNode; confirmLabel: string; onConfirm: () => void; onCancel: () => void; danger?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} onCancel={onCancel} className="m-auto max-w-md rounded-lg border border-[var(--color-line)] p-0 backdrop:bg-black/40" aria-labelledby="confirm-title">
      <div className="p-5">
        <h2 id="confirm-title" className="mb-2 text-lg font-semibold">{title}</h2>
        <div className="mb-4 text-sm">{body}</div>
        <div className="flex justify-end gap-2">
          <button className="btn btn-secondary" onClick={onCancel}>Cancel</button>
          <button className={danger ? "btn btn-danger" : "btn btn-primary"} onClick={onConfirm}>{confirmLabel}</button>
        </div>
      </div>
    </dialog>
  );
}
