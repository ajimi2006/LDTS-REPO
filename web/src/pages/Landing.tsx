import { Link } from 'react-router-dom';
import { Logo } from '../components/ui';
import { useAuth } from '../lib/auth';

const FEATURES = [
  ['Every kind of debt', 'Credit sales, services, personal and business loans or instalment deals — one flexible record, not a rigid monthly template.'],
  ['Repayments your way', 'One-time, instalment, flexible or partial. Change an arrangement any time; the full history stays on file.'],
  ['Balances you can trust', 'Balances are calculated on the server from confirmed payments. Pending payments never count until you confirm them.'],
  ['Spot trouble early', 'Overdue debts surface on your dashboard with reminders for you and your customer, with no spreadsheets to scan.'],
  ['A portal for customers', 'Customers see their own balance, schedule and receipts from their phone — and can submit proof of payment.'],
  ['Accountable teams', 'Give staff only the permissions they need. Every payment, edit and reversal is written to a tamper-proof audit trail.'],
];

export default function Landing() {
  const { me } = useAuth();
  const home = me ? (me.businesses.length ? '/app' : me.customerAccounts.length ? '/portal' : me.user.isPlatformAdmin ? '/admin' : '/login') : '/login';
  return (
    <div className="min-h-screen bg-paper">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
        <Logo />
        <nav className="flex items-center gap-2"><Link to={home} className="btn-ghost">{me ? 'Open app' : 'Sign in'}</Link>{!me && <Link to="/register" className="btn-primary">Start free</Link>}</nav>
      </header>
      <section className="mx-auto grid max-w-6xl gap-10 px-5 pb-16 pt-8 lg:grid-cols-[1.1fr_.9fr] lg:items-center lg:pt-16">
        <div>
          <p className="mb-4 inline-block rounded-full bg-gold-100 px-3 py-1 text-xs font-bold uppercase tracking-wider text-gold-700">For micro-businesses and independent owners</p>
          <h1 className="text-4xl font-semibold leading-[1.08] sm:text-5xl lg:text-[3.4rem]">Know who owes you,<br />how much, and <em className="text-brand-700">when.</em></h1>
          <p className="mt-5 max-w-xl text-lg text-ink-500">LDTS replaces the notebook and the spreadsheet. Record what customers owe, agree a repayment plan, log every payment, and see your outstanding balance — always accurate, always auditable.</p>
          <div className="mt-8 flex flex-wrap gap-3"><Link to="/register" className="btn-primary !px-6 !py-3 text-base">Create your business account</Link><Link to="/login" className="btn-secondary !px-6 !py-3 text-base">Sign in</Link></div>
          <p className="mt-4 text-sm text-ink-400">Each business is fully isolated. Your customers' data is never visible to anyone else.</p>
        </div>
        <div className="card p-5 sm:p-6" aria-hidden>
          <div className="flex items-center justify-between"><div><div className="text-xs font-semibold uppercase tracking-wide text-ink-400">Laptop — Acer Aspire 5</div><div className="num text-3xl font-semibold">RM 500.00</div><div className="text-xs text-ink-400">remaining of RM 1,000.00</div></div><span className="rounded-full bg-sky-50 px-2.5 py-1 text-xs font-semibold text-sky-800">Partially paid</span></div>
          <div className="mt-4 h-2 overflow-hidden rounded-full bg-ink-100"><div className="h-full w-1/2 rounded-full bg-brand-600" /></div>
          <ul className="mt-5 divide-y divide-ink-100 text-sm">
            {[['Instalment 1', 'Paid · cash', 'RM 200.00', 'text-brand-700'], ['Extra payment', 'Paid · bank transfer', 'RM 300.00', 'text-brand-700'], ['Instalment 3', 'Due in 12 days', 'RM 200.00', 'text-ink-700']].map(([a, b, c, t]) => <li key={a} className="flex items-center justify-between py-2.5"><div><div className="font-medium">{a}</div><div className="text-xs text-ink-400">{b}</div></div><div className={`num font-semibold ${t}`}>{c}</div></li>)}
          </ul>
        </div>
      </section>
      <section className="border-t border-ink-100 bg-white"><div className="mx-auto max-w-6xl px-5 py-14">
        <h2 className="text-3xl font-semibold">Built for how small businesses really lend and sell on credit</h2>
        <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">{FEATURES.map(([t, d]) => <div key={t} className="rounded-xl border border-ink-100 p-5"><h3 className="text-lg font-semibold">{t}</h3><p className="mt-1.5 text-sm text-ink-500">{d}</p></div>)}</div>
      </div></section>
      <section className="mx-auto max-w-6xl px-5 py-14"><div className="rounded-2xl bg-brand-900 px-6 py-10 text-center text-white sm:px-12">
        <h2 className="text-3xl font-semibold">Ready to stop chasing and start tracking?</h2><p className="mx-auto mt-2 max-w-xl text-brand-100/80">Set up your business in minutes. No credit card, no installation.</p>
        <Link to="/register" className="btn mt-6 bg-white !px-6 !py-3 text-base text-brand-800 hover:bg-brand-50">Get started</Link></div></section>
      <footer className="border-t border-ink-100 py-8 text-center text-sm text-ink-400">© {new Date().getFullYear()} LDTS · Loan and Debt Tracking System</footer>
    </div>
  );
}
