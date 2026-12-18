import { lazy, Suspense, ReactNode } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AdminLayout, AppLayout, PortalLayout } from './components/layouts';
import { PageLoader } from './components/ui';
import { useAuth } from './lib/auth';

import Landing from './pages/Landing';
import { Login, Register, AcceptInvite, ForgotPassword, ResetPassword } from './pages/AuthPages';
const Dashboard = lazy(() => import('./pages/app/Dashboard'));
const Customers = lazy(() => import('./pages/app/Customers'));
const CustomerDetail = lazy(() => import('./pages/app/CustomerDetail'));
const Debts = lazy(() => import('./pages/app/Debts'));
const DebtNew = lazy(() => import('./pages/app/DebtNew'));
const DebtDetail = lazy(() => import('./pages/app/DebtDetail'));
const Payments = lazy(() => import('./pages/app/Payments'));
const Reports = lazy(() => import('./pages/app/Reports'));
const Notifications = lazy(() => import('./pages/app/Notifications'));
const Staff = lazy(() => import('./pages/app/Staff'));
const Settings = lazy(() => import('./pages/app/Settings'));
const Audit = lazy(() => import('./pages/app/Audit'));
const Portal = lazy(() => import('./pages/portal/Portal'));
const Admin = lazy(() => import('./pages/admin/Admin'));

function Gate({ kind, children }: { kind: 'staff' | 'customer' | 'admin'; children: ReactNode }) {
  const { me, loading, business, customerAcct } = useAuth(); const loc = useLocation();
  if (loading) return <PageLoader />;
  if (!me) return <Navigate to="/login" state={{ from: loc.pathname }} replace />;
  if (kind === 'admin') return me.user.isPlatformAdmin ? <>{children}</> : <Navigate to="/" replace />;
  if (kind === 'staff' && !business) return <Navigate to={customerAcct ? '/portal' : me.user.isPlatformAdmin ? '/admin' : '/login'} replace />;
  if (kind === 'customer' && !customerAcct) return <Navigate to={business ? '/app' : '/login'} replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Suspense fallback={<PageLoader />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password/:token" element={<ResetPassword />} />
        <Route path="/register" element={<Register />} />
        <Route path="/invite/:token" element={<AcceptInvite />} />
        <Route path="/app" element={<Gate kind="staff"><AppLayout /></Gate>}>
          <Route index element={<Dashboard />} />
          <Route path="customers" element={<Customers />} />
          <Route path="customers/:id" element={<CustomerDetail />} />
          <Route path="debts" element={<Debts />} />
          <Route path="debts/new" element={<DebtNew />} />
          <Route path="debts/:id" element={<DebtDetail />} />
          <Route path="payments" element={<Payments />} />
          <Route path="payments/:id" element={<Payments />} />
          <Route path="reports" element={<Reports />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="staff" element={<Staff />} />
          <Route path="audit" element={<Audit />} />
          <Route path="settings" element={<Settings />} />
        </Route>
        <Route path="/portal/*" element={<Gate kind="customer"><PortalLayout /></Gate>}>
          <Route path="*" element={<Portal />} />
        </Route>
        <Route path="/admin/*" element={<Gate kind="admin"><AdminLayout /></Gate>}>
          <Route path="*" element={<Admin />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
