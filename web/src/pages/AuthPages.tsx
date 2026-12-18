import { FormEvent, ReactNode, useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { Button, Field, Input, Logo, PageLoader, ErrorBox } from '../components/ui';
import { api, errMsg, fieldErrors } from '../lib/api';
import { Me, useAuth } from '../lib/auth';

function Frame({ title, subtitle, children, footer }: { title: string; subtitle?: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-paper px-4 py-10">
      <Link to="/" className="mb-8"><Logo /></Link>
      <div className="card w-full max-w-md p-6 sm:p-8"><h1 className="text-2xl font-semibold">{title}</h1>{subtitle && <p className="mt-1 text-sm text-ink-500">{subtitle}</p>}<div className="mt-6">{children}</div></div>
      {footer && <p className="mt-5 text-sm text-ink-500">{footer}</p>}
    </div>
  );
}
const land = (m: Me) => (m.businesses.length ? '/app' : m.customerAccounts.length ? '/portal' : m.user.isPlatformAdmin ? '/admin' : '/');

export function Login() {
  const { setSession, me, loading } = useAuth(); const nav = useNavigate(); const loc = useLocation();
  const [email, setEmail] = useState(''); const [password, setPassword] = useState(''); const [busy, setBusy] = useState(false); const [err, setErr] = useState('');
  const [challenge, setChallenge] = useState('');
  const [twoFactorCode, setTwoFactorCode] = useState('');
  useEffect(() => { if (!loading && me) nav(land(me), { replace: true }); }, [me, loading, nav]);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr('');
    try {
      if (challenge) {
        const m = await api<Me>('/auth/2fa/verify', { body: { challenge, code: twoFactorCode } });
        setSession(m); nav((loc.state as any)?.from ?? land(m), { replace: true });
      } else {
        const r = await api<Me | { requires2fa: true; challenge: string }>('/auth/login', { body: { email, password } });
        if ('requires2fa' in r) setChallenge(r.challenge);
        else { setSession(r); nav((loc.state as any)?.from ?? land(r), { replace: true }); }
      }
    }
    catch (x) { setErr(errMsg(x)); } finally { setBusy(false); }
  };
  return (
    <Frame title="Welcome back" subtitle="Sign in to your LDTS account" footer={<>New business? <Link to="/register" className="font-semibold text-brand-700 underline">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        {err && <ErrorBox message={err} />}
        {challenge ? (
          <Field label="Authenticator or recovery code"><Input inputMode="text" autoComplete="one-time-code" required value={twoFactorCode} onChange={(e) => setTwoFactorCode(e.target.value)} /></Field>
        ) : (
          <>
            <Field label="Email"><Input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <Field label="Password"><Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
            <div className="text-right"><Link to="/forgot-password" className="text-sm font-semibold text-brand-700 underline">Forgot password?</Link></div>
          </>
        )}
        <Button type="submit" loading={busy} className="w-full">{challenge ? 'Verify and sign in' : 'Sign in'}</Button>
      </form>
    </Frame>
  );
}

export function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [err, setErr] = useState('');
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr('');
    try { await api('/auth/forgot-password', { body: { email } }); setDone(true); }
    catch (x) { setErr(errMsg(x)); }
    finally { setBusy(false); }
  };
  return (
    <Frame title="Reset your password" subtitle="Enter your email to request reset instructions. We will not reveal whether the account exists." footer={<Link to="/login" className="font-semibold text-brand-700 underline">Back to sign in</Link>}>
      {done ? <div role="status" className="rounded-xl border border-brand-200 bg-brand-50 p-4 text-sm text-brand-800">If an account exists for that email, reset instructions will be delivered when email credentials are configured.</div> :
        <form onSubmit={submit} className="space-y-4">
          {err && <ErrorBox message={err} />}
          <Field label="Email"><Input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <Button type="submit" loading={busy} className="w-full">Send reset instructions</Button>
        </form>}
    </Frame>
  );
}

