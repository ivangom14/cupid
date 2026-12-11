import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useRepositories } from '@/data/DataSourceProvider';
import type {
  MyProfileInput,
  ProfileDraft,
  RoleFlags,
  SearchPreferences,
  WriteOptions,
} from '@/domain/profile';

import { PROFILE_STALE_MS, nextUrlRefreshMs } from './sync';

export const MY_PROFILE_KEY = ['me', 'profile'] as const;
export const PROFILE_CATALOG_KEY = ['me', 'catalog'] as const;
export const PROFILE_DRAFT_KEY = ['me', 'draft'] as const;
export const MY_PHOTOS_KEY = ['me', 'photos'] as const;

/** `true` en cuentas (servidor); `false` en la demo (local). */
export function useIsServerSource(): boolean {
  return useRepositories().me.source === 'api';
}

/**
 * Perfil propio (`null` = aún sin crear). En cuentas: frescura de 30 s, recarga al volver a primer
 * plano (`focusManager`, alimentado por `AppState`) y antes de que caduquen las URLs firmadas.
 */
export function useMyProfile() {
  const { me } = useRepositories();
  const server = me.source === 'api';
  return useQuery({
    queryKey: MY_PROFILE_KEY,
    queryFn: () => me.getMyProfile(),
    ...(server
      ? {
          staleTime: PROFILE_STALE_MS,
          refetchOnWindowFocus: true,
          refetchInterval: (query: { state: { data: unknown } }) =>
            nextUrlRefreshMs(
              query.state.data as Parameters<typeof nextUrlRefreshMs>[0],
              Date.now(),
            ),
        }
      : {}),
  });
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
export function useSaveProfile(options?: WriteOptions) {
  const { me } = useRepositories();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: MyProfileInput) => me.saveProfile(input, options),
    onSuccess: () => client.invalidateQueries({ queryKey: MY_PROFILE_KEY }),
  });
}

export function useUpdatePreferences(options?: WriteOptions) {
  const { me } = useRepositories();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (preferences: SearchPreferences) => me.updatePreferences(preferences, options),
    onSuccess: () => client.invalidateQueries({ queryKey: MY_PROFILE_KEY }),
  });
}

/** Guarda los roles en el servidor (cuentas) e invalida el perfil (cambia la elegibilidad). */
export function useSaveRoles() {
  const { me } = useRepositories();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (flags: RoleFlags) => {
      if (!me.roles) throw new Error('Roles are local in the demo.');
      return me.roles.set(flags);
    },
    onSuccess: () => client.invalidateQueries({ queryKey: MY_PROFILE_KEY }),
  });
}

/** Fotos del servidor (solo cuentas): son la fuente de verdad de las fotos del asistente. */
export function useServerPhotos(enabled: boolean) {
  const { me } = useRepositories();
  return useQuery({
    queryKey: MY_PHOTOS_KEY,
    queryFn: () => me.listPhotos(),
    enabled,
    gcTime: 0,
    staleTime: 0,
    refetchOnMount: 'always',
  });
}
