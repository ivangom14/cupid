// Repositorio del perfil propio contra la API (Fase 4, cuentas). El servidor es la fuente de
// verdad: nunca se recurre al mock si falla; los errores llegan tipados a la interfaz.
import type {
  LocalityOption,
  MyProfile as ApiMyProfile,
  OnboardingDraftEnvelope,
  PhotoMeta,
  PhotoUpload,
  ProfileUpdate,
  Roles,
  SearchPreferencesInput,
} from '@/contracts/api.generated';
import {
  ConnectionError,
  PhotoOperationError,
  ScopeDisposedError,
  cloneCatalog,
  type MyPhoto,
  type MyProfile,
  type MyProfileInput,
  type PhotoCrop,
  type PhotoUploadInput,
  type PhotoUploadOptions,
  type ProfileDraft,
  type RoleFlags,
  type SearchPreferences,
  type WriteOptions,
} from '@/domain/profile';

import type { MyProfileRepository } from '../repositories';
import { translateError, translatePhotoError } from './errors';
import { formToDraftValues, toDraft, toMyPhoto, toMyProfile } from './mappers';
import type { ApiTransport } from './transport';

export const LOCALITY_MIN_QUERY = 2;
const LOCALITY_LIMIT = 20;
const PROCESSING_POLLS = 6;
const PROCESSING_POLL_MS = 1000;

export interface ApiMyProfileOptions {
  sleep?: (ms: number) => Promise<void>;
}

export interface ApiMyProfileRepository extends MyProfileRepository {
  /** Cancela lo que esté en vuelo y descarta cualquier resultado posterior (cierre de sesión). */
  dispose(): void;
}

