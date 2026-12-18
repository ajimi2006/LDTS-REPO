import { ReactNode, useState } from 'react';
import { Button, Field, Input, Modal, Select, Textarea } from './ui';
import { api, errMsg, fieldErrors } from '../lib/api';
import { useAuth } from '../lib/auth';
import { addDaysStr, todayStr, uuid } from '../lib/format';
import { useToast } from '../lib/toast';

export function useCurrency() { const { business, customerAcct } = useAuth(); return business?.currency ?? customerAcct?.currency ?? 'MYR'; }

/** Modal to record a payment (staff) or submit one (customer). Sends an idempotency key so double-clicks cannot duplicate. */
export function PaymentModal({ open, onClose, debt, methods, portal, onDone }: { open: boolean; onClose: () => void; debt: { id: string; reference: string; balance: number }; methods: string[]; portal?: boolean; onDone: () => void }) {
  const toast = useToast();
  const [amount, setAmount] = useState(''); const [date, setDate] = useState(todayStr()); const [method, setMethod] = useState(methods[0] ?? 'cash');
  const [notes, setNotes] = useState(''); const [file, setFile] = useState<File | null>(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState(''); const [fe, setFe] = useState<Record<string, string>>({});
  const [key, setKey] = useState(uuid()); const [dupe, setDupe] = useState(false);
  const submit = async (allowDuplicate = false) => {
    setBusy(true); setErr(''); setFe({});
    try {
      const form = new FormData();
      form.set('debtId', debt.id); form.set('amount', amount); form.set('paymentDate', date); form.set('method', method); form.set('idempotencyKey', key);
      if (notes) form.set('notes', notes); if (file) form.set('proof', file); if (allowDuplicate) form.set('allowDuplicate', 'true');
      const r = await api(portal ? '/portal/payments' : '/payments', { form });
      toast.success(portal ? 'Payment submitted — the business will confirm it shortly.' : r.payment.status === 'pending' ? 'Payment recorded and awaiting confirmation.' : 'Payment recorded.');
      setAmount(''); setNotes(''); setFile(null); setKey(uuid()); setDupe(false); onDone(); onClose();
    } catch (e: any) { if (e?.code === 'possible_duplicate') setDupe(true); setErr(errMsg(e)); setFe(fieldErrors(e)); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} title={portal ? 'Submit payment details' : 'Record payment'} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button>
      {dupe ? <Button variant="danger" loading={busy} onClick={() => submit(true)}>Record anyway</Button> : <Button loading={busy} disabled={!amount} onClick={() => submit()}>{portal ? 'Submit' : 'Record payment'}</Button>}</>}>
      <form onSubmit={(e) => { e.preventDefault(); if (!busy && amount) void submit(); }} className="space-y-4">
        <p className="text-sm text-ink-500">{debt.reference} · outstanding <strong className="text-ink">{debt.balance.toFixed(2)}</strong>{portal && ' · the business must confirm before your balance changes.'}</p>
        {err && <div role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{err}</div>}
        <div className="grid grid-cols-2 gap-3">
          <Field label="Amount" error={fe.amount}><Input inputMode="decimal" type="number" step="0.01" min="0.01" max={debt.balance} required value={amount} onChange={(e) => { setAmount(e.target.value); setDupe(false); }} /></Field>
          <Field label="Date" error={fe.paymentDate}><Input type="date" required max={todayStr()} min={addDaysStr(todayStr(), -3650)} value={date} onChange={(e) => setDate(e.target.value)} /></Field>
        </div>
        <button type="button" className="text-xs font-semibold text-brand-700 underline" onClick={() => setAmount(String(debt.balance))}>Pay full balance</button>
        <Field label="Method"><Select value={method} onChange={(e) => setMethod(e.target.value)}>{methods.map((m) => <option key={m} value={m}>{m.replace(/_/g, ' ')}</option>)}</Select></Field>
        <Field label="Notes (optional)"><Textarea value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={1000} /></Field>
        <Field label="Proof of payment (optional)" hint="JPG, PNG, WebP or PDF, up to 5 MB"><input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-brand-50 file:px-3 file:py-2 file:font-semibold file:text-brand-800" /></Field>
      </form>
    </Modal>
  );
}

export const KV = ({ k, children }: { k: string; children: ReactNode }) => <div><dt className="text-xs font-semibold uppercase tracking-wide text-ink-400">{k}</dt><dd className="mt-0.5 text-sm">{children || '—'}</dd></div>;

export function ProgressBar({ paid, total }: { paid: number; total: number }) {
  const pct = total ? Math.min(100, Math.round((paid / total) * 100)) : 0;
  return <div className="h-2 overflow-hidden rounded-full bg-ink-100" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Repaid"><div className="h-full rounded-full bg-brand-600" style={{ width: `${pct}%` }} /></div>;
}

export function ScheduleTable({ schedule, currency }: { schedule: { seq: number; due_date: string; amount: number; paid: number; remaining: number }[]; currency: string }) {
  const today = todayStr();
  return (
    <div className="overflow-x-auto"><table className="min-w-full divide-y divide-ink-100"><thead><tr><th>#</th><th>Due</th><th className="text-right">Amount</th><th className="text-right">Paid</th><th>Status</th></tr></thead>
      <tbody className="divide-y divide-ink-100">{schedule.map((s) => {
        const st = s.remaining === 0 ? 'Paid' : s.due_date < today ? 'Overdue' : s.paid > 0 ? 'Part-paid' : 'Upcoming';
        return <tr key={s.seq}><td>{s.seq}</td><td>{new Date(s.due_date + 'T00:00:00').toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })}</td>
          <td className="num text-right">{s.amount.toLocaleString('en-MY', { style: 'currency', currency })}</td><td className="num text-right">{s.paid.toFixed(2)}</td>
          <td><span className={`text-xs font-semibold ${st === 'Overdue' ? 'text-red-700' : st === 'Paid' ? 'text-brand-700' : 'text-ink-500'}`}>{st}</span></td></tr>; })}</tbody></table></div>
  );
}
