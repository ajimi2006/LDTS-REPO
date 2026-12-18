import { useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Button, Card, ConfirmDialog, EmptyState, ErrorBox, Input, Modal, PageHeader, PageLoader, Pagination, Select, StatusBadge, TableWrap } from '../../components/ui';
import { KV, useCurrency } from '../../components/shared';
import { api, errMsg, openFile } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { fmtDate, fmtDateTime, money } from '../../lib/format';
import { useDebounced, useLoad } from '../../lib/hooks';
import { useToast } from '../../lib/toast';

export default function Payments() {
  const { id } = useParams(); const { can, business } = useAuth(); const cur = useCurrency(); const toast = useToast(); const nav = useNavigate(); const [sp] = useSearchParams();
  const [search, setSearch] = useState(''); const q = useDebounced(search); const [status, setStatus] = useState(sp.get('status') ?? ''); const [from, setFrom] = useState(''); const [to, setTo] = useState(''); const [page, setPage] = useState(1);
  const [dlg, setDlg] = useState<null | { id: string; kind: 'confirm' | 'reject' | 'reverse' }>(null);
  const { data, error, loading, reload } = useLoad(() => api('/payments', { query: { search: q, status, from, to, page } }), [q, status, from, to, page, business?.id]);
  const detail = useLoad(() => (id ? api(`/payments/${id}`) : Promise.resolve(null)), [id]);
  const act = async (r: string) => { await api(`/payments/${dlg!.id}/${dlg!.kind}`, { body: { reason: r || undefined } }); toast.success('Payment updated'); reload(); detail.reload(); };
  const wrapAct = async (r: string) => { try { await act(r); } catch (e) { toast.error(errMsg(e)); throw e; } };
  return (
    <>
      <PageHeader title="Payments" subtitle="Every payment recorded or submitted, with its confirmation status" />
      <Card>
        <div className="grid gap-3 border-b border-ink-100 p-4 sm:grid-cols-[1fr_auto_auto_auto]">
          <Input type="search" aria-label="Search payments" placeholder="Search reference, customer or debt" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
          <Select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option><option value="pending">Pending</option><option value="confirmed">Confirmed</option><option value="rejected">Rejected</option><option value="reversed">Reversed</option></Select>
          <Input type="date" aria-label="From date" value={from} onChange={(e) => { setFrom(e.target.value); setPage(1); }} /><Input type="date" aria-label="To date" value={to} onChange={(e) => { setTo(e.target.value); setPage(1); }} />
        </div>
        {error && <div className="p-4"><ErrorBox message={error} retry={reload} /></div>}
        {loading && !data ? <PageLoader /> : data && !data.items.length ? <EmptyState title="No payments found" text="Payments appear here when recorded against a debt." /> : data && (
          <><TableWrap><thead><tr><th>Date</th><th>Reference</th><th>Customer</th><th>Debt</th><th>Method</th><th>Status</th><th className="text-right">Amount</th><th /></tr></thead>
            <tbody className="divide-y divide-ink-100">{data.items.map((p: any) => <tr key={p.id} className="hover:bg-ink-100/40">
              <td className="whitespace-nowrap">{fmtDate(p.payment_date)}</td><td><Link to={`/app/payments/${p.id}`} className="font-semibold text-brand-800 hover:underline">{p.reference}</Link>{p.source === 'customer' && <span className="ml-1 text-[10px] font-bold uppercase text-sky-700">customer</span>}</td>
              <td>{p.customer_name}</td><td><Link to={`/app/debts/${p.debt_id}`} className="hover:underline">{p.debt_reference}</Link></td><td className="capitalize">{p.method.replace('_', ' ')}</td><td><StatusBadge status={p.status} /></td><td className="num text-right font-semibold">{money(p.amount, cur)}</td>
              <td className="whitespace-nowrap text-right">{p.status === 'pending' && can('payments.confirm') && <><Button variant="secondary" className="!px-2.5 !py-1" onClick={() => setDlg({ id: p.id, kind: 'confirm' })}>Confirm</Button> <Button variant="ghost" className="!px-2.5 !py-1 text-red-700" onClick={() => setDlg({ id: p.id, kind: 'reject' })}>Reject</Button></>}</td></tr>)}</tbody></TableWrap>
            <Pagination page={data.page} pageSize={data.pageSize} total={data.total} onPage={setPage} /></>)}
      </Card>
      <Modal open={!!id} onClose={() => nav('/app/payments')} title="Payment details" wide footer={<>{detail.data?.status === 'confirmed' && <Button variant="secondary" onClick={() => openFile(`/payments/${id}/receipt`, undefined, `receipt-${detail.data.reference}.pdf`).catch((e) => toast.error(errMsg(e)))}>Download receipt</Button>}
        {detail.data?.status === 'pending' && can('payments.confirm') && <><Button variant="secondary" onClick={() => setDlg({ id: id!, kind: 'confirm' })}>Confirm</Button><Button variant="danger" onClick={() => setDlg({ id: id!, kind: 'reject' })}>Reject</Button></>}
        {detail.data?.status === 'confirmed' && can('payments.reverse') && <Button variant="danger" onClick={() => setDlg({ id: id!, kind: 'reverse' })}>Reverse</Button>}</>}>
        {detail.loading ? <PageLoader /> : detail.data ? <div className="space-y-5"><dl className="grid gap-4 sm:grid-cols-3"><KV k="Reference">{detail.data.reference}</KV><KV k="Status"><StatusBadge status={detail.data.status} /></KV><KV k="Amount">{money(detail.data.amount, cur)}</KV><KV k="Customer">{detail.data.customer_name}</KV><KV k="Debt"><Link className="text-brand-700 underline" to={`/app/debts/${detail.data.debt_id}`}>{detail.data.debt_reference}</Link></KV><KV k="Method">{detail.data.method.replace('_', ' ')}</KV><KV k="Payment date">{fmtDate(detail.data.payment_date)}</KV><KV k="Recorded">{fmtDateTime(detail.data.created_at)} by {detail.data.recorded_by_name}</KV><KV k="Source">{detail.data.source}</KV><div className="sm:col-span-3"><KV k="Notes">{detail.data.notes}</KV></div>{detail.data.decision_reason && <div className="sm:col-span-3"><KV k="Decision reason">{detail.data.decision_reason}</KV></div>}</dl>
          {detail.data.files?.length > 0 && <div><div className="label">Proof of payment</div><ul className="space-y-1">{detail.data.files.map((f: any) => <li key={f.id}><button className="text-sm font-semibold text-brand-800 hover:underline" onClick={() => openFile(`/payments/${id}/files/${f.id}`).catch((e) => toast.error(errMsg(e)))}>{f.original_name}</button></li>)}</ul></div>}</div> : null}
      </Modal>
      <ConfirmDialog open={!!dlg} onClose={() => setDlg(null)} danger={dlg?.kind !== 'confirm'} needReason={dlg?.kind !== 'confirm'} title={dlg?.kind === 'confirm' ? 'Confirm this payment?' : dlg?.kind === 'reject' ? 'Reject this payment?' : 'Reverse this payment?'} confirmLabel={dlg ? { confirm: 'Confirm payment', reject: 'Reject', reverse: 'Reverse' }[dlg.kind] : ''}
        message={dlg?.kind === 'confirm' ? 'Confirming reduces the outstanding balance and notifies the customer.' : 'The record is kept. Your reason is saved in the audit history.'} onConfirm={wrapAct} />
    </>
  );
}
