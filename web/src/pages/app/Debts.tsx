import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Card, EmptyState, ErrorBox, Input, PageHeader, PageLoader, Pagination, Select, StatusBadge, TableWrap } from '../../components/ui';
import { useCurrency } from '../../components/shared';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { fmtDate, money } from '../../lib/format';
import { useDebounced, useLoad } from '../../lib/hooks';

export default function Debts() {
  const { can, business } = useAuth(); const cur = useCurrency(); const nav = useNavigate(); const [sp] = useSearchParams();
  const [search, setSearch] = useState(''); const q = useDebounced(search); const [status, setStatus] = useState(sp.get('status') ?? ''); const [categoryId, setCat] = useState(''); const [sort, setSort] = useState('date'); const [dir, setDir] = useState('desc'); const [page, setPage] = useState(1);
  const cats = useLoad(() => api('/categories'), [business?.id]);
  const { data, error, loading, reload } = useLoad(() => api('/debts', { query: { search: q, status, categoryId, sort, dir, page } }), [q, status, categoryId, sort, dir, page, business?.id]);
  const th = (k: string, l: string, right?: boolean) => <th className={right ? 'text-right' : ''}><button className="font-semibold uppercase" onClick={() => { if (sort === k) setDir(dir === 'asc' ? 'desc' : 'asc'); else { setSort(k); setDir('desc'); } setPage(1); }}>{l}{sort === k ? (dir === 'asc' ? ' ↑' : ' ↓') : ''}</button></th>;
  return (
    <>
      <PageHeader title="Debts & transactions" subtitle="Every amount owed to your business" actions={can('debts.create') && <Link to="/app/debts/new" className="btn-primary">+ New debt</Link>} />
      <Card>
        <div className="grid gap-3 border-b border-ink-100 p-4 sm:grid-cols-[1fr_auto_auto]">
          <Input type="search" aria-label="Search debts" placeholder="Search reference, description or customer" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
          <Select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option><option value="active">Active (owing)</option><option value="overdue">Overdue</option><option value="unpaid">Unpaid</option><option value="partially_paid">Partially paid</option><option value="paid">Paid</option><option value="pending">Pending</option><option value="cancelled">Cancelled</option><option value="written_off">Written off</option></Select>
          <Select aria-label="Category" value={categoryId} onChange={(e) => { setCat(e.target.value); setPage(1); }}><option value="">All categories</option>{(cats.data ?? []).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>
        </div>
        {error && <div className="p-4"><ErrorBox message={error} retry={reload} /></div>}
        {loading && !data ? <PageLoader /> : data && !data.items.length ? <EmptyState title="No debts found" text="Try different filters, or record a new debt." action={can('debts.create') && <Link to="/app/debts/new" className="btn-primary">New debt</Link>} /> : data && (
          <><TableWrap><thead><tr>{th('date', 'Reference')}<th>Customer</th><th>Category</th>{th('due', 'Due')}<th>Status</th>{th('amount', 'Original', true)}{th('balance', 'Balance', true)}</tr></thead>
            <tbody className="divide-y divide-ink-100">{data.items.map((d: any) => <tr key={d.id} className="cursor-pointer hover:bg-ink-100/40" onClick={() => nav(`/app/debts/${d.id}`)}>
              <td><Link to={`/app/debts/${d.id}`} className="font-semibold text-brand-800 hover:underline" onClick={(e) => e.stopPropagation()}>{d.reference}</Link><div className="max-w-[16rem] truncate text-xs text-ink-400">{d.description}</div></td>
              <td>{d.customer_name}</td><td className="text-ink-500">{d.category ?? '—'}</td><td className="whitespace-nowrap">{fmtDate(d.due_date)}</td><td><StatusBadge status={d.status} /></td>
              <td className="num text-right">{money(d.original_amount, cur)}</td><td className="num text-right font-semibold">{money(d.balance, cur)}{d.pending_paid > 0 && <div className="text-[11px] font-normal text-amber-700">{money(d.pending_paid, cur)} pending</div>}</td></tr>)}</tbody></TableWrap>
            <Pagination page={data.page} pageSize={data.pageSize} total={data.total} onPage={setPage} /></>)}
      </Card>
    </>
  );
}
