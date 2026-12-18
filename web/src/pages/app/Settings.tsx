import { useEffect, useState } from 'react';
import { Button, Card, ErrorBox, Field, Input, PageHeader, PageLoader, Select } from '../../components/ui';
import { api, errMsg } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useLoad } from '../../lib/hooks';
import { useToast } from '../../lib/toast';

const Toggle = ({ label, hint, checked, onChange }: { label: string; hint: string; checked: boolean; onChange: (v: boolean) => void }) => (
  <label className="flex cursor-pointer items-start gap-3 py-3"><input type="checkbox" className="mt-1 h-4 w-4" checked={checked} onChange={(e) => onChange(e.target.checked)} /><span><span className="block text-sm font-semibold">{label}</span><span className="block text-xs text-ink-500">{hint}</span></span></label>
);

export default function Settings() {
  const toast = useToast(); const { refresh, business } = useAuth(); const { data, error, loading, reload } = useLoad(() => api('/settings'), [business?.id]);
  const cats = useLoad(() => api('/categories'), [business?.id]);
  const [b, setB] = useState<any>(null); const [s, setS] = useState<any>(null); const [busy, setBusy] = useState(false); const [methods, setMethods] = useState(''); const [cat, setCat] = useState('');
  const [totpCode, setTotpCode] = useState(''); const [totpSetup, setTotpSetup] = useState<any>(null); const [totpBusy, setTotpBusy] = useState(false);
  useEffect(() => { if (data) { setB({ name: data.business.name, businessType: data.business.business_type, phone: data.business.phone ?? '', email: data.business.email ?? '', address: data.business.address ?? '' }); const x = data.settings; setS({ staffPaymentsNeedConfirmation: x.staff_payments_need_confirmation, allowCustomerPaymentSubmission: x.allow_customer_payment_submission, allowAdjustments: x.allow_adjustments, reminderDaysBefore: x.reminder_days_before, referencePrefix: x.reference_prefix, require2fa: x.require_2fa, requireEmailVerification: x.require_email_verification }); setMethods(x.payment_methods.join(', ')); } }, [data]);
  if (loading && !data) return <PageLoader />;
  if (error) return <ErrorBox message={error} retry={reload} />;
  if (!b || !s) return null;
  const save = async () => { setBusy(true); try { await api('/settings', { method: 'PATCH', body: { business: b, settings: { ...s, reminderDaysBefore: Number(s.reminderDaysBefore), paymentMethods: methods.split(',').map((x) => x.trim().toLowerCase().replace(/\s+/g, '_')).filter(Boolean) } } }); toast.success('Settings saved'); await refresh(); reload(); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); } };
  const addCat = async () => { try { await api('/categories', { body: { name: cat } }); setCat(''); cats.reload(); toast.success('Category added'); } catch (e) { toast.error(errMsg(e)); } };
  const startTotp = async () => { setTotpBusy(true); try { setTotpSetup(await api('/auth/2fa/setup')); } catch (e) { toast.error(errMsg(e)); } finally { setTotpBusy(false); } };
  const enableTotp = async () => { setTotpBusy(true); try { await api('/auth/2fa/enable', { body: { code: totpCode } }); toast.success('Two-factor authentication enabled'); setTotpSetup(null); setTotpCode(''); await refresh(); } catch (e) { toast.error(errMsg(e)); } finally { setTotpBusy(false); } };
  return (
    <>
      <PageHeader title="Settings" subtitle="Business profile and rules. Every rule here is configurable, since nothing is assumed." actions={<Button loading={busy} onClick={save}>Save changes</Button>} />
      <div className="grid max-w-4xl gap-4">
        <Card title="Business profile"><div className="grid gap-4 p-5 sm:grid-cols-2"><Field label="Business name"><Input value={b.name} onChange={(e) => setB({ ...b, name: e.target.value })} /></Field><Field label="Type"><Input value={b.businessType} onChange={(e) => setB({ ...b, businessType: e.target.value })} /></Field><Field label="Phone"><Input value={b.phone} onChange={(e) => setB({ ...b, phone: e.target.value })} /></Field><Field label="Email"><Input type="email" value={b.email} onChange={(e) => setB({ ...b, email: e.target.value })} /></Field><Field label="Address" className="sm:col-span-2"><Input value={b.address} onChange={(e) => setB({ ...b, address: e.target.value })} /></Field></div></Card>
        <Card title="Payment & debt rules"><div className="divide-y divide-ink-100 px-5">
          <Toggle label="Staff payments need owner confirmation" hint="When on, payments recorded by employees without the confirm permission stay Pending and do not reduce balances until confirmed." checked={s.staffPaymentsNeedConfirmation} onChange={(v) => setS({ ...s, staffPaymentsNeedConfirmation: v })} />
          <Toggle label="Customers can submit payment details in the portal" hint="Submissions are always Pending until you confirm them." checked={s.allowCustomerPaymentSubmission} onChange={(v) => setS({ ...s, allowCustomerPaymentSubmission: v })} />
          <Toggle label="Allow owner adjustments (discounts, agreed fees, corrections)" hint="Off by default. No interest, late fees or penalties are ever applied automatically." checked={s.allowAdjustments} onChange={(v) => setS({ ...s, allowAdjustments: v })} />
          <div className="grid gap-4 py-4 sm:grid-cols-3"><Field label="Payment methods" hint="Comma-separated, e.g. cash, bank_transfer, e_wallet, cheque"><Input value={methods} onChange={(e) => setMethods(e.target.value)} /></Field><Field label="Remind before due (days)"><Input type="number" min="0" max="60" value={s.reminderDaysBefore} onChange={(e) => setS({ ...s, reminderDaysBefore: e.target.value })} /></Field><Field label="Reference prefix"><Input maxLength={8} value={s.referencePrefix} onChange={(e) => setS({ ...s, referencePrefix: e.target.value })} /></Field></div></div></Card>
        <Card title="Account security"><div className="divide-y divide-ink-100 px-5">
          <Toggle label="Require two-factor authentication for owners" hint="Owners must set up an authenticator app before they can sign in." checked={s.require2fa} onChange={(v) => setS({ ...s, require2fa: v })} />
          <Toggle label="Require email verification for new registrations" hint="Default is off. Provider delivery must be configured before enabling verification." checked={s.requireEmailVerification} onChange={(v) => setS({ ...s, requireEmailVerification: v })} />
          <div className="py-4"><Button variant="secondary" loading={totpBusy} onClick={startTotp}>Set up my authenticator</Button>
            {totpSetup && <div className="mt-4 max-w-xl space-y-3 rounded-xl border border-ink-200 p-4"><p className="text-sm text-ink-600">Add this setup URI to an authenticator app:</p><code className="block break-all rounded bg-ink-50 p-2 text-xs">{totpSetup.otpauthUri}</code><p className="text-sm font-semibold">Recovery codes — store these securely</p><div className="grid gap-1 text-sm sm:grid-cols-2">{totpSetup.recoveryCodes.map((c: string) => <code key={c}>{c}</code>)}</div><Field label="Authenticator code"><Input inputMode="numeric" value={totpCode} onChange={(e) => setTotpCode(e.target.value)} /></Field><Button loading={totpBusy} onClick={enableTotp}>Enable two-factor authentication</Button></div>}
          </div></div></Card>
        <Card title="Debt categories"><div className="p-5"><ul className="mb-4 flex flex-wrap gap-2">{(cats.data ?? []).map((c: any) => <li key={c.id}><button onClick={async () => { await api(`/categories/${c.id}`, { method: 'PATCH', body: { active: !c.active } }); cats.reload(); }} title={c.active ? 'Click to deactivate' : 'Click to reactivate'} className={`rounded-full px-3 py-1 text-sm font-medium ring-1 ${c.active ? 'bg-brand-50 text-brand-800 ring-brand-200' : 'bg-ink-100 text-ink-400 line-through ring-ink-200'}`}>{c.name}</button></li>)}</ul>
          <div className="flex max-w-md gap-2"><Input aria-label="New category" placeholder="New category, e.g. Tuition fees" value={cat} onChange={(e) => setCat(e.target.value)} /><Button variant="secondary" disabled={cat.trim().length < 2} onClick={addCat}>Add</Button></div></div></Card>
        <Card title="External notifications"><div className="space-y-2 p-5 text-sm text-ink-500"><p>WhatsApp, SMS and email reminders are <strong>not connected</strong>. They need provider credentials (e.g. a WhatsApp Business API, SMS gateway or SMTP service). In-app notifications and portal reminders work now.</p><Select disabled aria-label="Channels" value=""><option>No external channel configured</option></Select></div></Card>
      </div>
    </>
  );
}
