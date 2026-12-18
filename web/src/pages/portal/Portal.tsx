import { useEffect, useState } from 'react';
import { Link, Route, Routes, useParams } from 'react-router-dom';
import { Button, Card, EmptyState, ErrorBox, Field, Input, PageHeader, PageLoader, StatCard, StatusBadge, Textarea } from '../../components/ui';
import { PaymentModal, ProgressBar, ScheduleTable, useCurrency } from '../../components/shared';
import { api, errMsg, openFile } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { fmtDate, label, money } from '../../lib/format';
import { useLoad } from '../../lib/hooks';
import { useToast } from '../../lib/toast';
import { NotificationList } from '../app/Notifications';

function Home() {
  const { customerAcct } = useAuth(); const cur = useCurrency();
  const { data, error, loading, reload } = useLoad(() => api('/portal/summary'), [customerAcct?.business_id]);
  if (loading && !data) return <PageLoader />; if (error || !data) return <ErrorBox message={error ?? ''} retry={reload} />;
  const t = data.totals;
  return (
    <>
      <PageHeader title={`Hello, ${data.customer.fullName.split(' ')[0]}`} subtitle={`Your account with ${data.business.name}`} />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4"><StatCard label="You owe" value={money(t.outstanding, cur)} tone={t.overdue ? 'danger' : 'default'} sub={`${t.active} active ${t.active === 1 ? 'debt' : 'debts'}`} /><StatCard label="Total repaid" tone="good" value={money(t.repaid, cur)} /><StatCard label="Overdue" value={t.overdue} tone={t.overdue ? 'danger' : 'default'} /><StatCard label="Awaiting confirmation" value={money(t.pending, cur)} sub="Submitted by you" /></div>
      <Card title="Upcoming repayments" className="mt-4">{data.upcoming.length ? <ul className="divide-y divide-ink-100">{data.upcoming.map((u: any, i: number) => <li key={i}><Link to={`/portal/debts/${u.debt_id}`} className="flex items-center justify-between px-5 py-3 hover:bg-ink-100/50"><div><div className="text-sm font-medium">{u.reference}</div><div className="text-xs text-ink-400">Due {fmtDate(u.due_date)}</div></div><div className="num font-semibold">{money(u.amount, cur)}</div></Link></li>)}</ul> : <EmptyState title="Nothing scheduled" text="You have no upcoming scheduled repayments." />}</Card>
      <div className="mt-4 flex gap-2"><Link to="/portal/debts" className="btn-primary">View my debts</Link><Link to="/portal/notifications" className="btn-secondary">Notifications{data.unreadNotifications ? ` (${data.unreadNotifications})` : ''}</Link></div>
    </>
  );
}

function Debts() {
  const cur = useCurrency(); const { customerAcct } = useAuth(); const { data, error, loading, reload } = useLoad(() => api('/portal/debts'), [customerAcct?.business_id]);
  if (loading && !data) return <PageLoader />; if (error) return <ErrorBox message={error} retry={reload} />;
  return (<><PageHeader title="My debts" />{data!.length ? <div className="grid gap-3">{data!.map((d: any) => <Link key={d.id} to={`/portal/debts/${d.id}`} className="card block p-4 hover:bg-ink-100/40"><div className="flex items-start justify-between gap-3"><div className="min-w-0"><div className="truncate font-semibold">{d.description}</div><div className="text-xs text-ink-400">{d.reference} · {d.category ?? 'General'}</div></div><StatusBadge status={d.status} /></div>
    <div className="mt-3 flex items-end justify-between"><div><div className="text-xs text-ink-400">Balance</div><div className="num text-xl font-semibold">{money(d.balance, cur)}</div></div><div className="text-right text-xs text-ink-400">of {money(d.original_amount, cur)}<br />{d.due_date ? `Due ${fmtDate(d.due_date)}` : 'No fixed due date'}</div></div><div className="mt-3"><ProgressBar paid={d.confirmed_paid} total={d.original_amount} /></div></Link>)}</div> : <Card><EmptyState title="No debts" text="You have nothing outstanding with this business." /></Card>}</>);
}

