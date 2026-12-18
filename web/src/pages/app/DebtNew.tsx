import { FormEvent, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Button, Card, ErrorBox, Field, Input, PageHeader, PageLoader, Select, Textarea } from '../../components/ui';
import { useCurrency } from '../../components/shared';
import { api, errMsg, fieldErrors } from '../../lib/api';
import { addDaysStr, money, todayStr } from '../../lib/format';
import { useLoad } from '../../lib/hooks';
import { useToast } from '../../lib/toast';

export function AgreementFields({ a, setA, amount, cur }: { a: any; setA: (v: any) => void; amount: number; cur: string }) {
  const set = (k: string) => (e: { target: { value: string } }) => setA({ ...a, [k]: e.target.value });
  const preview = (() => {
    if (a.type !== 'instalment' || a.frequency === 'custom' || !a.firstDueDate || !amount) return null;
    const n = a.instalmentCount ? Number(a.instalmentCount) : a.expectedAmount ? Math.ceil(amount / Number(a.expectedAmount)) : 0;
    return n ? `${n} × about ${money(amount / n, cur)} (the server fixes the exact schedule)` : null;
  })();
  return (
    <div className="space-y-4">
      <div role="radiogroup" aria-label="Repayment type" className="grid gap-2 sm:grid-cols-3">
        {[['one_time', 'One-time', 'Settle everything by one date'], ['instalment', 'Instalments', 'Pay on an agreed schedule'], ['flexible', 'Flexible', 'Pay as able, no fixed amount']].map(([v, t, d]) => (
          <button type="button" role="radio" aria-checked={a.type === v} key={v} onClick={() => setA({ ...a, type: v })} className={`rounded-lg border p-3 text-left transition ${a.type === v ? 'border-brand-600 bg-brand-50 ring-1 ring-brand-600' : 'border-ink-200 hover:bg-ink-100/50'}`}><div className="text-sm font-semibold">{t}</div><div className="text-xs text-ink-500">{d}</div></button>))}
      </div>
      {a.type === 'one_time' && <Field label="Pay in full by"><Input type="date" required value={a.firstDueDate} onChange={set('firstDueDate')} /></Field>}
      {a.type === 'instalment' && <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Frequency"><Select value={a.frequency} onChange={set('frequency')}><option value="weekly">Weekly</option><option value="biweekly">Every 2 weeks</option><option value="monthly">Monthly</option></Select></Field>
        <Field label="First instalment date"><Input type="date" required value={a.firstDueDate} onChange={set('firstDueDate')} /></Field>
        <Field label="Number of instalments" hint="Or set an amount instead"><Input type="number" min="1" max="600" value={a.instalmentCount} onChange={(e) => setA({ ...a, instalmentCount: e.target.value, expectedAmount: '' })} /></Field>
        <Field label="Expected instalment amount"><Input type="number" min="0.01" step="0.01" value={a.expectedAmount} onChange={(e) => setA({ ...a, expectedAmount: e.target.value, instalmentCount: '' })} /></Field>
        {preview && <p className="text-sm text-brand-700 sm:col-span-2">{preview}</p>}</div>}
      {a.type === 'flexible' && <Field label="Agreed final date (optional)" hint="If set, the debt becomes overdue after this date while a balance remains"><Input type="date" value={a.finalDueDate} onChange={set('finalDueDate')} /></Field>}
      <Field label="Arrangement details (optional)"><Textarea value={a.details} onChange={set('details')} placeholder="e.g. RM200 each month, collected on payday" /></Field>
    </div>
  );
}
export const agreementPayload = (a: any) => ({ type: a.type, details: a.details || undefined,
  ...(a.type === 'one_time' ? { firstDueDate: a.firstDueDate } : {}),
  ...(a.type === 'instalment' ? { frequency: a.frequency, firstDueDate: a.firstDueDate, instalmentCount: a.instalmentCount ? Number(a.instalmentCount) : undefined, expectedAmount: a.expectedAmount ? Number(a.expectedAmount) : undefined } : {}),
  ...(a.type === 'flexible' ? { finalDueDate: a.finalDueDate || undefined } : {}) });

