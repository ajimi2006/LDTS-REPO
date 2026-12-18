import { Link, useSearchParams } from 'react-router-dom';
import { useState } from 'react';
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Button, Card, EmptyState, ErrorBox, Input, PageHeader, PageLoader, StatCard, StatusBadge } from '../../components/ui';
import { useCurrency } from '../../components/shared';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { addDaysStr, fmtDate, money, STATUS_LABEL, todayStr } from '../../lib/format';
import { useLoad } from '../../lib/hooks';

const COLORS: Record<string, string> = { unpaid: '#76847d', partially_paid: '#2b7bb9', paid: '#1f8a64', overdue: '#c0392b', pending: '#d89614', cancelled: '#a3aea8', written_off: '#52615a' };

export default function Dashboard() {
  const { business, can } = useAuth(); const cur = useCurrency(); const [sp] = useSearchParams();
  const [from, setFrom] = useState(addDaysStr(todayStr(), -29)); const [to, setTo] = useState(todayStr());
  const { data: d, error, loading, reload } = useLoad(() => api('/dashboard', { query: { from, to } }), [from, to, business?.id]);
  if (loading && !d) return <PageLoader />;
  if (error && !d) return <ErrorBox message={error} retry={reload} />;
  if (!d) return null;
  const t = d.totals; const empty = !t.customers && !d.recentDebts.length;
  const preset = (days: number) => { setFrom(addDaysStr(todayStr(), -days)); setTo(todayStr()); };
  return (
    <>
      <PageHeader title={`Welcome${sp.get('welcome') ? '' : ' back'}, ${business?.name}`} subtitle="Live position across all your customers and debts"
        actions={<>{can('customers.create') && <Link to="/app/customers?new=1" className="btn-secondary">+ Customer</Link>}{can('debts.create') && <Link to="/app/debts/new" className="btn-primary">+ New debt</Link>}</>} />
      {empty && <Card className="mb-6"><EmptyState title="Let's get your first debt on record" text="Add a customer, then create a debt record with a repayment arrangement. Your figures will appear here." action={<Link to="/app/customers?new=1" className="btn-primary">Add your first customer</Link>} /></Card>}
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatCard label="Total outstanding" value={money(t.outstanding, cur)} sub={`${t.active_debts} active debts`} />
        <StatCard label="Overdue" tone={t.overdue_count ? 'danger' : 'default'} value={money(t.overdue_amount, cur)} sub={`${t.overdue_count} overdue ${t.overdue_count === 1 ? 'debt' : 'debts'}`} />
        <StatCard label="Collected in period" tone="good" value={money(t.collected, cur)} sub={`${t.collectedCount} confirmed payments`} />
        <StatCard label="Awaiting confirmation" value={t.pendingPayments} sub={t.pendingPayments ? money(t.pendingAmount, cur) : 'Nothing pending'} />
        <StatCard label="Customers" value={t.customers} /><StatCard label="Active debts" value={t.active_debts} /><StatCard label="Completed debts" value={t.completed_debts} />
        <Link to="/app/payments?status=pending" className="card flex flex-col justify-center p-4 text-sm font-semibold text-brand-700 hover:bg-brand-50">{t.pendingPayments ? `Review ${t.pendingPayments} pending →` : 'View all payments →'}</Link>
      </div>

      <div className="mt-6 flex flex-wrap items-end gap-3">
        <div className="flex gap-1.5">{[['7 days', 6], ['30 days', 29], ['90 days', 89], ['1 year', 364]].map(([l, n]) => <Button key={l as string} variant="secondary" className="!px-3" onClick={() => preset(n as number)}>{l}</Button>)}</div>
        <label className="text-xs font-semibold uppercase text-ink-500">From<Input type="date" className="mt-1 !min-h-[36px]" value={from} max={to} onChange={(e) => setFrom(e.target.value)} /></label>
        <label className="text-xs font-semibold uppercase text-ink-500">To<Input type="date" className="mt-1 !min-h-[36px]" value={to} min={from} onChange={(e) => setTo(e.target.value)} /></label>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card title="Collection trend" className="lg:col-span-2">
          {d.trend.length ? <div className="h-64 px-2 py-4" role="img" aria-label="Collections over time"><ResponsiveContainer><AreaChart data={d.trend} margin={{ left: 8, right: 16 }}>
            <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#1f8a64" stopOpacity={0.35} /><stop offset="100%" stopColor="#1f8a64" stopOpacity={0} /></linearGradient></defs>
            <CartesianGrid stroke="#e8ece9" vertical={false} /><XAxis dataKey="label" tick={{ fontSize: 11 }} tickLine={false} /><YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} width={48} />
            <Tooltip formatter={(v: any) => money(Number(v), cur)} /><Area isAnimationActive={false} type="monotone" dataKey="collected" stroke="#17704f" strokeWidth={2} fill="url(#g)" /></AreaChart></ResponsiveContainer></div>
            : <EmptyState title="No collections in this period" text="Confirmed payments will chart here." />}
        </Card>
        <Card title="Debt status">
          {d.byStatus.length ? <div className="px-4 py-3"><div className="h-40" role="img" aria-label="Debt status breakdown"><ResponsiveContainer><PieChart><Pie isAnimationActive={false} data={d.byStatus} dataKey="count" nameKey="status" innerRadius={42} outerRadius={64} paddingAngle={2}>{d.byStatus.map((s: any) => <Cell key={s.status} fill={COLORS[s.status]} />)}</Pie><Tooltip formatter={(v: any, n: any) => [v, STATUS_LABEL[n] ?? n]} /></PieChart></ResponsiveContainer></div>
            <ul className="mt-2 space-y-1.5 text-sm">{d.byStatus.map((s: any) => <li key={s.status} className="flex items-center justify-between"><span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: COLORS[s.status] }} />{STATUS_LABEL[s.status]}</span><span className="num">{s.count} · {money(s.balance, cur)}</span></li>)}</ul></div>
            : <EmptyState title="No debts yet" />}
        </Card>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card title="Upcoming repayments · 14 days">
          {d.upcoming.length ? <ul className="divide-y divide-ink-100">{d.upcoming.map((u: any, i: number) => <li key={i}><Link to={`/app/debts/${u.debt_id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-ink-100/50"><div className="min-w-0"><div className="truncate text-sm font-medium">{u.customer_name}</div><div className="text-xs text-ink-400">{u.reference} · {fmtDate(u.due_date)}</div></div><div className="num text-sm font-semibold">{money(u.amount, cur)}</div></Link></li>)}</ul> : <EmptyState title="Nothing due soon" />}
        </Card>
        <Card title="Recent transactions" action={<Link to="/app/debts" className="text-sm font-semibold text-brand-700">All</Link>}>
          {d.recentDebts.length ? <ul className="divide-y divide-ink-100">{d.recentDebts.map((x: any) => <li key={x.id}><Link to={`/app/debts/${x.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-ink-100/50"><div className="min-w-0"><div className="truncate text-sm font-medium">{x.customer_name}</div><div className="truncate text-xs text-ink-400">{x.description}</div></div><div className="text-right"><div className="num text-sm font-semibold">{money(x.original_amount, cur)}</div><StatusBadge status={x.status} /></div></Link></li>)}</ul> : <EmptyState title="No transactions yet" />}
        </Card>
        <Card title="Recent payments" action={<Link to="/app/payments" className="text-sm font-semibold text-brand-700">All</Link>}>
          {d.recentPayments.length ? <ul className="divide-y divide-ink-100">{d.recentPayments.map((x: any) => <li key={x.id}><Link to={`/app/payments/${x.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-ink-100/50"><div className="min-w-0"><div className="truncate text-sm font-medium">{x.customer_name}</div><div className="text-xs text-ink-400">{fmtDate(x.payment_date)} · {x.method.replace('_', ' ')}</div></div><div className="text-right"><div className="num text-sm font-semibold">{money(x.amount, cur)}</div><StatusBadge status={x.status} /></div></Link></li>)}</ul> : <EmptyState title="No payments yet" />}
        </Card>
      </div>
    </>
  );
}
