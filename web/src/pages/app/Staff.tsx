import { FormEvent, useState } from 'react';
import { Button, Card, EmptyState, ErrorBox, Field, Input, Modal, PageHeader, PageLoader, StatusBadge, TableWrap } from '../../components/ui';
import { api, errMsg, fieldErrors } from '../../lib/api';
import { fmtDate, label } from '../../lib/format';
import { useLoad } from '../../lib/hooks';
import { useToast } from '../../lib/toast';

const GROUPS: Record<string, string> = { 'customers.view': 'View customers', 'customers.create': 'Add customers', 'customers.edit': 'Edit customers', 'debts.view': 'View debts', 'debts.create': 'Create debts', 'debts.edit': 'Edit debts / arrangements', 'payments.view': 'View payments', 'payments.record': 'Record payments', 'payments.confirm': 'Confirm / reject payments', 'payments.reverse': 'Reverse payments', 'reports.view': 'View reports', 'audit.view': 'View audit history' };
const DEFAULTS = ['customers.view', 'customers.create', 'customers.edit', 'debts.view', 'debts.create', 'payments.view', 'payments.record'];

function Perms({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  return <fieldset><legend className="label">Permissions</legend><div className="grid gap-1.5 sm:grid-cols-2">{Object.entries(GROUPS).map(([k, l]) => <label key={k} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={value.includes(k)} onChange={(e) => onChange(e.target.checked ? [...value, k] : value.filter((x) => x !== k))} />{l}</label>)}</div></fieldset>;
}

export default function Staff() {
  const toast = useToast(); const { data, error, loading, reload } = useLoad(() => api('/staff'), []);
  const [add, setAdd] = useState(false); const [edit, setEdit] = useState<any>(null); const [perms, setPerms] = useState<string[]>([]); const [busy, setBusy] = useState(false);
  const [f, setF] = useState({ fullName: '', email: '', password: '', phone: '' }); const [np, setNp] = useState(DEFAULTS); const [fe, setFe] = useState<Record<string, string>>({}); const [err, setErr] = useState('');
  if (loading && !data) return <PageLoader />;
  const create = async (e: FormEvent) => { e.preventDefault(); setBusy(true); setErr(''); setFe({}); try { await api('/staff', { body: { ...f, phone: f.phone || undefined, permissions: np } }); toast.success('Staff account created'); setAdd(false); setF({ fullName: '', email: '', password: '', phone: '' }); reload(); } catch (x) { setErr(errMsg(x)); setFe(fieldErrors(x)); } finally { setBusy(false); } };
  const patch = async (userId: string, body: object, ok: string) => { try { await api(`/staff/${userId}`, { method: 'PATCH', body }); toast.success(ok); reload(); return true; } catch (e) { toast.error(errMsg(e)); return false; } };
  return (
    <>
      <PageHeader title="Team" subtitle="Employees and what each is allowed to do" actions={<Button onClick={() => setAdd(true)}>+ Add employee</Button>} />
      {error && <ErrorBox message={error} retry={reload} />}
      <Card>{data && (data.items.length ? <TableWrap><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Added</th><th /></tr></thead>
        <tbody className="divide-y divide-ink-100">{data.items.map((s: any) => <tr key={s.user_id}><td className="font-semibold">{s.full_name}</td><td>{s.email}</td><td>{label(s.role)}{s.role === 'staff' && <div className="text-xs text-ink-400">{s.permissions.length} permissions</div>}</td><td><StatusBadge status={s.status} /></td><td>{fmtDate(s.created_at)}</td>
          <td className="space-x-1 whitespace-nowrap text-right">{s.role === 'staff' && <><Button variant="secondary" className="!px-2.5 !py-1" onClick={() => { setEdit(s); setPerms(s.permissions); }}>Permissions</Button><Button variant="ghost" className="!px-2.5 !py-1" onClick={() => patch(s.user_id, { status: s.status === 'active' ? 'disabled' : 'active' }, s.status === 'active' ? 'Account disabled' : 'Account enabled')}>{s.status === 'active' ? 'Disable' : 'Enable'}</Button></>}</td></tr>)}</tbody></TableWrap> : <EmptyState title="No team members" />)}</Card>
      <Modal open={add} wide onClose={() => setAdd(false)} title="Add employee" footer={<><Button variant="secondary" onClick={() => setAdd(false)}>Cancel</Button><Button loading={busy} onClick={(e) => create(e as any)}>Create account</Button></>}>
        <form onSubmit={create} className="space-y-4">{err && !Object.keys(fe).length && <ErrorBox message={err} />}
          <div className="grid gap-4 sm:grid-cols-2"><Field label="Full name" error={fe.fullName}><Input required value={f.fullName} onChange={(e) => setF({ ...f, fullName: e.target.value })} /></Field><Field label="Email" error={fe.email}><Input type="email" required value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
            <Field label="Temporary password" error={fe.password} hint="Share it securely; they can change it after signing in"><Input type="text" required minLength={8} autoComplete="off" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field><Field label="Phone (optional)"><Input value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></Field></div>
          <Perms value={np} onChange={setNp} /><button type="submit" className="hidden" /></form>
      </Modal>
      <Modal open={!!edit} wide onClose={() => setEdit(null)} title={`Permissions · ${edit?.full_name ?? ''}`} footer={<><Button variant="secondary" onClick={() => setEdit(null)}>Cancel</Button><Button loading={busy} onClick={async () => { setBusy(true); if (await patch(edit.user_id, { permissions: perms }, 'Permissions updated')) setEdit(null); setBusy(false); }}>Save</Button></>}>
        <Perms value={perms} onChange={setPerms} /><p className="mt-3 text-xs text-ink-400">Changes apply immediately and are recorded in the audit history.</p>
      </Modal>
    </>
  );
}
