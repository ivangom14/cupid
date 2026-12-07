import type { PortraitSpec, PublicProfile, RelationshipIntent } from '@/domain';

export type Gender = 'woman' | 'man' | 'nonbinary';

/** Datos INTERNOS de elegibilidad (nunca forman parte de `PublicProfile`). */
export interface Eligibility {
  gender: Gender;
  interestedIn: Gender[];
  /** [mínima, máxima] edad que le interesa, ambas incluidas. */
  ageRange: [number, number];
  maxDistanceKm: number;
}

/**
 * Identidad ficticia completa del catálogo: perfil público + datos internos.
 * `persona` y `eligibility` no se exponen en ningún modelo público.
 */
export interface Identity extends PublicProfile {
  /** Personalidad (interna, sirve para mantener la coherencia de textos y fotos). */
  persona: string;
  eligibility: Eligibility;
}

export const PROMPT_QUESTIONS = {
  sunday: 'Mi domingo perfecto es…',
  date: 'Mi cita ideal sería…',
  laugh: 'Algo que siempre me hace reír…',
  talk: 'Podría pasar horas hablando de…',
  win: 'La mejor forma de conquistarme es…',
  know: 'Una cosa que deberías saber de mí…',
} as const;

export const ALLOWED_PROMPT_QUESTIONS: readonly string[] = Object.values(PROMPT_QUESTIONS);

type Hair = PortraitSpec['hair'];
type Accessory = PortraitSpec['accessory'];

export interface Look {
  skin: number;
  hair: Hair;
  hairColor: number;
  accessory: Accessory;
  /** Un valor por retrato (2-3). */
  outfits: number[];
  backdrops: number[];
}

export interface IdentitySeed {
  id: string;
  name: string;
  age: number;
  city: string;
  occupation: string;
  tagline: string;
  bio: string;
  persona: string;
  interests: string[];
  lifestyle: string[];
  goals: string[];
  intent: RelationshipIntent;
  lookingFor: string;
  idealPlan: string;
  prompts: [[string, string], [string, string], [string, string]];
  look: Look;
  eligibility: Eligibility;
}
