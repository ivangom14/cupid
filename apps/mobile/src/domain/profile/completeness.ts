import { declaredAge, isAfter, toIsoDate, type DateInput } from './age';
import { PROFILE_LIMITS as LIMITS } from './catalog';
import type { Gender, MyPhoto, ProfileCompleteness, RequirementId, RoleFlags } from './types';
import type { Role } from '../types';

const REQUIRED: readonly RequirementId[] = [
  'first_name',
  'birth_date',
  'city',
  'gender',
  'photo',
  'preference_genders',
];
const RECOMMENDED: readonly RequirementId[] = [
  'bio',
  'interests',
  'prompts',
  'more_photos',
  'lifestyle',
];
const CUPID: readonly RequirementId[] = ['first_name', 'birth_date'];

/** Lo mínimo del perfil que necesita el cálculo (un `MyProfile` lo cumple). */
export interface CompletenessSubject {
  basics: {
    firstName?: string | null;
    birthDate?: string | null;
    city?: string | null;
    /** Municipio elegido del catálogo (cuentas). */
    cityId?: string | null;
    gender?: Gender | null;
  };
  about: { bio: string; interests: readonly unknown[]; lifestyle: readonly unknown[] };
  prompts: readonly unknown[];
  /** Fotos con su estado (demo). Si llega `photoCount` (ya filtrado por el servidor), manda éste. */
  photos?: readonly Pick<MyPhoto, 'processingStatus' | 'moderationStatus'>[];
  photoCount?: number;
  preferences: { genders: readonly Gender[]; anyGender?: boolean } | null;
}

export function roleFlags(roles: readonly Role[]): RoleFlags {
  return { cupid: roles.includes('cupid'), seeking: roles.includes('candidate') };
}

function fulfilled(profile: CompletenessSubject, today: DateInput): Set<RequirementId> {
  const done = new Set<RequirementId>();
  const { basics } = profile;
  if (basics.firstName?.trim()) done.add('first_name');
  const birth = basics.birthDate;
  if (birth && !isAfter(birth, toIsoDate(today))) {
    const age = declaredAge(birth, today);
    if (age >= LIMITS.minAge && age <= LIMITS.maxAge) done.add('birth_date');
  }
  if (basics.cityId?.trim() || basics.city?.trim()) done.add('city');
  if (basics.gender) done.add('gender');
  const photos =
    profile.photoCount ??
    (profile.photos ?? []).filter(
      (p) => p.processingStatus !== 'failed' && p.moderationStatus !== 'rejected',
    ).length;
  if (photos >= LIMITS.photosMinForSeeking) done.add('photo');
  const prefs = profile.preferences;
  if (prefs && (prefs.genders.length > 0 || prefs.anyGender === true))
    done.add('preference_genders');
  if (profile.about.bio.trim()) done.add('bio');
  if (profile.about.interests.length >= LIMITS.interestsRecommended) done.add('interests');
  if (profile.prompts.length > 0) done.add('prompts');
  if (photos >= 2) done.add('more_photos');
  if (profile.about.lifestyle.length > 0) done.add('lifestyle');
  return done;
}

export function computeCompleteness(
  profile: CompletenessSubject,
  roles: RoleFlags,
  today: DateInput,
): ProfileCompleteness {
  const done = fulfilled(profile, today);
  const relevant = roles.seeking ? REQUIRED : CUPID;
  const total = REQUIRED.length + RECOMMENDED.length;
  return {
    cupidReady: CUPID.every((r) => done.has(r)),
    seekingReady: REQUIRED.every((r) => done.has(r)),
    missingRequired: relevant.filter((r) => !done.has(r)),
    missingRecommended: RECOMMENDED.filter((r) => !done.has(r)),
    // Redondeo entero «half up», idéntico al del servidor.
    percent: Math.floor((200 * done.size + total) / (2 * total)),
  };
}

/** Elegibilidad futura como candidato: rol «Busco pareja» activo y perfil listo. */
export function isCandidateEligible(
  profile: CompletenessSubject,
  roles: RoleFlags,
  today: DateInput,
): boolean {
  return roles.seeking && computeCompleteness(profile, roles, today).seekingReady;
}