export function ResetPassword() {
  const { token } = useParams();
  const nav = useNavigate();
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr('');
    try { await api('/auth/reset-password', { body: { token, newPassword: password } }); nav('/login', { replace: true }); }
    catch (x) { setErr(errMsg(x)); }
    finally { setBusy(false); }
  };
  return (
    <Frame title="Choose a new password" subtitle="This link is valid for 30 minutes.">
      <form onSubmit={submit} className="space-y-4">
        {err && <ErrorBox message={err} />}
        <Field label="New password" hint="At least 8 characters with a letter and a number"><Input type="password" required minLength={8} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Button type="submit" loading={busy} className="w-full">Update password</Button>
      </form>
    </Frame>
  );
}

export function Register() {
  const { setSession } = useAuth(); const nav = useNavigate();
  const [f, setF] = useState({ fullName: '', email: '', password: '', businessName: '', businessType: 'retail', phone: '' });
  const [busy, setBusy] = useState(false); const [err, setErr] = useState(''); const [fe, setFe] = useState<Record<string, string>>({});
  const set = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr(''); setFe({});
    try { const m = await api<Me>('/auth/register', { body: { ...f, phone: f.phone || undefined } }); setSession(m); nav('/app?welcome=1', { replace: true }); }
    catch (x) { setErr(errMsg(x)); setFe(fieldErrors(x)); } finally { setBusy(false); }
  };
  return (
    <Frame title="Set up your business" subtitle="Create your owner account and your business in one step." footer={<>Already registered? <Link to="/login" className="font-semibold text-brand-700 underline">Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        {err && !Object.keys(fe).length && <ErrorBox message={err} />}
        <Field label="Business name" error={fe.businessName}><Input required value={f.businessName} onChange={set('businessName')} /></Field>
        <Field label="Type of business"><select className="input" value={f.businessType} onChange={set('businessType')}>{['retail', 'services', 'electronics', 'lending', 'wholesale', 'general'].map((t) => <option key={t} value={t}>{t[0].toUpperCase() + t.slice(1)}</option>)}</select></Field>
        <Field label="Your full name" error={fe.fullName}><Input required autoComplete="name" value={f.fullName} onChange={set('fullName')} /></Field>
        <Field label="Email" error={fe.email}><Input type="email" required autoComplete="username" value={f.email} onChange={set('email')} /></Field>
        <Field label="Phone (optional)" error={fe.phone}><Input type="tel" autoComplete="tel" value={f.phone} onChange={set('phone')} /></Field>
        <Field label="Password" error={fe.password} hint="At least 8 characters with a letter and a number"><Input type="password" required minLength={8} autoComplete="new-password" value={f.password} onChange={set('password')} /></Field>
        <Button type="submit" loading={busy} className="w-full">Create account</Button>
      </form>
    </Frame>
  );
}

export function AcceptInvite() {
  const { token } = useParams(); const { setSession } = useAuth(); const nav = useNavigate();
  const [info, setInfo] = useState<{ email: string; customerName: string; businessName: string } | null>(null); const [bad, setBad] = useState(false);
  const [password, setPassword] = useState(''); const [busy, setBusy] = useState(false); const [err, setErr] = useState('');
  useEffect(() => { api(`/auth/invitations/${token}`).then(setInfo).catch(() => setBad(true)); }, [token]);
  if (bad) return <Frame title="Invitation unavailable" subtitle="This link is invalid, expired or already used. Ask the business to send you a new invitation."><Link to="/login" className="btn-secondary w-full">Go to sign in</Link></Frame>;
  if (!info) return <PageLoader />;
  const submit = async (e: FormEvent) => { e.preventDefault(); setBusy(true); setErr(''); try { const m = await api<Me>(`/auth/invitations/${token}/accept`, { body: { password } }); setSession(m); nav('/portal', { replace: true }); } catch (x) { setErr(errMsg(x)); } finally { setBusy(false); } };
  return (
    <Frame title={`Hello, ${info.customerName.split(' ')[0]}`} subtitle={`${info.businessName} has invited you to view your account online.`}>
      <form onSubmit={submit} className="space-y-4">{err && <ErrorBox message={err} />}
        <Field label="Email"><Input value={info.email} disabled /></Field>
        <Field label="Choose a password" hint="If you already have an LDTS account with this email, enter its current password to link it."><Input type="password" required minLength={8} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Button type="submit" loading={busy} className="w-full">Activate my account</Button></form>
    </Frame>
  );
}
