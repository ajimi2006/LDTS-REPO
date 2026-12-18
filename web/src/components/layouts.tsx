import clsx from 'clsx';
import { ReactNode, useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { api } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useLoad } from '../lib/hooks';
import { Logo } from './ui';

const I = (d: string) => <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={d} /></svg>;
const ICON = {
  home: I('M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10'), users: I('M16 19v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1M9.5 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M21 19v-1a4 4 0 0 0-3-3.9M16 3.2a3.5 3.5 0 0 1 0 6.6'),
  debt: I('M7 3h10a2 2 0 0 1 2 2v16l-3-2-2 2-2-2-2 2-2-2-3 2V5a2 2 0 0 1 2-2zM9 8h6M9 12h6'), pay: I('M3 7h18v12H3zM3 11h18M7 15h3'),
  chart: I('M4 20V10M10 20V4M16 20v-8M22 20H2'), bell: I('M6 9a6 6 0 0 1 12 0c0 6 2 7 2 7H4s2-1 2-7M10 20a2 2 0 0 0 4 0'), staff: I('M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M4 21a8 8 0 0 1 16 0'),
  cog: I('M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3h0a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8v0a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z'),
  audit: I('M9 12l2 2 4-4M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z'), out: I('M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9'), menu: I('M4 6h16M4 12h16M4 18h16'), shield: I('M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z'),
};

function Shell({ nav, children, headerRight, brandLink, bottomNav }: { nav: { to: string; label: string; icon: ReactNode; end?: boolean; badge?: number }[]; children?: ReactNode; headerRight: ReactNode; brandLink: string; bottomNav?: boolean }) {
  const [open, setOpen] = useState(false); const loc = useLocation();
  useEffect(() => setOpen(false), [loc.pathname]);
  const link = ({ isActive }: { isActive: boolean }) => clsx('flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition', isActive ? 'bg-white/12 text-white' : 'text-brand-100/80 hover:bg-white/8 hover:text-white');
  const side = (
    <nav aria-label="Main" className="flex-1 space-y-0.5 overflow-y-auto px-3 py-4">
      {nav.map((n) => <NavLink key={n.to} to={n.to} end={n.end} className={link}>{n.icon}<span className="flex-1">{n.label}</span>{!!n.badge && <span className="rounded-full bg-gold-500 px-1.5 text-[11px] font-bold text-white">{n.badge}</span>}</NavLink>)}
    </nav>
  );
  return (
    <div className="min-h-screen lg:flex">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col bg-brand-900 lg:flex">
        <div className="px-5 pb-2 pt-5"><Link to={brandLink}><Logo light /></Link></div>{side}
      </aside>
      {open && <div className="fixed inset-0 z-40 lg:hidden"><div className="absolute inset-0 bg-ink/50" onClick={() => setOpen(false)} /><aside className="relative flex h-full w-72 max-w-[85vw] flex-col bg-brand-900"><div className="px-5 pb-2 pt-5"><Logo light /></div>{side}</aside></div>}
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-ink-100 bg-paper/90 px-4 backdrop-blur sm:px-6">
          <button className="rounded-lg p-2 text-ink-700 hover:bg-ink-100 lg:hidden" aria-label="Open menu" onClick={() => setOpen(true)}>{ICON.menu}</button>
          <Link to={brandLink} className="lg:hidden"><Logo /></Link>
          <div className="ml-auto flex items-center gap-2">{headerRight}</div>
        </header>
        <main className={clsx('mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 sm:py-8', bottomNav && 'pb-24 lg:pb-8')}>{children ?? <Outlet />}</main>
      </div>
      {bottomNav && (
        <nav aria-label="Quick" className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-ink-100 bg-white lg:hidden">
          {nav.slice(0, 4).map((n) => <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => clsx('flex flex-col items-center gap-0.5 py-2 text-[11px] font-semibold', isActive ? 'text-brand-700' : 'text-ink-400')}>{n.icon}{n.label}</NavLink>)}
        </nav>
      )}
    </div>
  );
}

