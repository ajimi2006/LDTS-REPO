import clsx from 'clsx';
import { ReactNode, useEffect, useRef, useState, ButtonHTMLAttributes, InputHTMLAttributes, SelectHTMLAttributes, TextareaHTMLAttributes, forwardRef } from 'react';
import { STATUS_LABEL } from '../lib/format';

export const Spinner = ({ className }: { className?: string }) => (
  <svg className={clsx('h-5 w-5 animate-spin text-brand-600', className)} viewBox="0 0 24 24" fill="none" role="status" aria-label="Loading"><circle cx="12" cy="12" r="10" stroke="currentColor" strokeOpacity=".2" strokeWidth="4" /><path d="M22 12a10 10 0 0 0-10-10" stroke="currentColor" strokeWidth="4" strokeLinecap="round" /></svg>
);
export const PageLoader = () => <div className="flex items-center justify-center py-24"><Spinner className="h-8 w-8" /></div>;

export function Button({ loading, children, variant = 'primary', className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { loading?: boolean; variant?: 'primary' | 'secondary' | 'danger' | 'ghost' }) {
  return <button {...p} disabled={p.disabled || loading} className={clsx(`btn-${variant}`, className)}>{loading && <Spinner className="h-4 w-4 text-current" />}{children}</button>;
}

export function Field({ label, error, hint, children, className }: { label: string; error?: string; hint?: string; children: ReactNode; className?: string }) {
  return <label className={clsx('block', className)}><span className="label">{label}</span>{children}{hint && !error && <span className="mt-1 block text-xs text-ink-400">{hint}</span>}{error && <span role="alert" className="mt-1 block text-xs font-medium text-red-700">{error}</span>}</label>;
}
export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(({ className, ...p }, r) => <input ref={r} {...p} className={clsx('input', className)} />);
export const Select = ({ className, ...p }: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={clsx('input pr-8', className)} />;
export const Textarea = ({ className, ...p }: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...p} className={clsx('input min-h-[84px]', className)} />;

export const Card = ({ children, className, title, action }: { children: ReactNode; className?: string; title?: ReactNode; action?: ReactNode }) => (
  <section className={clsx('card', className)}>
    {(title || action) && <header className="flex items-center justify-between gap-3 border-b border-ink-100 px-5 py-3.5"><h2 className="text-base font-semibold">{title}</h2>{action}</header>}
    {children}
  </section>
);

const TONE: Record<string, string> = {
  unpaid: 'bg-ink-100 text-ink-700', partially_paid: 'bg-sky-50 text-sky-800 ring-sky-200', paid: 'bg-brand-50 text-brand-800 ring-brand-200', overdue: 'bg-red-50 text-red-800 ring-red-200',
  pending: 'bg-amber-50 text-amber-800 ring-amber-200', cancelled: 'bg-ink-100 text-ink-500', written_off: 'bg-ink-200 text-ink-700', confirmed: 'bg-brand-50 text-brand-800 ring-brand-200',
  rejected: 'bg-red-50 text-red-800 ring-red-200', reversed: 'bg-orange-50 text-orange-800 ring-orange-200', active: 'bg-brand-50 text-brand-800 ring-brand-200', inactive: 'bg-ink-100 text-ink-500', blocked: 'bg-red-50 text-red-800 ring-red-200',
  disabled: 'bg-ink-100 text-ink-500', suspended: 'bg-red-50 text-red-800 ring-red-200',
};
export const StatusBadge = ({ status }: { status: string }) => (
  <span className={clsx('inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ring-transparent', TONE[status] ?? 'bg-ink-100 text-ink-700')}>
    <span className="h-1.5 w-1.5 rounded-full bg-current opacity-70" />{STATUS_LABEL[status] ?? status.replace(/_/g, ' ')}
  </span>
);

export function StatCard({ label, value, sub, tone = 'default' }: { label: string; value: ReactNode; sub?: ReactNode; tone?: 'default' | 'danger' | 'good' }) {
  return (
    <div className="card p-4 sm:p-5">
      <div className="text-xs font-semibold uppercase tracking-wide text-ink-500">{label}</div>
      <div className={clsx('num mt-1.5 text-2xl font-semibold sm:text-[1.65rem]', tone === 'danger' && 'text-red-700', tone === 'good' && 'text-brand-700')}>{value}</div>
      {sub && <div className="mt-1 text-xs text-ink-400">{sub}</div>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0"><h1 className="text-2xl font-semibold sm:text-3xl">{title}</h1>{subtitle && <p className="mt-1 text-sm text-ink-500">{subtitle}</p>}</div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function EmptyState({ title, text, action }: { title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-14 text-center">
      <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-brand-50 text-brand-700"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><path d="M4 7h16M4 12h10M4 17h7" strokeLinecap="round" /></svg></div>
      <h3 className="text-lg font-semibold">{title}</h3>{text && <p className="mt-1 max-w-sm text-sm text-ink-500">{text}</p>}{action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export const ErrorBox = ({ message, retry }: { message: string; retry?: () => void }) => (
  <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{message}{retry && <button onClick={retry} className="ml-3 font-semibold underline">Retry</button>}</div>
);

export function Modal({ open, onClose, title, children, footer, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    document.addEventListener('keydown', onKey); document.body.style.overflow = 'hidden';
    ref.current?.querySelector<HTMLElement>('input,select,textarea,button')?.focus();
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = ''; prev?.focus(); };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center sm:items-center sm:p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className="absolute inset-0 bg-ink/50" onClick={onClose} />
      <div ref={ref} className={clsx('relative flex max-h-[92vh] w-full flex-col rounded-t-2xl bg-white shadow-pop sm:rounded-2xl', wide ? 'sm:max-w-2xl' : 'sm:max-w-md')}>
        <header className="flex items-center justify-between border-b border-ink-100 px-5 py-4"><h2 className="text-lg font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded-md p-1 text-ink-400 hover:bg-ink-100"><svg width="20" height="20" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2" fill="none"><path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" /></svg></button></header>
        <div className="overflow-y-auto px-5 py-4">{children}</div>
        {footer && <footer className="flex flex-col-reverse gap-2 border-t border-ink-100 px-5 py-3 sm:flex-row sm:justify-end">{footer}</footer>}
      </div>
    </div>
  );
}

/** Confirmation dialog for sensitive actions; optionally collects a reason. */
export function ConfirmDialog({ open, title, message, confirmLabel = 'Confirm', danger, needReason, onConfirm, onClose }: {
  open: boolean; title: string; message: ReactNode; confirmLabel?: string; danger?: boolean; needReason?: boolean; onConfirm: (reason: string) => Promise<void> | void; onClose: () => void;
}) {
  const [reason, setReason] = useState(''); const [busy, setBusy] = useState(false);
  useEffect(() => { if (open) setReason(''); }, [open]);
  const go = async () => { setBusy(true); try { await onConfirm(reason.trim()); onClose(); } catch { /* caller shows error */ } finally { setBusy(false); } };
  return (
    <Modal open={open} onClose={onClose} title={title} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant={danger ? 'danger' : 'primary'} loading={busy} disabled={needReason && reason.trim().length < 3} onClick={go}>{confirmLabel}</Button></>}>
      <div className="text-sm text-ink-700">{message}</div>
      {needReason && <Field label="Reason (required)" className="mt-4"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} placeholder="Explain why — this is saved in the audit history" /></Field>}
    </Modal>
  );
}

export function Pagination({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total <= pageSize) return total ? <div className="px-5 py-3 text-xs text-ink-400">{total} {total === 1 ? 'record' : 'records'}</div> : null;
  return (
    <div className="flex items-center justify-between gap-3 border-t border-ink-100 px-5 py-3 text-sm">
      <span className="text-ink-500">{(page - 1) * pageSize + 1}–{Math.min(page * pageSize, total)} of {total}</span>
      <div className="flex gap-2"><Button variant="secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</Button><Button variant="secondary" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</Button></div>
    </div>
  );
}

export const TableWrap = ({ children }: { children: ReactNode }) => <div className="overflow-x-auto"><table className="min-w-full divide-y divide-ink-100">{children}</table></div>;

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string }[]; value: T; onChange: (t: T) => void }) {
  return <div role="tablist" className="flex gap-1 overflow-x-auto border-b border-ink-100">{tabs.map((t) => <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)} className={clsx('whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-semibold', value === t.id ? 'border-brand-600 text-brand-700' : 'border-transparent text-ink-500 hover:text-ink')}>{t.label}</button>)}</div>;
}

export const Logo = ({ light }: { light?: boolean }) => (
  <span className="inline-flex items-center gap-2.5">
    <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden><rect width="32" height="32" rx="8" fill={light ? '#f6f4ee' : '#0e4632'} /><path d="M9 8h4v13h9v3H9z" fill={light ? '#0e4632' : '#f6f4ee'} /><circle cx="23" cy="10" r="2.4" fill="#b8860b" /></svg>
    <span className={clsx('font-display text-xl font-semibold tracking-tight', light ? 'text-white' : 'text-ink')}>LDTS</span>
  </span>
);