export default function DebtNew() {
  const [sp] = useSearchParams(); const nav = useNavigate(); const toast = useToast(); const cur = useCurrency();
  const customers = useLoad(() => api('/customers', { query: { pageSize: 100, status: 'active' } }), []); const cats = useLoad(() => api('/categories'), []);
  const [f, setF] = useState({ customerId: sp.get('customer') ?? '', categoryId: '', description: '', amount: '', transactionDate: todayStr(), notes: '', pending: false });
  const [a, setA] = useState({ type: 'one_time', frequency: 'monthly', firstDueDate: addDaysStr(todayStr(), 30), instalmentCount: '', expectedAmount: '', finalDueDate: '', details: '' });
  const [busy, setBusy] = useState(false); const [err, setErr] = useState(''); const [fe, setFe] = useState<Record<string, string>>({});
  if (customers.loading || cats.loading) return <PageLoader />;
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(''); setFe({});
    try { const d = await api('/debts', { body: { customerId: f.customerId, categoryId: f.categoryId || undefined, description: f.description, amount: Number(f.amount), transactionDate: f.transactionDate, notes: f.notes || undefined, startAsPending: f.pending, agreement: agreementPayload(a) } }); toast.success(`Debt ${d.reference} created`); nav(`/app/debts/${d.id}`); }
    catch (x) { setErr(errMsg(x)); setFe(fieldErrors(x)); } finally { setBusy(false); }
  };
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return (
    <>
      <PageHeader title="New debt record" subtitle="Record what is owed and how it will be repaid" />
      <form onSubmit={submit} className="grid max-w-3xl gap-4">
        {err && <ErrorBox message={err} />}
        <Card title="1 · What is owed"><div className="grid gap-4 p-5 sm:grid-cols-2">
          <Field label="Customer" error={fe.customerId} className="sm:col-span-2"><Select required value={f.customerId} onChange={set('customerId')}><option value="">Select a customer…</option>{(customers.data?.items ?? []).map((c: any) => <option key={c.id} value={c.id}>{c.full_name} · {c.phone}</option>)}</Select>
            {!customers.data?.items.length && <span className="mt-1 block text-xs">No customers yet. <Link className="font-semibold text-brand-700 underline" to="/app/customers?new=1">Add one</Link></span>}</Field>
          <Field label="Category" error={fe.categoryId}><Select value={f.categoryId} onChange={set('categoryId')}><option value="">Uncategorised</option>{(cats.data ?? []).filter((c: any) => c.active).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
          <Field label={`Amount owed (${cur})`} error={fe.amount}><Input type="number" step="0.01" min="0.01" required value={f.amount} onChange={set('amount')} /></Field>
          <Field label="Description" error={fe.description} className="sm:col-span-2"><Input required placeholder="e.g. Acer laptop, groceries for March, loan" value={f.description} onChange={set('description')} /></Field>
          <Field label="Transaction date" error={fe.transactionDate}><Input type="date" required value={f.transactionDate} onChange={set('transactionDate')} /></Field>
          <Field label="Notes (optional)"><Input value={f.notes} onChange={set('notes')} /></Field>
          <label className="flex items-start gap-2 text-sm sm:col-span-2"><input type="checkbox" className="mt-1" checked={f.pending} onChange={(e) => setF({ ...f, pending: e.target.checked })} /><span>Save as <strong>pending</strong> (e.g. goods not yet handed over). No payments can be recorded until you activate it.</span></label>
        </div></Card>
        <Card title="2 · Repayment arrangement"><div className="p-5"><AgreementFields a={a} setA={setA} amount={Number(f.amount)} cur={cur} /></div></Card>
        <p className="text-xs text-ink-400">No interest, late fees or penalties are added automatically. Adjustments can only be added by the owner when enabled in settings.</p>
        <div className="flex gap-2"><Button type="submit" loading={busy} disabled={!f.customerId}>Create debt</Button><Link to="/app/debts" className="btn-secondary">Cancel</Link></div>
      </form>
    </>
  );
}
