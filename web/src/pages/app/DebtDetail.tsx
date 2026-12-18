import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Button, Card, ConfirmDialog, EmptyState, ErrorBox, Field, Input, Modal, PageHeader, PageLoader, Select, StatusBadge, TableWrap, Textarea } from '../../components/ui';
import { KV, PaymentModal, ProgressBar, ScheduleTable, useCurrency } from '../../components/shared';
import { api, errMsg, openFile } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { fmtDate, fmtDateTime, label, money } from '../../lib/format';
import { useLoad } from '../../lib/hooks';
import { useToast } from '../../lib/toast';
import { AgreementFields, agreementPayload } from './DebtNew';

export default function DebtDetail() {
  const { id } = useParams(); const { can, isOwner } = useAuth(); const cur = useCurrency(); const toast = useToast();
  const { data: d, error, loading, reload } = useLoad(() => api(`/debts/${id}`), [id]);
  const settings = useLoad(() => api('/settings'), []);
  const [pay, setPay] = useState(false); const [agr, setAgr] = useState(false); const [adj, setAdj] = useState(false); const [action, setAction] = useState<null | 'cancel' | 'write_off'>(null); const [revId, setRevId] = useState<string | null>(null);
  const [reason, setReason] = useState(''); const [a, setA] = useState<any>(null); const [busy, setBusy] = useState(false); const [adjF, setAdjF] = useState({ kind: 'fee', amount: '', reason: '' });
  if (loading && !d) return <PageLoader />;
  if (error || !d) return <ErrorBox message={error ?? 'Not found'} retry={reload} />;
  const open = ['unpaid', 'partially_paid', 'overdue'].includes(d.status); const methods: string[] = settings.data?.settings.payment_methods ?? ['cash'];
  const run = async (fn: () => Promise<unknown>, ok: string) => { setBusy(true); try { await fn(); toast.success(ok); reload(); return true; } catch (e) { toast.error(errMsg(e)); return false; } finally { setBusy(false); } };
  const startAgreement = () => { const cur = d.agreement; setA({ type: cur?.type ?? 'flexible', frequency: cur?.frequency ?? 'monthly', firstDueDate: '', instalmentCount: '', expectedAmount: '', finalDueDate: '', details: cur?.details ?? '' }); setReason(''); setAgr(true); };
  const doPayAction = async (p: string, kind: 'confirm' | 'reject' | 'reverse', why: string) => { await api(`/payments/${p}/${kind}`, { body: { reason: why || undefined } }); toast.success(`Payment ${kind === 'confirm' ? 'confirmed' : kind === 'reject' ? 'rejected' : 'reversed'}`); reload(); };
  return (
    <>
      <PageHeader title={<span>{d.reference} <span className="align-middle"><StatusBadge status={d.status} /></span></span>} subtitle={<>{d.description} · <Link className="font-semibold text-brand-700 hover:underline" to={`/app/customers/${d.customer_id}`}>{d.customer_name}</Link></>}
        actions={<>{open && can('payments.record') && <Button onClick={() => setPay(true)}>Record payment</Button>}{d.status === 'pending' && can('debts.edit') && <Button onClick={() => run(() => api(`/debts/${id}/status`, { body: { action: 'activate' } }), 'Debt activated')}>Activate</Button>}
          {can('debts.edit') && !['paid', 'cancelled', 'written_off'].includes(d.status) && <Button variant="secondary" onClick={startAgreement}>Change arrangement</Button>}
          {isOwner && open && <Button variant="secondary" onClick={() => setAdj(true)}>Add adjustment</Button>}</>} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <div className="flex flex-wrap items-end justify-between gap-4"><div><div className="text-xs font-semibold uppercase tracking-wide text-ink-500">Outstanding balance</div><div className={`num text-4xl font-semibold ${d.balance > 0 ? '' : 'text-brand-700'}`}>{money(d.balance, cur)}</div></div>
            <dl className="grid grid-cols-3 gap-6 text-right"><div><dt className="text-xs text-ink-400">Original</dt><dd className="num font-semibold">{money(d.original_amount, cur)}</dd></div><div><dt className="text-xs text-ink-400">Confirmed paid</dt><dd className="num font-semibold text-brand-700">{money(d.confirmed_paid, cur)}</dd></div><div><dt className="text-xs text-ink-400">Adjustments</dt><dd className="num font-semibold">{money(d.adjustments_total, cur)}</dd></div></dl></div>
          <div className="mt-4"><ProgressBar paid={d.confirmed_paid} total={d.original_amount + d.adjustments_total} /></div>
          {d.pending_paid > 0 && <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">{money(d.pending_paid, cur)} is awaiting confirmation and is not yet counted in the balance.</p>}
          <p className="mt-3 text-xs text-ink-400">Balance = original − confirmed payments + approved adjustments, calculated by the server.</p>
        </Card>
        <Card title="Details"><dl className="grid grid-cols-2 gap-4 p-5"><KV k="Category">{d.category}</KV><KV k="Transaction date">{fmtDate(d.transaction_date)}</KV><KV k="Due date">{fmtDate(d.due_date)}</KV><KV k="Created by">{d.created_by_name}</KV><div className="col-span-2"><KV k="Notes">{d.notes}</KV></div></dl></Card>
      </div>

      <Card title="Repayment arrangement" className="mt-4" action={d.agreement && <span className="text-xs text-ink-400">Version {d.agreement.version}</span>}>
        {d.agreement ? <div className="p-5"><div className="mb-4 grid gap-4 sm:grid-cols-4"><KV k="Type">{label(d.agreement.type)}</KV><KV k="Frequency">{d.agreement.frequency ? label(d.agreement.frequency) : null}</KV><KV k="Expected amount">{d.agreement.expected_amount ? money(d.agreement.expected_amount, cur) : null}</KV><KV k="Final due">{fmtDate(d.agreement.final_due_date)}</KV><div className="sm:col-span-4"><KV k="Details">{d.agreement.details}</KV></div></div>
          {d.schedule.length > 0 ? <ScheduleTable schedule={d.schedule} currency={cur} /> : <p className="text-sm text-ink-500">Flexible repayment — no fixed schedule.</p>}
          {d.agreementHistory.length > 1 && <details className="mt-4 text-sm"><summary className="cursor-pointer font-semibold text-brand-700">Arrangement history ({d.agreementHistory.length} versions)</summary>
            <ul className="mt-2 space-y-2">{d.agreementHistory.map((h: any) => <li key={h.id} className="rounded-lg bg-ink-100/60 px-3 py-2"><strong>v{h.version}</strong> · {label(h.type)}{h.frequency ? ` (${h.frequency})` : ''} · {fmtDateTime(h.created_at)}{h.is_current && ' · current'}{h.change_reason && <div className="text-xs text-ink-500">Reason: {h.change_reason}</div>}</li>)}</ul></details>}</div> : <EmptyState title="No arrangement" />}
      </Card>

      <Card title="Payments" className="mt-4">
        {d.payments.length ? <TableWrap><thead><tr><th>Date</th><th>Reference</th><th>Method</th><th>Status</th><th>By</th><th className="text-right">Amount</th><th /></tr></thead>
          <tbody className="divide-y divide-ink-100">{d.payments.map((p: any) => <tr key={p.id} className={p.status === 'reversed' || p.status === 'rejected' ? 'text-ink-400' : ''}>
            <td className="whitespace-nowrap">{fmtDate(p.payment_date)}</td><td><Link className="hover:underline" to={`/app/payments/${p.id}`}>{p.reference}</Link>{p.source === 'customer' && <span className="ml-1 text-[10px] font-bold uppercase text-sky-700">customer</span>}</td>
            <td className="capitalize">{p.method.replace('_', ' ')}</td><td><StatusBadge status={p.status} />{p.decision_reason && <div className="text-xs text-ink-400">{p.decision_reason}</div>}</td><td>{p.recorded_by_name}</td><td className="num text-right font-semibold">{money(p.amount, cur)}</td>
            <td className="space-x-1 whitespace-nowrap text-right">{p.status === 'pending' && can('payments.confirm') && <><Button variant="secondary" className="!px-2.5 !py-1" onClick={() => doPayAction(p.id, 'confirm', '')}>Confirm</Button><Button variant="ghost" className="!px-2.5 !py-1 text-red-700" onClick={() => setRevId(`reject:${p.id}`)}>Reject</Button></>}
              {p.status === 'confirmed' && can('payments.reverse') && <Button variant="ghost" className="!px-2.5 !py-1 text-red-700" onClick={() => setRevId(`reverse:${p.id}`)}>Reverse</Button>}
              {p.status === 'confirmed' && <Button variant="ghost" className="!px-2.5 !py-1" onClick={() => openFile(`/payments/${p.id}/receipt`, undefined, `receipt-${p.reference}.pdf`).catch((e) => toast.error(errMsg(e)))}>Receipt</Button>}</td></tr>)}</tbody></TableWrap> : <EmptyState title="No payments recorded" text={open ? 'Record the first payment when the customer pays.' : undefined} />}
      </Card>

      {d.adjustments.length > 0 && <Card title="Adjustments" className="mt-4"><TableWrap><thead><tr><th>Date</th><th>Kind</th><th>Reason</th><th className="text-right">Amount</th></tr></thead><tbody className="divide-y divide-ink-100">{d.adjustments.map((x: any) => <tr key={x.id}><td>{fmtDate(x.created_at)}</td><td className="capitalize">{x.kind}</td><td>{x.reason}</td><td className="num text-right">{money(x.amount, cur)}</td></tr>)}</tbody></TableWrap></Card>}

      <Card title="Supporting documents" className="mt-4">
        <div className="p-5">{d.attachments.length ? <ul className="mb-4 space-y-1.5 text-sm">{d.attachments.map((f: any) => <li key={f.id}><button className="font-semibold text-brand-800 hover:underline" onClick={() => openFile(`/debts/${id}/attachments/${f.id}`).catch((e) => toast.error(errMsg(e)))}>{f.original_name}</button> <span className="text-ink-400">· {(f.size_bytes / 1024).toFixed(0)} KB · {fmtDate(f.created_at)}</span></li>)}</ul> : <p className="mb-4 text-sm text-ink-500">No documents attached.</p>}
          {(can('debts.edit') || can('debts.create')) && <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" aria-label="Attach document" className="block text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-brand-50 file:px-3 file:py-2 file:font-semibold file:text-brand-800" onChange={async (e) => { const file = e.target.files?.[0]; e.target.value = ''; if (!file) return; const f = new FormData(); f.set('files', file); await run(() => api(`/debts/${id}/attachments`, { form: f }), 'Document attached'); }} />}</div>
      </Card>

      {can('debts.edit') && !['paid', 'cancelled', 'written_off'].includes(d.status) && <div className="mt-6 flex flex-wrap gap-2 border-t border-ink-100 pt-4"><Button variant="ghost" className="text-red-700" onClick={() => { setReason(''); setAction('cancel'); }}>Cancel debt</Button>{isOwner && <Button variant="ghost" className="text-red-700" onClick={() => { setReason(''); setAction('write_off'); }}>Write off</Button>}</div>}

      <PaymentModal open={pay} onClose={() => setPay(false)} debt={d} methods={methods} onDone={reload} />
      <Modal open={agr} onClose={() => setAgr(false)} wide title="Change repayment arrangement" footer={<><Button variant="secondary" onClick={() => setAgr(false)}>Cancel</Button><Button loading={busy} disabled={reason.trim().length < 3} onClick={async () => { if (await run(() => api(`/debts/${id}/agreement`, { method: 'PUT', body: { reason, agreement: agreementPayload(a) } }), 'Arrangement updated')) setAgr(false); }}>Save new arrangement</Button></>}>
        {a && <div className="space-y-4"><p className="text-sm text-ink-500">The new schedule covers the remaining balance of <strong>{money(d.balance, cur)}</strong>. The previous arrangement is kept in history.</p>
          <AgreementFields a={a} setA={setA} amount={d.balance} cur={cur} /><Field label="Reason for change (required)"><Textarea value={reason} onChange={(e) => setReason(e.target.value)} /></Field></div>}
      </Modal>
      <ConfirmDialog open={!!action} onClose={() => setAction(null)} danger needReason title={action === 'write_off' ? 'Write off this debt?' : 'Cancel this debt?'} confirmLabel={action === 'write_off' ? 'Write off' : 'Cancel debt'}
        message={action === 'write_off' ? `The remaining ${money(d.balance, cur)} will be marked as uncollectable and no further payments accepted.` : 'Use this for a record entered in error or an order that did not go ahead. Debts with confirmed payments cannot be cancelled.'}
        onConfirm={async (r) => { try { await api(`/debts/${id}/status`, { body: { action, reason: r } }); toast.success('Debt updated'); reload(); } catch (e) { toast.error(errMsg(e)); throw e; } }} />
      <ConfirmDialog open={!!revId} onClose={() => setRevId(null)} danger needReason title={revId?.startsWith('reject') ? 'Reject payment?' : 'Reverse payment?'} confirmLabel={revId?.startsWith('reject') ? 'Reject' : 'Reverse'}
        message={revId?.startsWith('reject') ? 'The payment will not count towards the balance. The record is kept.' : 'The payment will stop counting towards the balance. The record and your reason are kept in the audit history.'}
        onConfirm={async (r) => { const [k, pid] = revId!.split(':'); try { await doPayAction(pid, k as any, r); } catch (e) { toast.error(errMsg(e)); throw e; } }} />
      <Modal open={adj} onClose={() => setAdj(false)} title="Add approved adjustment" footer={<><Button variant="secondary" onClick={() => setAdj(false)}>Cancel</Button><Button loading={busy} disabled={!adjF.amount || adjF.reason.length < 3} onClick={async () => { if (await run(() => api(`/debts/${id}/adjustments`, { body: { kind: adjF.kind, amount: Number(adjF.amount), reason: adjF.reason } }), 'Adjustment applied')) setAdj(false); }}>Apply</Button></>}>
        <div className="space-y-4"><p className="text-sm text-ink-500">Use a positive amount to increase the balance (e.g. an agreed fee) or negative to reduce it (e.g. a discount). Adjustments must be enabled in Settings.</p>
          <Field label="Kind"><Select value={adjF.kind} onChange={(e) => setAdjF({ ...adjF, kind: e.target.value })}>{['discount', 'fee', 'correction', 'other'].map((k) => <option key={k} value={k}>{label(k)}</option>)}</Select></Field>
          <Field label="Amount (+/−)"><Input type="number" step="0.01" value={adjF.amount} onChange={(e) => setAdjF({ ...adjF, amount: e.target.value })} /></Field>
          <Field label="Reason"><Textarea value={adjF.reason} onChange={(e) => setAdjF({ ...adjF, reason: e.target.value })} /></Field></div>
      </Modal>
    </>
  );
}
