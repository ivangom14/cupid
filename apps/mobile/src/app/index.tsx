import { Redirect } from 'expo-router';

import { LoadingState } from '@/components';
import { firstAllowedTab } from '@/domain';
import { useSession } from '@/session/SessionProvider';

export default function Index() {
  const { ready, roles } = useSession();
  if (!ready) return <LoadingState />;
  if (roles.length === 0) return <Redirect href="/welcome" />;
  return <Redirect href={`/${firstAllowedTab(roles)}`} />;
}
