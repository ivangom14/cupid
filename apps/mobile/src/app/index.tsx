import { Redirect } from 'expo-router';
import { useMemo } from 'react';

import { LoadingState } from '@/components';
import { firstAllowedTab } from '@/domain';
import { computeCompleteness, roleFlags } from '@/domain/profile';
import { useMyProfile } from '@/features/profile-editor';
import { useSession } from '@/session/SessionProvider';

export default function Index() {
  const { ready, roles, onboardingSeen } = useSession();
  const profile = useMyProfile();
  const today = useMemo(() => new Date(), []);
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
