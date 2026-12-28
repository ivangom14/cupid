// Generado por scripts/generate-contracts.mjs a partir de contracts/*. No editar a mano.

import type { ProfileCatalog } from './api.generated';
import type { DeepReadonly } from './deepReadonly';

export const PROFILE_CATALOG = {
  genders: [
    {
      id: 'woman',
      label: 'Mujer',
    },
    {
      id: 'man',
      label: 'Hombre',
    },
    {
      id: 'nonbinary',
      label: 'Persona no binaria',
    },
    {
      id: 'another',
      label: 'Otra identidad',
    },
  ],
  interests: [
    {
      id: 'sport',
      label: 'Deporte',
    },
    {
      id: 'music',
      label: 'Música',
    },
    {
      id: 'travel',
      label: 'Viajar',
    },
    {
      id: 'food',
      label: 'Gastronomía',
    },
    {
      id: 'film_series',
      label: 'Cine y series',
    },
    {
      id: 'nature',
      label: 'Naturaleza',
    },
    {
      id: 'technology',
      label: 'Tecnología',
    },
    {
      id: 'art_culture',
      label: 'Arte y cultura',
    },
    {
      id: 'reading',
      label: 'Lectura',
    },
    {
      id: 'plans',
      label: 'Planes y ocio',
    },
  ],
  limits: {
    bioMax: 300,
    cityMax: 60,
    cityMin: 2,
    distanceMaxKm: 300,
    distanceMinKm: 1,
    distanceSliderMinKm: 5,
    distanceStepKm: 5,
    draftMaxBytes: 32768,
    firstNameMax: 30,
    firstNameMin: 1,
    interestsMax: 5,
    interestsRecommended: 3,
    localityQueryMin: 2,
    localityResultsMax: 20,
    maxAge: 99,
    minAge: 18,
    occupationMax: 50,
    photoAspect: 0.8,
    photoMaxAspectRatio: 3,
    photoMaxBytes: 10485760,
    photoMaxDimension: 8000,
    photoMaxPixels: 40000000,
    photoMimeTypes: ['image/jpeg', 'image/png', 'image/webp'],
    photoMinDimension: 320,
    photosMax: 6,
    photosMinForSeeking: 1,
  },
} as const satisfies DeepReadonly<ProfileCatalog>;
