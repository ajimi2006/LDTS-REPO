export class ApiError extends Error {
  constructor(public status: number, message: string, public code?: string, public details?: { path: string; message: string }[]) { super(message); }
}

let businessId: string | null = null;
export const setBusinessId = (id: string | null) => { businessId = id; };
export const getBusinessId = () => businessId;
let onUnauthorized: (() => void) | null = null;
export const setUnauthorizedHandler = (fn: () => void) => { onUnauthorized = fn; };

const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? '';

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; form?: FormData; query?: Record<string, unknown>; raw?: boolean } = {}): Promise<T> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(opts.query ?? {})) if (v !== undefined && v !== null && v !== '') qs.set(k, String(v));
  const url = `${BASE}/api${path}${qs.toString() ? `?${qs}` : ''}`;
  const headers: Record<string, string> = { 'X-Requested-With': 'ldts' };
  if (businessId) headers['X-Business-Id'] = businessId;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.body); }
  const res = await fetch(url, { method: opts.method ?? (body ? 'POST' : 'GET'), headers, body, credentials: 'include' });
  if (opts.raw) { if (!res.ok) throw new ApiError(res.status, 'Download failed'); return (await res.blob()) as any; }
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith('/auth/login')) onUnauthorized?.();
    throw new ApiError(res.status, data?.error ?? 'Request failed', data?.code, data?.details);
  }
  return data as T;
}

/** Fetch a protected file and open/download it in the browser (cookies are required, so a plain <a href> would not carry the business header). */
export async function openFile(path: string, query?: Record<string, unknown>, filename?: string) {
  const blob = await api<Blob>(path, { raw: true, query });
  const u = URL.createObjectURL(blob);
  if (filename) { const a = document.createElement('a'); a.href = u; a.download = filename; document.body.appendChild(a); a.click(); a.remove(); }
  else window.open(u, '_blank', 'noopener');
  setTimeout(() => URL.revokeObjectURL(u), 60_000);
}

export const fieldErrors = (e: unknown): Record<string, string> => {
  const out: Record<string, string> = {};
  if (e instanceof ApiError) e.details?.forEach((d) => { if (d.path) out[d.path.split('.').pop()!] = d.message; });
  return out;
};
export const errMsg = (e: unknown) => (e instanceof ApiError ? (e.details?.length ? `${e.message}: ${e.details.map((d) => `${d.path} ${d.message}`).join('; ')}` : e.message) : 'Something went wrong');
