import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Button, Card, EmptyState, ErrorBox, Input, PageHeader, PageLoader, Select, StatusBadge, TableWrap } from '../../components/ui';
import { api, errMsg, openFile } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { fmtDate, money } from '../../lib/format';
import { useDebounced, useLoad } from '../../lib/hooks';
import { useToast } from '../../lib/toast';

const TYPES = [['outstanding', 'Outstanding debt'], ['overdue', 'Overdue debt'], ['customer-debt', 'Customer debt'], ['payment-history', 'Payment history'], ['collections', 'Collections'], ['completed', 'Completed debts'], ['categories', 'By category'], ['employee-activity', 'Employee activity']];
const PIE = ['#17704f', '#2b7bb9', '#d89614', '#c0392b', '#76847d', '#7b5ea7'];

export default function Reports() {
  const { isOwner, business } = useAuth(); const toast = useToast();
  const [type, setType] = useState('outstanding'); const [from, setFrom] = useState(''); const [to, setTo] = useState(''); const [search, setSearch] = useState(''); const q = useDebounced(search);
  const { data: r, error, loading, reload } = useLoad(() => api(`/reports/${type}`, { query: { from, to, search: q } }), [type, from, to, q, business?.id]);
  const cur = r?.currency ?? business?.currency ?? 'MYR';
  const cell = (c: any, v: any) => v == null || v === '' ? '—' : c.type === 'money' ? money(v, cur) : c.type === 'date' ? fmtDate(String(v)) : c.key === 'status' ? <StatusBadge status={v} /> : c.key === 'method' ? String(v).replace('_', ' ') : v;
  const exp = (format: 'csv' | 'pdf') => openFile(`/reports/${type}`, { from, to, search: q, format }, `${type}-report.${format}`).catch((e) => toast.error(errMsg(e)));
  return (
    <>
      <PageHeader title="Reports & analytics" subtitle="Filter, review and export" actions={<><Button variant="secondary" onClick={() => exp('csv')}>Export CSV</Button><Button variant="secondary" onClick={() => exp('pdf')}>Export PDF</Button></>} />
      <div role="tablist" aria-label="Report type" className="mb-4 flex gap-1.5 overflow-x-auto pb-1">{TYPES.filter(([k]) => k !== 'employee-activity' || isOwner).map(([k, l]) => <button key={k} role="tab" aria-selected={type === k} onClick={() => setType(k)} className={`whitespace-nowrap rounded-full px-4 py-2 text-sm font-semibold ${type === k ? 'bg-brand-800 text-white' : 'bg-white text-ink-700 ring-1 ring-ink-200 hover:bg-ink-100'}`}>{l}</button>)}</div>
      <Card>
        <div className="grid gap-3 border-b border-ink-100 p-4 sm:grid-cols-[1fr_auto_auto]"><Input type="search" aria-label="Search" placeholder="Search customer, reference or description" value={search} onChange={(e) => setSearch(e.target.value)} />
          <label className="flex items-center gap-2 text-xs font-semibold uppercase text-ink-500">From<Input type="date" value={from} max={to || undefined} onChange={(e) => setFrom(e.target.value)} /></label>
          <label className="flex items-center gap-2 text-xs font-semibold uppercase text-ink-500">To<Input type="date" value={to} min={from || undefined} onChange={(e) => setTo(e.target.value)} /></label></div>
        {error && <div className="p-4"><ErrorBox message={error} retry={reload} /></div>}
        {loading && !r ? <PageLoader /> : r && <>
          <div className="grid gap-3 p-4 sm:grid-cols-3">{r.summary.map((s: any) => <div key={s.label} className="rounded-lg bg-brand-50/60 px-4 py-3"><div className="text-xs font-semibold uppercase text-ink-500">{s.label}</div><div className="num text-2xl font-semibold">{s.type === 'money' ? money(s.value, cur) : s.value}</div></div>)}</div>
          {r.chart && r.rows.length > 0 && <div className="h-64 px-4" role="img" aria-label={`${r.title} chart`}><ResponsiveContainer>{r.chart.type === 'pie'
            ? <PieChart><Pie isAnimationActive={false} data={r.rows} dataKey={r.chart.valueKey} nameKey={r.chart.labelKey} outerRadius={90} label={(e: any) => e[r.chart.labelKey]}>{r.rows.map((_: any, i: number) => <Cell key={i} fill={PIE[i % PIE.length]} />)}</Pie><Tooltip formatter={(v: any) => money(Number(v), cur)} /></PieChart>
            : <BarChart data={r.rows.slice(0, 12)} margin={{ left: 8, right: 8 }}><CartesianGrid stroke="#e8ece9" vertical={false} /><XAxis dataKey={r.chart.labelKey} tick={{ fontSize: 11 }} tickLine={false} interval={0} height={50} angle={-15} textAnchor="end" /><YAxis tick={{ fontSize: 11 }} tickLine={false} axisLine={false} width={50} /><Tooltip formatter={(v: any) => (r.chart.valueKey === 'actions' ? v : money(Number(v), cur))} /><Bar isAnimationActive={false} dataKey={r.chart.valueKey} fill="#17704f" radius={[4, 4, 0, 0]} /></BarChart>}</ResponsiveContainer></div>}
          {r.rows.length ? <TableWrap><thead><tr>{r.columns.map((c: any) => <th key={c.key} className={c.type === 'money' || c.type === 'number' ? 'text-right' : ''}>{c.label}</th>)}</tr></thead><tbody className="divide-y divide-ink-100">{r.rows.map((row: any, i: number) => <tr key={i}>{r.columns.map((c: any) => <td key={c.key} className={c.type === 'money' || c.type === 'number' ? 'num text-right' : ''}>{cell(c, row[c.key])}</td>)}</tr>)}</tbody></TableWrap> : <EmptyState title="No data for these filters" text="Adjust the date range or search." />}</>}
      </Card>
    </>
  );
}
