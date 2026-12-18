import { Card, ConfirmDialog, EmptyState, ErrorBox, PageHeader, PageLoader, StatCard, StatusBadge, TableWrap, Button } from '../../components/ui';
import { useState } from 'react';
import { api, errMsg } from '../../lib/api';
import { fmtDate } from '../../lib/format';
import { useLoad } from '../../lib/hooks';
import { useToast } from '../../lib/toast';

export default function Admin() {
  const toast = useToast(); const stats = useLoad(() => api('/admin/stats'), []); const biz = useLoad(() => api('/admin/businesses'), []); const users = useLoad(() => api('/admin/users'), []);
  const [tgt, setTgt] = useState<any>(null); const [ut, setUt] = useState<any>(null);
  if (stats.loading || biz.loading) return <PageLoader />; if (stats.error) return <ErrorBox message={stats.error} />;
  const s = stats.data;
  return (
    <>
      <PageHeader title="Platform overview" subtitle="Account-level administration. Businesses' customers, debts and payments are not visible here by design." />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4"><StatCard label="Businesses" value={s.businesses} sub={`${s.active_businesses} active`} /><StatCard label="Users" value={s.users} /><StatCard label="Customer records" value={s.customers} /></div>
      <Card title="Businesses" className="mt-4">{biz.data?.length ? <TableWrap><thead><tr><th>Business</th><th>Owner</th><th>Users</th><th>Customers</th><th>Status</th><th>Created</th><th /></tr></thead><tbody className="divide-y divide-ink-100">{biz.data.map((b: any) => <tr key={b.id}><td className="font-semibold">{b.name}</td><td>{b.owner_email}</td><td>{b.users}</td><td>{b.customers}</td><td><StatusBadge status={b.status} /></td><td>{fmtDate(b.created_at)}</td><td className="text-right"><Button variant="ghost" className="!py-1" onClick={() => setTgt(b)}>{b.status === 'active' ? 'Suspend' : 'Reinstate'}</Button></td></tr>)}</tbody></TableWrap> : <EmptyState title="No businesses" />}</Card>
      <Card title="Users" className="mt-4">{users.data?.length ? <TableWrap><thead><tr><th>Name</th><th>Email</th><th>Status</th><th>Joined</th><th /></tr></thead><tbody className="divide-y divide-ink-100">{users.data.map((u: any) => <tr key={u.id}><td>{u.full_name}{u.is_platform_admin && <span className="ml-2 rounded bg-gold-100 px-1.5 text-[10px] font-bold uppercase text-gold-700">admin</span>}</td><td>{u.email}</td><td><StatusBadge status={u.status} /></td><td>{fmtDate(u.created_at)}</td><td className="text-right">{!u.is_platform_admin && <Button variant="ghost" className="!py-1" onClick={() => setUt(u)}>{u.status === 'active' ? 'Disable' : 'Enable'}</Button>}</td></tr>)}</tbody></TableWrap> : null}</Card>
      <ConfirmDialog open={!!tgt} onClose={() => setTgt(null)} danger={tgt?.status === 'active'} title={tgt?.status === 'active' ? `Suspend ${tgt?.name}?` : `Reinstate ${tgt?.name}?`} message={tgt?.status === 'active' ? 'Nobody in this business or its customer portal will be able to use it until reinstated. No data is deleted.' : 'Access will be restored.'} confirmLabel="Confirm" onConfirm={async () => { try { await api(`/admin/businesses/${tgt.id}`, { method: 'PATCH', body: { status: tgt.status === 'active' ? 'suspended' : 'active' } }); toast.success('Updated'); biz.reload(); } catch (e) { toast.error(errMsg(e)); throw e; } }} />
      <ConfirmDialog open={!!ut} onClose={() => setUt(null)} danger={ut?.status === 'active'} title={`${ut?.status === 'active' ? 'Disable' : 'Enable'} ${ut?.full_name}?`} message="This takes effect immediately." onConfirm={async () => { try { await api(`/admin/users/${ut.id}`, { method: 'PATCH', body: { status: ut.status === 'active' ? 'disabled' : 'active' } }); toast.success('Updated'); users.reload(); } catch (e) { toast.error(errMsg(e)); throw e; } }} />
    </>
  );
}
