import type { DeepReadonly } from '@/contracts/deepReadonly';
import { PROFILE_CATALOG as GENERATED_CATALOG } from '@/contracts/catalog.generated';

import type { Gender, InterestId, ProfileCatalog } from './types';

/** Catálogo del perfil (generado desde la API). Etiquetas en español; los ids son la clave. */
export const PROFILE_CATALOG: DeepReadonly<ProfileCatalog> = GENERATED_CATALOG;
export const PROFILE_LIMITS = PROFILE_CATALOG.limits;

const labelOf = <T extends string>(items: readonly { id: T; label: string }[]) => {
  const map = new Map<string, string>(items.map((i) => [i.id, i.label]));
  return (id: T): string => map.get(id) ?? id;
};

export const interestLabel: (id: InterestId) => string = labelOf(PROFILE_CATALOG.interests);
export const genderLabel: (id: Gender) => string = labelOf(PROFILE_CATALOG.genders);

export const INTEREST_IDS: ReadonlySet<string> = new Set(
  PROFILE_CATALOG.interests.map((i) => i.id),
);
export const GENDER_IDS: ReadonlySet<string> = new Set(PROFILE_CATALOG.genders.map((i) => i.id));
export const MIME_TYPES: ReadonlySet<string> = new Set(PROFILE_CATALOG.limits.photoMimeTypes);

// Ids del catálogo anterior (por categoría) → catálogo plano `interests-2`. Es el mismo mapeo que
// la migración 0014 del servidor; solo sirve para datos locales guardados en el dispositivo.
const LEGACY_INTERESTS: Record<InterestId, string> = {
  sport: 'running cycling swimming padel football yoga skating climbing gym surfing',
  music: 'live_music guitar dance flamenco singing festivals',
  travel: 'getaways beach languages',
  food: 'market_cooking specialty_coffee wine baking tapas',
  film_series: 'indie_film series documentaries classic_film',
  art_culture:
    'museums theatre podcasts history city_walks photography illustration ceramics painting design',
  nature: 'hiking mountains gardening camping beach_walks birdwatching',
  technology: 'video_games programming science gadgets',
  reading: 'books poetry comics book_clubs',
  plans: 'board_games volunteering karaoke friends_plans',
};
const LEGACY_INTEREST_ID = new Map<string, InterestId>(
  (Object.entries(LEGACY_INTERESTS) as [InterestId, string][]).flatMap(([id, olds]) =>
    olds.split(' ').map((old) => [old, id] as const),
  ),
);

/**
 * Intereses guardados en el dispositivo → ids vigentes: traduce los antiguos, descarta los
 * desconocidos, quita repetidos (conserva el primer orden) y respeta el máximo.
 */
export function migrateInterestIds(raw: unknown): InterestId[] {
  if (!Array.isArray(raw)) return [];
  const ids = raw.flatMap((value: unknown) => {
    if (typeof value !== 'string') return [];
    if (INTEREST_IDS.has(value)) return [value as InterestId];
    const mapped = LEGACY_INTEREST_ID.get(value);
    return mapped ? [mapped] : [];
  });
  return [...new Set(ids)].slice(0, PROFILE_LIMITS.interestsMax);
}

/** Copia mutable del catálogo (la fuente `as const` es inmutable). */
export function cloneCatalog(): ProfileCatalog {
  return JSON.parse(JSON.stringify(PROFILE_CATALOG)) as ProfileCatalog;
}
