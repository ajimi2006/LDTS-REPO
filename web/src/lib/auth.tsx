import { createContext, useCallback, useContext, useEffect, useMemo, useState, ReactNode } from 'react';
import { api, setBusinessId, setUnauthorizedHandler } from './api';

export interface BusinessCtx { id: string; name: string; currency: string; role: 'owner' | 'staff'; permissions: string[] }
export interface CustomerAcct { customer_id: string; full_name: string; business_id: string; business_name: string; currency: string }
export interface Me { user: { id: string; email: string; fullName: string; isPlatformAdmin: boolean }; businesses: BusinessCtx[]; customerAccounts: CustomerAcct[] }

interface AuthState {
  me: Me | null; loading: boolean; business: BusinessCtx | null; customerAcct: CustomerAcct | null;
  can: (p: string) => boolean; isOwner: boolean;
  setSession: (m: Me) => void; selectContext: (id: string) => void; logout: () => Promise<void>; refresh: () => Promise<void>;
}
const Ctx = createContext<AuthState>(null as any);
export const useAuth = () => useContext(Ctx);
const KEY = 'ldts.business';

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [bid, setBid] = useState<string | null>(null);

  const choose = useCallback((m: Me | null) => {
    if (!m) { setBid(null); setBusinessId(null); return; }
    let saved: string | null = null; try { saved = localStorage.getItem(KEY); } catch { /* storage unavailable */ }
    const ids = [...m.businesses.map((b) => b.id), ...m.customerAccounts.map((c) => c.business_id)];
    const next = saved && ids.includes(saved) ? saved : ids[0] ?? null;
    setBid(next); setBusinessId(next);
  }, []);

  const setSession = useCallback((m: Me) => { setMe(m); choose(m); }, [choose]);
  const refresh = useCallback(async () => { try { setSession(await api<Me>('/auth/me')); } catch { setMe(null); choose(null); } finally { setLoading(false); } }, [choose, setSession]);
  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => { setUnauthorizedHandler(() => { setMe(null); choose(null); }); }, [choose]);

  const value = useMemo<AuthState>(() => {
    const business = me?.businesses.find((b) => b.id === bid) ?? null;
    const customerAcct = me?.customerAccounts.find((c) => c.business_id === bid) ?? null;
    return {
      me, loading, business, customerAcct, isOwner: business?.role === 'owner',
      can: (p) => !!business && (business.role === 'owner' || business.permissions.includes(p)),
      setSession, refresh,
      selectContext: (id) => { setBid(id); setBusinessId(id); try { localStorage.setItem(KEY, id); } catch { /* ignore */ } },
      logout: async () => { try { await api('/auth/logout', { method: 'POST' }); } finally { setMe(null); choose(null); } },
    };
  }, [me, loading, bid, setSession, refresh, choose]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