function DebtView() {
  const { id } = useParams(); const cur = useCurrency(); const toast = useToast(); const { data: d, error, loading, reload } = useLoad(() => api(`/portal/debts/${id}`), [id]); const [pay, setPay] = useState(false);
  if (loading && !d) return <PageLoader />; if (error || !d) return <ErrorBox message={error ?? ''} retry={reload} />;
  return (
    <>
      <PageHeader title={d.description} subtitle={<span className="flex items-center gap-2">{d.reference} <StatusBadge status={d.status} /></span>} actions={d.canSubmitPayment && <Button onClick={() => setPay(true)}>I've made a payment</Button>} />
      <Card className="p-5"><div className="text-xs font-semibold uppercase text-ink-500">Balance owing</div><div className="num text-4xl font-semibold">{money(d.balance, cur)}</div><div className="mt-3"><ProgressBar paid={d.confirmed_paid} total={d.original_amount} /></div>
        <div className="mt-3 grid grid-cols-3 gap-2 text-sm"><div><div className="text-xs text-ink-400">Original</div>{money(d.original_amount, cur)}</div><div><div className="text-xs text-ink-400">Paid</div>{money(d.confirmed_paid, cur)}</div><div><div className="text-xs text-ink-400">Due</div>{fmtDate(d.due_date)}</div></div>
        {d.pending_paid > 0 && <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">{money(d.pending_paid, cur)} you submitted is awaiting confirmation.</p>}</Card>
      <Card title="Repayment plan" className="mt-4">{d.agreement ? <div className="p-5"><p className="mb-3 text-sm text-ink-500">{label(d.agreement.type)}{d.agreement.frequency ? ` · ${d.agreement.frequency}` : ''}{d.agreement.details ? ` · ${d.agreement.details}` : ''}</p>{d.schedule.length ? <ScheduleTable schedule={d.schedule} currency={cur} /> : <p className="text-sm text-ink-500">Pay when you are able, within your agreed terms.</p>}</div> : <EmptyState title="No plan" />}</Card>
      <Card title="Payment history" className="mt-4">{d.payments.length ? <ul className="divide-y divide-ink-100">{d.payments.map((p: any) => <li key={p.id} className="flex items-center justify-between gap-3 px-5 py-3"><div><div className="text-sm font-medium">{fmtDate(p.payment_date)} · <span className="capitalize">{p.method.replace('_', ' ')}</span></div><div className="mt-0.5"><StatusBadge status={p.status} /></div>{p.decision_reason && <div className="mt-0.5 text-xs text-ink-400">{p.decision_reason}</div>}</div><div className="text-right"><div className="num font-semibold">{money(p.amount, cur)}</div>{p.status === 'confirmed' && <button className="text-xs font-semibold text-brand-700 hover:underline" onClick={() => openFile(`/portal/payments/${p.id}/receipt`, undefined, `receipt-${p.reference}.pdf`).catch((e) => toast.error(errMsg(e)))}>Receipt</button>}</div></li>)}</ul> : <EmptyState title="No payments yet" />}</Card>
      {d.canSubmitPayment && <PaymentModal portal open={pay} onClose={() => setPay(false)} debt={d} methods={d.paymentMethods} onDone={reload} />}
    </>
  );
}

function Payments() {
  const cur = useCurrency(); const toast = useToast(); const { customerAcct } = useAuth(); const { data, error, loading, reload } = useLoad(() => api('/portal/payments'), [customerAcct?.business_id]);
  if (loading && !data) return <PageLoader />; if (error) return <ErrorBox message={error} retry={reload} />;
  return (<><PageHeader title="Payment history" /><Card>{data!.length ? <ul className="divide-y divide-ink-100">{data!.map((p: any) => <li key={p.id} className="flex items-center justify-between gap-3 px-5 py-3.5"><div className="min-w-0"><div className="text-sm font-medium">{fmtDate(p.payment_date)} · {p.debt_reference}</div><div className="mt-0.5 flex items-center gap-2"><StatusBadge status={p.status} /><span className="text-xs capitalize text-ink-400">{p.method.replace('_', ' ')}</span></div></div><div className="text-right"><div className="num font-semibold">{money(p.amount, cur)}</div>{p.status === 'confirmed' && <button className="text-xs font-semibold text-brand-700 hover:underline" onClick={() => openFile(`/portal/payments/${p.id}/receipt`, undefined, `receipt-${p.reference}.pdf`).catch((e) => toast.error(errMsg(e)))}>Download receipt</button>}</div></li>)}</ul> : <EmptyState title="No payments yet" />}</Card><button hidden onClick={reload} /></>);
}

function Alerts() {
  const { customerAcct } = useAuth(); const { data, error, loading, reload } = useLoad(() => api('/portal/notifications'), [customerAcct?.business_id]);
  if (loading && !data) return <PageLoader />; if (error) return <ErrorBox message={error} retry={reload} />;
  return (<><PageHeader title="Notifications" actions={<Button variant="secondary" disabled={!data!.some((n: any) => !n.read)} onClick={async () => { await api('/portal/notifications/read-all', { method: 'POST' }); reload(); }}>Mark all read</Button>} /><Card>{data!.length ? <NotificationList base="/portal" items={data!} onRead={async (id) => { await api(`/portal/notifications/${id}/read`, { method: 'POST' }); reload(); }} /> : <EmptyState title="No notifications" text="Reminders and payment updates will appear here." />}</Card></>);
}

function Profile() {
  const toast = useToast(); const { data, loading } = useLoad(() => api('/portal/profile'), []); const [f, setF] = useState({ phone: '', address: '' }); const [busy, setBusy] = useState(false);
  useEffect(() => { if (data) setF({ phone: data.phone, address: data.address ?? '' }); }, [data]);
  if (loading) return <PageLoader />;
  const save = async () => { setBusy(true); try { await api('/portal/profile', { method: 'PATCH', body: { phone: f.phone, address: f.address || undefined } }); toast.success('Profile updated'); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); } };
  return (<><PageHeader title="Profile" /><Card className="max-w-lg space-y-4 p-5"><Field label="Name"><Input disabled value={data?.full_name ?? ''} /></Field><Field label="Email"><Input disabled value={data?.email ?? ''} /></Field><Field label="Phone"><Input type="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field><Field label="Address"><Textarea value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} /></Field><Button loading={busy} onClick={save}>Save</Button><p className="text-xs text-ink-400">To change your name or email, contact the business.</p></Card></>);
}

export default function Portal() {
  return <Routes><Route index element={<Home />} /><Route path="debts" element={<Debts />} /><Route path="debts/:id" element={<DebtView />} /><Route path="payments" element={<Payments />} /><Route path="notifications" element={<Alerts />} /><Route path="profile" element={<Profile />} /></Routes>;
}
