import { toPublicProfile, type MyPhoto, type MyProfile, type PublicProfile } from '@/domain';

const NEUTRAL_BIRTH_DATE = '2000-01-01';

/**
 * Adaptador local: un `PublicProfile` mínimo solo con fotos, para que `ProfilePhoto` y `PhotoGallery`
 * (únicos puntos de carga de imágenes) muestren las miniaturas con recorte por `focus` y respaldo ilustrado.
 */
export function photosAsProfile(photos: readonly MyPhoto[], displayName?: string): PublicProfile {
  const minimal: MyProfile = {
    basics: {
      firstName: displayName?.trim() || 'Tú',
      birthDate: NEUTRAL_BIRTH_DATE,
      city: null,
      cityId: null,
      gender: null,
    },
    about: { bio: '', occupation: null, interests: [], lifestyle: [], traits: [] },
    prompts: [],
    photos: [...photos],
    preferences: null,
    updatedAt: '',
  };
  return toPublicProfile(minimal, new Date());
}
