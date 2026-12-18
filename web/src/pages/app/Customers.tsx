import { FormEvent, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Button, Card, EmptyState, ErrorBox, Field, Input, Modal, PageHeader, PageLoader, Pagination, Select, StatusBadge, Textarea, TableWrap } from '../../components/ui';
import { useCurrency } from '../../components/shared';
import { api, errMsg, fieldErrors } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { fmtDate, money } from '../../lib/format';
import { useDebounced, useLoad } from '../../lib/hooks';
import { useToast } from '../../lib/toast';

export function CustomerForm({ initial, onSaved, onClose, open, id }: { initial?: any; onSaved: (c: any) => void; onClose: () => void; open: boolean; id?: string }) {
  const toast = useToast();
  const blank = { fullName: '', phone: '', email: '', address: '', notes: '', status: 'active' };
  const [f, setF] = useState(initial ? { fullName: initial.full_name, phone: initial.phone, email: initial.email ?? '', address: initial.address ?? '', notes: initial.notes ?? '', status: initial.status } : blank);
  const [busy, setBusy] = useState(false); const [err, setErr] = useState(''); const [fe, setFe] = useState<Record<string, string>>({});
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(''); setFe({});
    try { const r = await api(id ? `/customers/${id}` : '/customers', { method: id ? 'PATCH' : 'POST', body: { ...f, email: f.email || undefined, address: f.address || undefined, notes: f.notes || undefined } }); toast.success(id ? 'Customer updated' : 'Customer added'); onClose(); onSaved(r); }
    catch (x) { setErr(errMsg(x)); setFe(fieldErrors(x)); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} title={id ? 'Edit customer' : 'Add customer'} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button loading={busy} onClick={(e) => submit(e as any)}>Save</Button></>}>
      <form onSubmit={submit} className="space-y-4">
        {err && !Object.keys(fe).length && <ErrorBox message={err} />}
        <Field label="Full name" error={fe.fullName}><Input required value={f.fullName} onChange={set('fullName')} /></Field>
        <div className="grid gap-4 sm:grid-cols-2"><Field label="Phone" error={fe.phone}><Input type="tel" required value={f.phone} onChange={set('phone')} /></Field><Field label="Email (optional)" error={fe.email}><Input type="email" value={f.email} onChange={set('email')} /></Field></div>
        <Field label="Address (optional)"><Input value={f.address} onChange={set('address')} /></Field>
        {id && <Field label="Status"><Select value={f.status} onChange={set('status')}><option value="active">Active</option><option value="inactive">Inactive</option><option value="blocked">Blocked (no new debts, no portal)</option></Select></Field>}
        <Field label="Notes (optional)"><Textarea value={f.notes} onChange={set('notes')} /></Field>
        <button type="submit" className="hidden" />
      </form>
    </Modal>
  );
}

export default function Customers() {
  const { can, business } = useAuth(); const cur = useCurrency(); const nav = useNavigate(); const [sp, setSp] = useSearchParams();
  const [search, setSearch] = useState(''); const q = useDebounced(search); const [status, setStatus] = useState(''); const [sort, setSort] = useState('name'); const [dir, setDir] = useState('asc'); const [page, setPage] = useState(1); const [hasBalance, setHasBalance] = useState('');
  const { data, error, loading, reload } = useLoad(() => api('/customers', { query: { search: q, status, sort, dir, page, hasBalance } }), [q, status, sort, dir, page, hasBalance, business?.id]);
  const th = (k: string, l: string, right?: boolean) => <th className={right ? 'text-right' : ''}><button className="font-semibold uppercase" onClick={() => { if (sort === k) setDir(dir === 'asc' ? 'desc' : 'asc'); else { setSort(k); setDir('asc'); } setPage(1); }}>{l}{sort === k ? (dir === 'asc' ? ' ↑' : ' ↓') : ''}</button></th>;
  return (
    <>
      <PageHeader title="Customers" subtitle="People and businesses who owe you, or may owe you in future" actions={can('customers.create') && <Button onClick={() => setSp({ new: '1' })}>+ Add customer</Button>} />
      <Card>
        <div className="grid gap-3 border-b border-ink-100 p-4 sm:grid-cols-[1fr_auto_auto]">
          <Input type="search" aria-label="Search customers" placeholder="Search by name, phone or email" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
          <Select aria-label="Status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option><option value="active">Active</option><option value="inactive">Inactive</option><option value="blocked">Blocked</option></Select>
          <Select aria-label="Balance" value={hasBalance} onChange={(e) => { setHasBalance(e.target.value); setPage(1); }}><option value="">Any balance</option><option value="true">Owes money</option></Select>
        </div>
        {error && <div className="p-4"><ErrorBox message={error} retry={reload} /></div>}
        {loading && !data ? <PageLoader /> : data && !data.items.length ? <EmptyState title={q || status || hasBalance ? 'No customers match your filters' : 'No customers yet'} text={q ? undefined : 'Add a customer to start recording debts.'} action={!q && can('customers.create') && <Button onClick={() => setSp({ new: '1' })}>Add customer</Button>} /> : data && (
          <>
            <TableWrap><thead><tr>{th('name', 'Customer')}<th>Phone</th><th>Status</th>{th('outstanding', 'Outstanding', true)}<th className="text-right">Repaid</th>{th('created', 'Since')}</tr></thead>
              <tbody className="divide-y divide-ink-100">{data.items.map((c: any) => (
                <tr key={c.id} className="cursor-pointer hover:bg-ink-100/40" onClick={() => nav(`/app/customers/${c.id}`)}>
                  <td><Link to={`/app/customers/${c.id}`} className="font-semibold text-brand-800 hover:underline" onClick={(e) => e.stopPropagation()}>{c.full_name}</Link>{c.has_portal && <span className="ml-2 rounded bg-ink-100 px-1.5 py-0.5 text-[10px] font-bold uppercase text-ink-500">Portal</span>}</td>
                  <td className="whitespace-nowrap">{c.phone}</td><td><StatusBadge status={c.status} /></td>
                  <td className={`num text-right font-semibold ${c.outstanding > 0 ? '' : 'text-ink-300'}`}>{money(c.outstanding, cur)}</td><td className="num text-right text-ink-500">{money(c.total_repaid, cur)}</td><td className="whitespace-nowrap text-ink-500">{fmtDate(c.created_at)}</td>
                </tr>))}</tbody></TableWrap>
            <Pagination page={data.page} pageSize={data.pageSize} total={data.total} onPage={setPage} />
          </>)}
      </Card>
      {sp.get('new') && <CustomerForm open onClose={() => setSp({})} onSaved={(c) => nav(`/app/customers/${c.id}`)} />}
    </>
  );
}
