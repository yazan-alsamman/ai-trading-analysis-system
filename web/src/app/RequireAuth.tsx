import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router';
import { PageFallback } from '@/layouts/RouteFallbacks';
import { useAuth, useServices } from './contexts';

/**
 * Authentication boundary. In API mode every app route requires a session
 * (the backend protects all APIs — SF17). In demo mode the app is usable
 * without signing in so it can be evaluated immediately.
 *
 * Roles are not checked here. The server enforces every permission; role-only
 * pages (admin console, expert studio) show their own refusal, and the
 * navigation hides what a role cannot use (src/domain/user.ts).
 */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { session, status } = useAuth();
  const { source } = useServices();
  const location = useLocation();
  // Never redirect before a stored session has been checked.
  if (status === 'restoring') return <PageFallback />;
  if (source === 'api' && !session) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return <>{children}</>;
}
