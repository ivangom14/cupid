import { useRouter } from 'expo-router';
import { useMemo } from 'react';

import {
  EmptyState,
  ErrorState,
  LoadingState,
  ProfileDetailSheet,
  Screen,
  ScreenHeader,
} from '@/components';
import { toPublicProfile } from '@/domain/profile';

import { useMyProfile } from './hooks';
import { leave } from './navigation';

/** «Ver como me ven» (`/profile/preview`): el perfil propio tal como lo ven otras personas. */
export function ProfilePreviewScreen() {
  const router = useRouter();
  const profile = useMyProfile();
  const today = useMemo(() => new Date(), []);
  const publicProfile = useMemo(
    () => (profile.data ? toPublicProfile(profile.data, today) : null),
    [profile.data, today],
  );

  return (
    <Screen header={<ScreenHeader title="Vista previa" />} testID="profile-preview">
      {profile.isPending ? <LoadingState /> : null}
      {profile.isError ? (
        <ErrorState
          message="No hemos podido cargar tu perfil."
          onRetry={() => void profile.refetch()}
        />
      ) : null}
      {profile.isSuccess && !profile.data ? (
        <EmptyState
          title="Aún no tienes perfil"
          message="Créalo para ver cómo te verán otras personas."
          actionLabel="Crear mi perfil"
          onAction={() => router.replace('/profile/setup')}
        />
      ) : null}
      <ProfileDetailSheet
        profile={publicProfile}
        visible={publicProfile !== null}
        onClose={() => leave(router)}
        context="Vista previa · así te ven"
      />
    </Screen>
  );
}
