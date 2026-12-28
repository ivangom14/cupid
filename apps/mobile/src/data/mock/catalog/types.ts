import type { PortraitSpec, PublicProfile } from '@/domain';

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
  look: Look;
  eligibility: Eligibility;
}