export function createApiMyProfileRepository(
  base: ApiTransport,
  options: ApiMyProfileOptions = {},
): ApiMyProfileRepository {
  const sleep = options.sleep ?? ((ms) => new Promise<void>((r) => setTimeout(r, ms)));
  const controller = new AbortController();
  // Tras `dispose` (cierre de sesión o cambio de cuenta) ningún paso posterior de una operación en
  // vuelo sale a la red: el transporte compartido ya llevaría el token de la cuenta siguiente.
  const live = () => {
    if (controller.signal.aborted) throw new ScopeDisposedError();
  };
  const transport: ApiTransport = {
    request: async (spec) => {
      live();
      return base.request(spec);
    },
    upload: async (spec) => {
      live();
      return base.upload(spec);
    },
    loadBlob: async (uri) => {
      live();
      return base.loadBlob(uri);
    },
    absoluteUrl: (path) => base.absoluteUrl(path),
  };
  const photoUrl = (path: string) => transport.absoluteUrl(path);

  const guard = async <T>(
    work: () => Promise<T>,
    translate: (e: unknown) => unknown = translateError,
  ): Promise<T> => {
    if (controller.signal.aborted) throw new ScopeDisposedError();
    let result: T;
    try {
      result = await work();
    } catch (error) {
      if (controller.signal.aborted) throw new ScopeDisposedError();
      throw translate(error);
    }
    // Una respuesta tardía de la cuenta anterior nunca llega a pintarse en la nueva.
    if (controller.signal.aborted) throw new ScopeDisposedError();
    return result;
  };

  const fetchPhotos = async (): Promise<MyPhoto[]> => {
    const metas = await transport.request<PhotoMeta[]>({ method: 'GET', path: '/me/photos' });
    return metas.map((m) => toMyPhoto(m, photoUrl));
  };

  const profileBody = (input: MyProfileInput, o?: WriteOptions): ProfileUpdate => ({
    ...(o?.expectedVersion === undefined ? {} : { expectedVersion: o.expectedVersion }),
    // La fecha de nacimiento no se envía: es de la cuenta (el servidor no la acepta aquí).
    basics: {
      firstName: input.basics.firstName.trim(),
      cityId: input.basics.cityId,
      gender: input.basics.gender,
    },
    about: {
      bio: input.about.bio.trim(),
      occupation: input.about.occupation?.trim() || null,
      interests: [...input.about.interests],
      lifestyle: [...input.about.lifestyle],
      traits: [...input.about.traits],
    },
    prompts: input.prompts.map((p) => ({ questionId: p.questionId, answer: p.answer.trim() })),
  });

  const reload = async (api: ApiMyProfile): Promise<MyProfile> =>
    toMyProfile(api, await fetchPhotos());

  const mapPhotoMeta = (meta: PhotoMeta) => toMyPhoto(meta, photoUrl);

  const repo: ApiMyProfileRepository = {
    source: 'api',
    dispose: () => controller.abort(),

    async getCatalog() {
      return cloneCatalog();
    },

    getMyProfile: () =>
      guard(async () => {
        const [profile, photos] = await Promise.all([
          transport.request<ApiMyProfile>({ method: 'GET', path: '/me/profile' }),
          fetchPhotos(),
        ]);
        if (profile.profileStatus === 'not_started') return null;
        return toMyProfile(profile, photos);
      }),

    saveProfile: (input, o) =>
      guard(async () =>
        reload(
          await transport.request<ApiMyProfile>({
            method: 'PATCH',
            path: '/me/profile',
            body: profileBody(input, o),
          }),
        ),
      ),

    updatePreferences: (preferences: SearchPreferences, o) =>
      guard(async () => {
        const body: SearchPreferencesInput = {
          ...(o?.expectedVersion === undefined ? {} : { expectedVersion: o.expectedVersion }),
          genders: [...preferences.genders],
          anyGender: preferences.anyGender,
          ageMin: preferences.ageMin,
          ageMax: preferences.ageMax,
          maxDistanceKm: preferences.maxDistanceKm,
        };
        return reload(
          await transport.request<ApiMyProfile>({ method: 'PUT', path: '/me/preferences', body }),
        );
      }),

    getDraft: () =>
      guard(async () => {
        const [envelope, photos] = await Promise.all([
          transport.request<OnboardingDraftEnvelope>({
            method: 'GET',
            path: '/me/onboarding-draft',
          }),
          fetchPhotos(),
        ]);
        return envelope.draft ? toDraft(envelope.draft, photos) : null;
      }),

    saveDraft: (draft: ProfileDraft) =>
      guard(async () => {
        // Sin `expectedRevision`: el borrador es de una sola persona y gana la última escritura.
        await transport.request({
          method: 'PUT',
          path: '/me/onboarding-draft',
          body: { step: draft.step, values: formToDraftValues(draft.values) },
        });
      }),

    discardDraft: () =>
      guard(async () => {
        await transport.request<void>({ method: 'DELETE', path: '/me/onboarding-draft' });
      }),

    // Las fotos de prueba no existen en cuentas.
    listSamplePhotos: async () => [],

    searchLocalities: (query: string) =>
      guard(async () => {
        const q = query.trim();
        if ([...q].length < LOCALITY_MIN_QUERY) return [];
        return transport.request<LocalityOption[]>({
          method: 'GET',
          path: `/catalog/localities?q=${encodeURIComponent(q)}&limit=${LOCALITY_LIMIT}`,
        });
      }),

    listPhotos: () => guard(fetchPhotos),

    uploadPhoto: (input: PhotoUploadInput, o?: PhotoUploadOptions) =>
      guard(async () => {
        const signal = o?.signal;
        const cancelled = () => !!signal?.aborted || controller.signal.aborted;
        if (cancelled()) throw new PhotoOperationError('cancelled');
        // Sin `byteSize` del selector (D-5) se mide el fichero; el límite definitivo es del servidor.
        let blob: Blob | null = null;
        let byteSize = input.byteSize;
        if (byteSize === null || byteSize < 1) {
          blob = await transport.loadBlob(input.uri);
          byteSize = blob.size;
        }
        o?.onPhase?.('reserving');
        const reservation = await transport.request<PhotoUpload>({
          method: 'POST',
          path: '/me/photos/uploads',
          body: {
            clientUploadId: input.clientUploadId,
            mimeType: input.mimeType,
            byteSize,
            crop: input.crop,
            replacesPhotoId: input.replacesPhotoId,
          },
        });
        if (reservation.photo && reservation.status === 'ready') {
          return mapPhotoMeta(reservation.photo);
        }
        const discardReservation = () =>
          transport
            .request<void>({ method: 'DELETE', path: `/me/photos/${reservation.photoId}` })
            .catch(() => undefined);
        if (cancelled()) {
          await discardReservation();
          throw new PhotoOperationError('cancelled');
        }
        let meta: PhotoMeta | null = null;
        if (reservation.status === 'processing') {
          o?.onPhase?.('processing');
        } else {
          o?.onPhase?.('uploading');
          blob ??= await transport.loadBlob(input.uri);
          try {
            meta = await transport.upload<PhotoMeta>({
              path: reservation.uploadPath,
              blob,
              mimeType: input.mimeType,
              ...(signal ? { signal } : {}),
              onProgress: (fraction) => {
                o?.onProgress?.(fraction);
                if (fraction >= 1) o?.onPhase?.('processing');
              },
            });
          } catch (error) {
            if (cancelled()) {
              await discardReservation();
              throw new PhotoOperationError('cancelled');
            }
            throw error;
          }
        }
        if (meta && meta.processingStatus === 'ready') return mapPhotoMeta(meta);
        // Procesando en el servidor: se espera a que aparezca lista.
        for (let attempt = 0; attempt < PROCESSING_POLLS; attempt += 1) {
          if (cancelled()) throw new PhotoOperationError('cancelled');
          const found = (await fetchPhotos()).find((p) => p.id === reservation.photoId);
          if (found) return found;
          await sleep(PROCESSING_POLL_MS);
        }
        throw new ConnectionError('timeout');
      }, translatePhotoError),

    updatePhotoCrop: (photoId: string, crop: PhotoCrop) =>
      guard(
        async () =>
          mapPhotoMeta(
            await transport.request<PhotoMeta>({
              method: 'PATCH',
              path: `/me/photos/${photoId}`,
              body: { crop },
            }),
          ),
        translatePhotoError,
      ),

    reorderPhotos: (photoIds: string[]) =>
      guard(
        async () =>
          (
            await transport.request<PhotoMeta[]>({
              method: 'PUT',
              path: '/me/photos/order',
              body: { photoIds },
            })
          ).map(mapPhotoMeta),
        translatePhotoError,
      ),

    deletePhoto: (photoId: string) =>
      guard(async () => {
        await transport.request<void>({ method: 'DELETE', path: `/me/photos/${photoId}` });
      }, translatePhotoError),

    roles: {
      get: () =>
        guard(async () => {
          const profile = await transport.request<ApiMyProfile>({
            method: 'GET',
            path: '/me/profile',
          });
          return { cupid: profile.roles.cupid, seeking: profile.roles.seeking } satisfies RoleFlags;
        }),
      set: (flags: RoleFlags) =>
        guard(async () => {
          const profile = await transport.request<ApiMyProfile>({
            method: 'PUT',
            path: '/me/roles',
            body: { cupid: flags.cupid, seeking: flags.seeking } satisfies Roles,
          });
          return { cupid: profile.roles.cupid, seeking: profile.roles.seeking };
        }),
    },
  };
  return repo;
}
