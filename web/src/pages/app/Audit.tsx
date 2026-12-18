import { useState } from 'react';
import { Card, EmptyState, ErrorBox, PageHeader, PageLoader, Pagination, Select, TableWrap } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { fmtDateTime } from '../../lib/format';
import { useLoad } from '../../lib/hooks';

export default function Audit() {
  const { business } = useAuth(); const [page, setPage] = useState(1); const [entity, setEntity] = useState('');
  const { data, error, loading, reload } = useLoad(() => api('/audit', { query: { page, entityType: entity } }), [page, entity, business?.id]);
  return (
    <>
      <PageHeader title="Audit history" subtitle="An append-only record of who did what. It cannot be edited or deleted." />
      <Card>
        <div className="border-b border-ink-100 p-4"><Select aria-label="Entity" className="max-w-xs" value={entity} onChange={(e) => { setEntity(e.target.value); setPage(1); }}><option value="">All activity</option>{['customer', 'debt', 'payment', 'user', 'business', 'debt_category'].map((x) => <option key={x} value={x}>{x.replace('_', ' ')}</option>)}</Select></div>
        {error && <div className="p-4"><ErrorBox message={error} retry={reload} /></div>}
        {loading && !data ? <PageLoader /> : data && !data.items.length ? <EmptyState title="No activity recorded" /> : data && <><TableWrap><thead><tr><th>When</th><th>Who</th><th>Action</th><th>Record</th><th>Details</th></tr></thead>
          <tbody className="divide-y divide-ink-100">{data.items.map((a: any) => <tr key={a.id}><td className="whitespace-nowrap">{fmtDateTime(a.created_at)}</td><td>{a.actor}</td><td><code className="rounded bg-ink-100 px-1.5 py-0.5 text-xs">{a.action}</code></td><td className="text-xs text-ink-500">{a.entity_type}{a.details?.reference ? ` · ${a.details.reference}` : ''}</td><td className="max-w-md truncate text-xs text-ink-500" title={a.details ? JSON.stringify(a.details) : ''}>{a.details ? Object.entries(a.details).filter(([k]) => k !== 'reference').map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : v}`).join(' · ') : ''}</td></tr>)}</tbody></TableWrap>
          <Pagination page={data.page} pageSize={data.pageSize} total={data.total} onPage={setPage} /></>}
      </Card>
    </>
  );
}
