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
