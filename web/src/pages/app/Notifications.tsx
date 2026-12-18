import { Link } from 'react-router-dom';
import { Button, Card, EmptyState, ErrorBox, PageHeader, PageLoader } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { fmtDateTime } from '../../lib/format';
import { useLoad } from '../../lib/hooks';

export function NotificationList({ items, onRead, base }: { items: any[]; onRead: (id: string) => void; base: string }) {
  return <ul className="divide-y divide-ink-100">{items.map((n) => (
    <li key={n.id} className={`flex items-start gap-3 px-5 py-4 ${n.read ? '' : 'bg-brand-50/50'}`}>
      <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${n.read ? 'bg-ink-200' : n.type.includes('overdue') || n.type.includes('rejected') ? 'bg-red-600' : 'bg-brand-600'}`} aria-label={n.read ? 'Read' : 'Unread'} />
      <div className="min-w-0 flex-1"><div className="text-sm font-semibold">{n.link ? <Link to={n.link.replace(/^\/(app|portal)/, base)} onClick={() => !n.read && onRead(n.id)} className="hover:underline">{n.title}</Link> : n.title}</div>{n.body && <div className="text-sm text-ink-500">{n.body}</div>}<div className="mt-0.5 text-xs text-ink-400">{fmtDateTime(n.created_at)}</div></div>
      {!n.read && <button className="shrink-0 text-xs font-semibold text-brand-700 hover:underline" onClick={() => onRead(n.id)}>Mark read</button>}
    </li>))}</ul>;
}

export default function Notifications() {
  const { business } = useAuth();
  const { data, error, loading, reload } = useLoad(() => api('/notifications'), [business?.id]);
  if (loading && !data) return <PageLoader />;
  return (
    <>
      <PageHeader title="Notification centre" subtitle={data ? `${data.unread} unread` : ''} actions={<Button variant="secondary" disabled={!data?.unread} onClick={async () => { await api('/notifications/read-all', { method: 'POST' }); reload(); }}>Mark all as read</Button>} />
      {error && <ErrorBox message={error} retry={reload} />}
      <Card>{data && (data.items.length ? <NotificationList base="/app" items={data.items} onRead={async (id) => { await api(`/notifications/${id}/read`, { method: 'POST' }); reload(); }} /> : <EmptyState title="You're all caught up" text="Overdue alerts, upcoming repayments and payment activity will show here." />)}</Card>
      <p className="mt-3 text-xs text-ink-400">In-app notifications only. WhatsApp, SMS and email delivery are not connected (they need provider credentials).</p>
    </>
  );
}
