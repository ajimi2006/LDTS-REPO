import { createContext, useCallback, useContext, useState, ReactNode } from 'react';

interface T { id: number; kind: 'success' | 'error'; text: string }
const Ctx = createContext<{ success: (m: string) => void; error: (m: string) => void }>(null as any);
export const useToast = () => useContext(Ctx);
let n = 0;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<T[]>([]);
  const push = useCallback((kind: T['kind'], text: string) => {
    const id = ++n; setItems((x) => [...x, { id, kind, text }]);
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), kind === 'error' ? 7000 : 3500);
  }, []);
  return (
    <Ctx.Provider value={{ success: (m) => push('success', m), error: (m) => push('error', m) }}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-center gap-2 px-4 sm:items-end sm:pr-6">
        {items.map((t) => (
          <div key={t.id} role={t.kind === 'error' ? 'alert' : 'status'} className={`pointer-events-auto max-w-md rounded-lg px-4 py-3 text-sm font-medium text-white shadow-pop ${t.kind === 'error' ? 'bg-red-700' : 'bg-brand-800'}`}>{t.text}</div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
