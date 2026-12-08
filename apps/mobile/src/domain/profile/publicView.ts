import type { PortraitSpec, ProfilePhoto, PublicProfile } from '../types';
import { declaredAge, type DateInput } from './age';
import { interestLabel, intentDescription, lifestyleLabel, promptLabel } from './catalog';
import type { MyProfile } from './types';

const TAGLINE_MAX = 70;
const PORTRAIT_VARIANTS = 6; // longitud de las paletas `portrait.*` de los tokens

/** Retrato ilustrado neutro (respaldo): no representa a la persona. */
function neutralPortrait(index: number): PortraitSpec {
  return {
    seed: 100 + index,
    skin: 2,
    hair: 'short',
    hairColor: 1,
    outfit: index % PORTRAIT_VARIANTS,
    accessory: 'none',
    backdrop: index % PORTRAIT_VARIANTS,
  };
}

function tagline(bio: string): string {
  const text = bio.trim().replace(/\s+/g, ' ');
  if (text.length <= TAGLINE_MAX) return text;
  return `${text.slice(0, TAGLINE_MAX - 1).trimEnd()}…`;
}

/**
 * Cómo ven otras personas el perfil propio. NUNCA incluye fecha de nacimiento, género,
 * preferencias ni ubicación precisa: solo la edad declarada y la ciudad.
 */
export function toPublicProfile(profile: MyProfile, today: DateInput): PublicProfile {
  const photos: ProfilePhoto[] = profile.photos.map((p, i) => ({
    id: p.id,
    source: p.source,
    alt: `Foto ${i + 1} de tu perfil`,
    width: p.width,
    height: p.height,
    ...(p.focus ? { focus: p.focus } : {}),
  }));
  return {
    // Distinto de cualquier id del catálogo sintético y del resumen de demo `me`.
    id: 'my-profile-preview',
    displayName: profile.basics.firstName,
    age: declaredAge(profile.basics.birthDate, today),
    city: profile.basics.city ?? '',
    ...(profile.about.occupation ? { occupation: profile.about.occupation } : {}),
    tagline: tagline(profile.about.bio),
    bio: profile.about.bio,
    interests: profile.about.interests.map(interestLabel),
    lifestyle: profile.about.lifestyle.map(lifestyleLabel),
    goals: [],
    ...(profile.intent
      ? { relationshipIntent: profile.intent, lookingFor: intentDescription(profile.intent) }
      : {}),
    prompts: profile.prompts.map((p, i) => ({
      id: `me-q${i + 1}`,
      question: promptLabel(p.questionId),
      answer: p.answer,
    })),
    photos,
    portraits: Array.from({ length: Math.max(1, photos.length) }, (_, i) => neutralPortrait(i)),
    avatarSeed: 100,
    isSynthetic: false,
  };
}
