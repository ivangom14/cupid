import { useQuery } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';

export function useMe() {
  const { profile } = useRepositories();
  return useQuery({
    queryKey: ['profile', 'me'],
    queryFn: () => profile.getMe(),
    staleTime: Infinity,
  });
}

// Perfil propio y borrador: una sola definición (la del editor), compartiendo caché y opciones.
export {
  useMyProfile as useMyProfileQuery,
  useProfileDraft as useProfileDraftQuery,
} from '@/features/profile-editor/hooks';