function UserMenu() {
  const { me, logout } = useAuth(); const nav = useNavigate();
  return (
    <div className="flex items-center gap-2">
      <span className="hidden text-sm text-ink-500 sm:inline">{me?.user.fullName}</span>
      <button onClick={async () => { await logout(); nav('/login'); }} className="btn-ghost !px-2.5" aria-label="Sign out" title="Sign out">{ICON.out}<span className="hidden sm:inline">Sign out</span></button>
    </div>
  );
}

function ContextSwitcher() {
  const { me, business, customerAcct, selectContext } = useAuth(); const nav = useNavigate();
  const options = [...(me?.businesses.map((b) => ({ id: b.id, name: b.name, kind: 'staff' })) ?? []), ...(me?.customerAccounts.map((c) => ({ id: c.business_id, name: `${c.business_name} (my account)`, kind: 'customer' })) ?? [])];
  if (options.length <= 1) return <span className="hidden max-w-[16rem] truncate text-sm font-semibold sm:inline">{business?.name ?? customerAcct?.business_name}</span>;
  const cur = business?.id ?? customerAcct?.business_id;
  return (
    <select aria-label="Switch business" value={cur} onChange={(e) => { const o = options.find((x) => x.id === e.target.value)!; selectContext(o.id); nav(me!.businesses.some((b) => b.id === o.id) ? '/app' : '/portal'); }} className="input !min-h-[36px] max-w-[12rem] !py-1 text-sm sm:max-w-xs">
      {options.map((o) => <option key={`${o.kind}${o.id}`} value={o.id}>{o.name}</option>)}
    </select>
  );
}

function Bell({ to, poll }: { to: string; poll: () => Promise<number> }) {
  const { data } = useLoad(poll, [useLocation().pathname]);
  return <Link to={to} className="relative rounded-lg p-2 text-ink-700 hover:bg-ink-100" aria-label={`Notifications${data ? `, ${data} unread` : ''}`}>{ICON.bell}{!!data && <span className="absolute right-0.5 top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">{data > 99 ? '99+' : data}</span>}</Link>;
}

export function AppLayout() {
  const { can, isOwner, business } = useAuth();
  const nav = [
    { to: '/app', label: 'Dashboard', icon: ICON.home, end: true },
    ...(can('customers.view') ? [{ to: '/app/customers', label: 'Customers', icon: ICON.users }] : []),
    ...(can('debts.view') ? [{ to: '/app/debts', label: 'Debts', icon: ICON.debt }] : []),
    ...(can('payments.view') ? [{ to: '/app/payments', label: 'Payments', icon: ICON.pay }] : []),
    ...(can('reports.view') ? [{ to: '/app/reports', label: 'Reports', icon: ICON.chart }] : []),
    { to: '/app/notifications', label: 'Notifications', icon: ICON.bell },
    ...(isOwner ? [{ to: '/app/staff', label: 'Team', icon: ICON.staff }] : []),
    ...(can('audit.view') ? [{ to: '/app/audit', label: 'Audit history', icon: ICON.audit }] : []),
    ...(isOwner ? [{ to: '/app/settings', label: 'Settings', icon: ICON.cog }] : []),
  ];
  return <Shell key={business?.id} nav={nav} brandLink="/app" headerRight={<><ContextSwitcher /><Bell to="/app/notifications" poll={async () => (await api('/notifications', { query: { unread: 'true', pageSize: 1 } })).unread} /><UserMenu /></>} />;
}

export function PortalLayout() {
  const { customerAcct } = useAuth();
  const nav = [
    { to: '/portal', label: 'Home', icon: ICON.home, end: true }, { to: '/portal/debts', label: 'My debts', icon: ICON.debt }, { to: '/portal/payments', label: 'Payments', icon: ICON.pay },
    { to: '/portal/notifications', label: 'Alerts', icon: ICON.bell }, { to: '/portal/profile', label: 'Profile', icon: ICON.staff },
  ];
  return <Shell key={customerAcct?.business_id} nav={nav} brandLink="/portal" bottomNav headerRight={<><ContextSwitcher /><UserMenu /></>} />;
}

export function AdminLayout() {
  return <Shell nav={[{ to: '/admin', label: 'Platform overview', icon: ICON.shield, end: true }]} brandLink="/admin" headerRight={<UserMenu />} />;
}
