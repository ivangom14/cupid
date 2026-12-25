import { Redirect, type Href } from 'expo-router';
import { useMemo } from 'react';

import { ErrorState, LoadingState } from '@/components';
import { firstAllowedTab } from '@/domain';
import { resolveAuthRoute, type AuthRoute } from '@/domain/auth';
import { computeCompleteness, roleFlags } from '@/domain/profile';
import { useMyProfile } from '@/features/profile-editor';
import { useAuth } from '@/session/authContext';
import { useSession } from '@/session/SessionProvider';

const AUTH_HREF: Record<Exclude<AuthRoute, 'loading' | 'app'>, Href> = {
  offline: '/auth/offline',
  landing: '/auth',
  sessionExpired: '/auth/expired',
  accountDisabled: '/auth/disabled',
  verifyEmail: '/auth/verify',
  requirements: '/auth/requirements',
};

export default function Index() {
  const { status, account } = useAuth();
  const { ready, roles, onboardingSeen, rolesError, reloadRoles } = useSession();
  const profile = useMyProfile();
  const today = useMemo(() => new Date(), []);
  const route = resolveAuthRoute(status, account);
  if (route === 'loading') return <LoadingState />;
  if (route !== 'app') return <Redirect href={AUTH_HREF[route]} />;
  if (rolesError) {
    return <ErrorState message="No hemos podido cargar tu cuenta." onRetry={reloadRoles} />;
  }
  if (!ready) return <LoadingState />;
  if (roles.length === 0) return <Redirect href="/welcome" />;
  if (profile.isPending) return <LoadingState />;
  // Un error al leer el perfil no debe dejar a la persona atrapada: sigue a las pestañas.
  const cupidReady =
    profile.data == null
      ? false
      : computeCompleteness(profile.data, roleFlags(roles), today).cupidReady;
  if (!profile.isError && !cupidReady) return <Redirect href="/profile/setup" />;
  if (roles.includes('cupid') && !onboardingSeen) return <Redirect href="/onboarding" />;
  return <Redirect href={`/${firstAllowedTab(roles)}`} />;
}
