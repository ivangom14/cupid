import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type { ProfileDraft, MyProfileInput, SearchPreferences } from '@/domain/profile';

export const MY_PROFILE_KEY = ['me', 'profile'] as const;
export const PROFILE_CATALOG_KEY = ['me', 'catalog'] as const;
export const PROFILE_DRAFT_KEY = ['me', 'draft'] as const;

/** Perfil propio (`null` = aún sin crear). */
export function useMyProfile() {
  const { me } = useRepositories();
  return useQuery({ queryKey: MY_PROFILE_KEY, queryFn: () => me.getMyProfile() });
}

export function useProfileCatalog() {
  const { me } = useRepositories();
  return useQuery({
    queryKey: PROFILE_CATALOG_KEY,
    queryFn: () => me.getCatalog(),
    staleTime: Infinity,
  });
}

/** Borrador del asistente. Sin caché al desmontar: al reabrir siempre se lee el guardado. */
export function useProfileDraft() {
  const { me } = useRepositories();
  return useQuery({
    queryKey: PROFILE_DRAFT_KEY,
    queryFn: () => me.getDraft(),
    gcTime: 0,
    staleTime: 0,
    refetchOnMount: 'always',
  });
}

export function useSaveDraft() {
  const { me } = useRepositories();
  return useMutation({ mutationFn: (draft: ProfileDraft) => me.saveDraft(draft) });
}

export function useDiscardDraft() {
  const { me } = useRepositories();
  return useMutation({ mutationFn: () => me.discardDraft() });
}

/** Guarda el perfil (valida; lanza `ProfileValidationError`) e invalida `['me','profile']`. */
export function useSaveProfile() {
  const { me } = useRepositories();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: MyProfileInput) => me.saveProfile(input),
    onSuccess: () => client.invalidateQueries({ queryKey: MY_PROFILE_KEY }),
  });
}

export function useUpdatePreferences() {
  const { me } = useRepositories();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (preferences: SearchPreferences) => me.updatePreferences(preferences),
    onSuccess: () => client.invalidateQueries({ queryKey: MY_PROFILE_KEY }),
  });
}
