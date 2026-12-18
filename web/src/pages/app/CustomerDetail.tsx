import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Button, Card, ConfirmDialog, EmptyState, ErrorBox, Modal, PageHeader, PageLoader, StatCard, StatusBadge, TableWrap, Field, Input } from '../../components/ui';
import { KV, useCurrency } from '../../components/shared';
import { api, errMsg } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { fmtDate, money } from '../../lib/format';
import { useLoad } from '../../lib/hooks';
import { useToast } from '../../lib/toast';
import { CustomerForm } from './Customers';

function Photo({ id, version }: { id: string; version: number }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => { let u: string | null = null; api<Blob>(`/customers/${id}/photo`, { raw: true }).then((b) => { u = URL.createObjectURL(b); setSrc(u); }).catch(() => setSrc(null)); return () => { if (u) URL.revokeObjectURL(u); }; }, [id, version]);
  return src ? <img src={src} alt="Customer" className="h-20 w-20 rounded-full object-cover ring-2 ring-white" /> : null;
}

export default function CustomerDetail() {
  const { id } = useParams(); const { can } = useAuth(); const cur = useCurrency(); const toast = useToast();
  const { data: c, error, loading, reload } = useLoad(() => api(`/customers/${id}`), [id]);
  const [edit, setEdit] = useState(false); const [photoOpen, setPhotoOpen] = useState(false); const [invite, setInvite] = useState<{ url?: string; email: string } | null>(null); const [rmPhoto, setRmPhoto] = useState(false);
  const [ver, setVer] = useState(0); const [file, setFile] = useState<File | null>(null); const [consent, setConsent] = useState(false); const [busy, setBusy] = useState(false); const [mail, setMail] = useState('');
  if (loading && !c) return <PageLoader />;
  if (error || !c) return <ErrorBox message={error ?? 'Not found'} retry={reload} />;
  const uploadPhoto = async () => { if (!file) return; setBusy(true); try { const f = new FormData(); f.set('photo', file); f.set('consent', 'true'); await api(`/customers/${id}/photo`, { method: 'PUT', form: f }); toast.success('Photo saved'); setPhotoOpen(false); setFile(null); setConsent(false); setVer(ver + 1); reload(); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); } };
  const sendInvite = async () => { setBusy(true); try { const r = await api(`/customers/${id}/invite`, { body: { email: mail || undefined } }); setInvite({ url: r.inviteUrl, email: mail || c.email }); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); } };
  return (
    <>
      <PageHeader title={<span className="flex items-center gap-4">{c.has_photo && <Photo id={c.id} version={ver} />}{c.full_name}</span>} subtitle={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={c.status} /> Customer since {fmtDate(c.created_at)}</span>}
        actions={<>{can('debts.create') && c.status !== 'blocked' && <Link to={`/app/debts/new?customer=${c.id}`} className="btn-primary">+ New debt</Link>}{can('customers.edit') && <><Button variant="secondary" onClick={() => setEdit(true)}>Edit</Button>
          <Button variant="secondary" onClick={() => setPhotoOpen(true)}>{c.has_photo ? 'Change photo' : 'Add photo'}</Button>{!c.has_portal && <Button variant="secondary" onClick={() => { setMail(c.email ?? ''); setInvite({ email: c.email ?? '' }); }}>Invite to portal</Button>}</>}</>} />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatCard label="Outstanding" value={money(c.outstanding, cur)} tone={c.outstanding > 0 ? 'danger' : 'default'} /><StatCard label="Total repaid" value={money(c.total_repaid, cur)} tone="good" />
        <StatCard label="Active debts" value={c.active_debts} /><StatCard label="Portal access" value={c.has_portal ? 'Active' : 'Not invited'} />
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card title="Contact details"><dl className="grid gap-4 p-5"><KV k="Phone">{c.phone}</KV><KV k="Email">{c.email}</KV><KV k="Address">{c.address}</KV><KV k="Notes">{c.notes}</KV></dl></Card>
        <Card title="Debts" className="lg:col-span-2">
          {c.debts.length ? <TableWrap><thead><tr><th>Reference</th><th>Description</th><th>Status</th><th className="text-right">Original</th><th className="text-right">Balance</th></tr></thead>
            <tbody className="divide-y divide-ink-100">{c.debts.map((d: any) => <tr key={d.id}><td><Link className="font-semibold text-brand-800 hover:underline" to={`/app/debts/${d.id}`}>{d.reference}</Link></td><td className="max-w-[14rem] truncate">{d.description}<div className="text-xs text-ink-400">{d.category} · {fmtDate(d.transaction_date)}</div></td><td><StatusBadge status={d.status} /></td><td className="num text-right">{money(d.original_amount, cur)}</td><td className="num text-right font-semibold">{money(d.balance, cur)}</td></tr>)}</tbody></TableWrap>
            : <EmptyState title="No debts recorded" text="Create a debt to start tracking repayments for this customer." />}
        </Card>
      </div>
      <Card title="Payment history" className="mt-4">
        {c.payments.length ? <TableWrap><thead><tr><th>Date</th><th>Reference</th><th>Debt</th><th>Method</th><th>Status</th><th className="text-right">Amount</th></tr></thead>
          <tbody className="divide-y divide-ink-100">{c.payments.map((p: any) => <tr key={p.id}><td className="whitespace-nowrap">{fmtDate(p.payment_date)}</td><td><Link className="text-brand-800 hover:underline" to={`/app/payments/${p.id}`}>{p.reference}</Link></td><td><Link className="hover:underline" to={`/app/debts/${p.debt_id}`}>{p.debt_reference}</Link></td><td className="capitalize">{p.method.replace('_', ' ')}</td><td><StatusBadge status={p.status} /></td><td className="num text-right font-semibold">{money(p.amount, cur)}</td></tr>)}</tbody></TableWrap> : <EmptyState title="No payments yet" />}
      </Card>
      {edit && <CustomerForm open id={c.id} initial={c} onClose={() => setEdit(false)} onSaved={() => reload()} />}
      <Modal open={photoOpen} onClose={() => setPhotoOpen(false)} title="Customer photograph" footer={<>{c.has_photo && <Button variant="danger" onClick={() => { setPhotoOpen(false); setRmPhoto(true); }}>Remove photo</Button>}<Button variant="secondary" onClick={() => setPhotoOpen(false)}>Cancel</Button><Button loading={busy} disabled={!file || !consent} onClick={uploadPhoto}>Save photo</Button></>}>
        <div className="space-y-4"><input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm" />
          <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={consent} onChange={(e) => setConsent(e.target.checked)} /><span>The customer has agreed to their photograph being stored for identification in this account. It is private to this business.</span></label></div>
      </Modal>
      <ConfirmDialog open={rmPhoto} onClose={() => setRmPhoto(false)} danger title="Remove photo?" message="The stored photograph will be permanently deleted." confirmLabel="Remove" onConfirm={async () => { await api(`/customers/${id}/photo`, { method: 'DELETE' }); toast.success('Photo removed'); reload(); }} />
      <Modal open={!!invite} onClose={() => setInvite(null)} title="Invite to customer portal" footer={<Button variant="secondary" onClick={() => setInvite(null)}>Close</Button>}>
        {invite?.url ? <div className="space-y-3 text-sm"><p>Share this private link with <strong>{invite.email}</strong>. It works once and expires in 7 days.</p><input readOnly className="input font-mono text-xs" value={invite.url} onFocus={(e) => e.target.select()} />
          <Button onClick={() => { void navigator.clipboard?.writeText(invite.url!); toast.success('Link copied'); }}>Copy link</Button><p className="text-xs text-ink-400">Email delivery is not configured; send the link yourself (WhatsApp, SMS or email).</p></div>
          : <div className="space-y-4"><p className="text-sm text-ink-500">The customer will create a password and can then see only their own balances and receipts.</p><Field label="Customer email"><Input type="email" value={mail} onChange={(e) => setMail(e.target.value)} /></Field><Button loading={busy} disabled={!mail} onClick={sendInvite}>Create invitation link</Button></div>}
      </Modal>
    </>
  );
}
