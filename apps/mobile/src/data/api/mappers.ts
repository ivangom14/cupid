// Mapeos entre los tipos de la API (generados) y los de dominio de la app.
import type {
  CupidAssignment,
  ConnectionPhoto,
  ConnectionSpark,
  MatchDetail,
  MatchSummary,
  PersonCard,
  Recommendation as ApiRecommendation,
  MyProfile as ApiMyProfile,
  OnboardingDraft,
  PairMember,
  PhotoMeta,
} from '@/contracts/api.generated';
import type { AssignedPair } from '@/domain/assignments';
import type { ConnectionDetail, ConnectionState, ConnectionSummary } from '@/domain/connections';
import type {
  AffinitySpark,
  PortraitSpec,
  ProfilePhoto,
  PublicProfile,
  Recommendation,
  RecommendationStatus,
} from '@/domain/types';
import {
  GENDER_IDS,
  INTEREST_IDS,
  LIFESTYLE_IDS,
  MIME_TYPES,
  PROMPT_IDS,
  TRAIT_IDS,
  emptyFormValues,
  interestLabel,
  lifestyleLabel,
  promptLabel,
  traitLabel,
  type Gender,
  type InterestId,
  type LifestyleId,
  type MyPhoto,
  type MyProfile,
  type MyPrompt,
  type PhotoMimeType,
  type ProfileDraft,
  type ProfileFormValues,
  type PromptId,
  type SearchPreferences,
  type TraitId,
  type WizardStepId,
} from '@/domain/profile';

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v);
const isStr = (v: unknown): v is string => typeof v === 'string';
const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const strList = (v: unknown, known: ReadonlySet<string>): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => isStr(x) && known.has(x)) : [];

const STEPS: readonly WizardStepId[] = [
  'basics',
  'photos',
  'about',
  'preferences',
  'prompts',
  'preview',
];

/** Foto del servidor → foto de dominio (URLs firmadas absolutas; nunca se persisten). */
export function toMyPhoto(meta: PhotoMeta, absoluteUrl: (path: string) => string): MyPhoto {
  const url = absoluteUrl(meta.urls.full);
  return {
    id: meta.id,
    ref: {
      kind: 'remote',
      url,
      thumbUrl: absoluteUrl(meta.urls.thumb),
      urlsExpireAt: meta.urlsExpireAt,
    },
    source: { uri: url },
    width: meta.width,
    height: meta.height,
    mimeType: (MIME_TYPES.has(meta.mimeType) ? meta.mimeType : 'image/webp') as PhotoMimeType,
    byteSize: meta.byteSize,
    processingStatus: meta.processingStatus,
    moderationStatus: meta.moderationStatus,
    ...(meta.crop ? { crop: { ...meta.crop } } : {}),
  };
}

export function toMyProfile(api: ApiMyProfile, photos: MyPhoto[]): MyProfile {
  const { preferences } = api;
  let prefs: SearchPreferences | null = null;
  if (preferences) {
    const { version: _version, ...rest } = preferences;
    void _version;
    prefs = { ...rest, genders: [...rest.genders] };
  }
  return {
    basics: {
      firstName: api.basics.firstName ?? '',
      birthDate: api.basics.birthDate ?? '',
      city: api.basics.city?.name ?? null,
      cityId: api.basics.city?.id ?? null,
      gender: api.basics.gender,
    },
    about: {
      bio: api.about.bio,
      occupation: api.about.occupation,
      interests: [...api.about.interests],
      lifestyle: [...api.about.lifestyle],
      traits: [...api.about.traits],
    },
    prompts: api.prompts.map((p) => ({ questionId: p.questionId, answer: p.answer })),
    photos,
    preferences: prefs,
    updatedAt: api.updatedAt ?? '',
    version: api.version,
    ...(preferences ? { preferencesVersion: preferences.version } : {}),
    status: api.profileStatus,
    eligibility: api.eligibility,
    completeness: api.completeness,
  };
}

function parsePrompts(raw: unknown): MyPrompt[] {
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((p) =>
    isObj(p) && isStr(p.questionId) && PROMPT_IDS.has(p.questionId) && isStr(p.answer)
      ? [{ questionId: p.questionId as PromptId, answer: p.answer }]
      : [],
  );
}

function parsePreferences(raw: unknown): SearchPreferences | null {
  if (!isObj(raw) || !isNum(raw.ageMin) || !isNum(raw.ageMax) || !isNum(raw.maxDistanceKm)) {
    return null;
  }
  return {
    genders: strList(raw.genders, GENDER_IDS) as Gender[],
    anyGender: raw.anyGender === true,
    ageMin: raw.ageMin,
    ageMax: raw.ageMax,
    maxDistanceKm: raw.maxDistanceKm,
  };
}

/** Valores del asistente guardados en el servidor → formulario (sin fotos: son las del servidor). */
export function draftValuesToForm(values: Obj, photos: MyPhoto[]): ProfileFormValues {
  const base = emptyFormValues();
  return {
    ...base,
    firstName: isStr(values.firstName) ? values.firstName : base.firstName,
    city: isStr(values.city) ? values.city : base.city,
    cityId: isStr(values.cityId) ? values.cityId : null,
    gender:
      isStr(values.gender) && GENDER_IDS.has(values.gender) ? (values.gender as Gender) : null,
    photos,
    bio: isStr(values.bio) ? values.bio : base.bio,
    occupation: isStr(values.occupation) ? values.occupation : base.occupation,
    interests: strList(values.interests, INTEREST_IDS) as InterestId[],
    lifestyle: strList(values.lifestyle, LIFESTYLE_IDS) as LifestyleId[],
    traits: strList(values.traits, TRAIT_IDS) as TraitId[],
    prompts: parsePrompts(values.prompts),
    preferences: parsePreferences(values.preferences),
  };
}

export function toDraft(draft: OnboardingDraft, photos: MyPhoto[]): ProfileDraft {
  const step = STEPS.includes(draft.step as WizardStepId) ? (draft.step as WizardStepId) : 'basics';
  return { step, values: draftValuesToForm(draft.values, photos), updatedAt: draft.updatedAt };
}

/**
 * Formulario → valores que se envían al servidor. Sin fotos (viven en el servidor) y sin fecha de
 * nacimiento (es de la cuenta); texto tal como se escribe.
 */
export function formToDraftValues(values: ProfileFormValues): Record<string, unknown> {
  return {
    firstName: values.firstName,
    city: values.city,
    cityId: values.cityId,
    gender: values.gender,
    bio: values.bio,
    occupation: values.occupation,
    interests: values.interests,
    lifestyle: values.lifestyle,
    traits: values.traits,
    prompts: values.prompts,
    preferences: values.preferences,
  };
}

// --- Cupido (Fase 5): pareja asignada → dominio ------------------------------------------------

const TAGLINE_MAX = 70;
const PORTRAIT_VARIANTS = 6; // longitud de las paletas `portrait.*` de los tokens

/** Hash FNV-1a de 32 bits: determinista, sin dependencias (solo para variar el respaldo ilustrado). */
function hash(text: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i += 1) {
    h = Math.imul(h ^ text.charCodeAt(i), 0x01000193);
  }
  return h >>> 0;
}

/** Retrato ilustrado de respaldo: neutro y determinista; no representa a la persona. */
function fallbackPortrait(seedText: string, index: number): PortraitSpec {
  const h = hash(`${seedText}:${index}`);
  return {
    seed: h % 1000,
    skin: 2,
    hair: 'short',
    hairColor: 1,
    outfit: h % PORTRAIT_VARIANTS,
    accessory: 'none',
    backdrop: (h >>> 3) % PORTRAIT_VARIANTS,
  };
}

function shortLine(bio: string): string {
  const text = bio.trim().replace(/\s+/g, ' ');
  return text.length <= TAGLINE_MAX ? text : `${text.slice(0, TAGLINE_MAX - 1).trimEnd()}…`;
}

/**
 * Miembro de la pareja → perfil público de dominio. Solo copia los campos previstos (lista blanca):
 * ningún dato extra de la respuesta llega al dominio. El id es opaco (`<asignación>:<puesto>`).
 */
export function toAssignedProfile(
  assignmentId: string,
  member: PairMember,
  absoluteUrl: (path: string) => string,
): PublicProfile {
  return memberToProfile(`${assignmentId}:${member.slot}`, member, absoluteUrl);
}

/** Campos públicos comunes de un miembro de pareja y de la otra persona de una conexión. */
type PublicMember = Omit<PairMember, 'slot'>;

/** Perfil público de dominio a partir de la proyección del servidor (lista blanca de campos). */
export function memberToProfile(
  id: string,
  member: PublicMember,
  absoluteUrl: (path: string) => string,
): PublicProfile {
  const photos: ProfilePhoto[] = [...member.photos]
    .sort((a, b) => a.position - b.position)
    .map((p, i) => ({
      id: `${id}:${p.position}`,
      source: { uri: absoluteUrl(p.urls.full) },
      thumbSource: { uri: absoluteUrl(p.urls.thumb) },
      alt: `Foto ${i + 1} de ${member.firstName}`,
      width: p.width,
      height: p.height,
      ...(p.crop ? { crop: { ...p.crop } } : {}),
    }));
  return {
    id,
    displayName: member.firstName,
    age: member.age,
    city: member.city ?? '',
    ...(member.occupation ? { occupation: member.occupation } : {}),
    tagline: shortLine(member.bio),
    bio: member.bio,
    interests: member.interests.map(interestLabel),
    lifestyle: member.lifestyle.map(lifestyleLabel),
    traits: member.traits.map(traitLabel),
    goals: [],
    prompts: member.prompts.map((p, i) => ({
      id: `${id}:q${i + 1}`,
      question: promptLabel(p.questionId),
      answer: p.answer,
    })),
    photos,
    portraits: Array.from({ length: Math.max(1, photos.length) }, (_, i) =>
      fallbackPortrait(id, i),
    ),
    avatarSeed: hash(id) % 1000,
    isSynthetic: false,
  };
}

export function toAssignedPair(
  a: CupidAssignment,
  absoluteUrl: (path: string) => string,
): AssignedPair {
  const first = toAssignedProfile(a.id, a.first, absoluteUrl);
  const second = toAssignedProfile(a.id, a.second, absoluteUrl);
  return {
    id: a.id,
    assignmentId: a.id,
    first,
    second,
    sharedInterests: [],
    affinityHints: [],
    sparks: a.sparks.map((s) => ({ kind: s.kind, label: s.label })),
    expiresAt: a.expiresAt,
    mediaExpiresAt: a.mediaExpiresAt,
    viewed: a.viewedAt !== null,
  };
}

// --- Fase 7: recomendaciones y conexiones reales → dominio --------------------------------------

const toSparks = (sparks: readonly ConnectionSpark[]): AffinitySpark[] =>
  sparks.map((s) => ({ kind: s.kind, label: s.label }));

const STATUS_OF: Record<ConnectionState, RecommendationStatus> = {
  pending: 'pending',
  interested: 'accepted',
  declined: 'dismissed',
};

/**
 * Recomendación real → dominio. El id es el de la participación propia. Sin distancia (la API no
 * la da) y sin cifras de apoyo: `origin: 'community'` basta para el texto de la tarjeta.
 */
export function toRecommendation(
  r: ApiRecommendation,
  absoluteUrl: (path: string) => string,
): Recommendation {
  const reasons = r.sparks.map((s) => s.label);
  return {
    id: r.id,
    origin: 'community',
    controls: { canUndo: r.canUndo, canWithdraw: r.canWithdraw, canRecover: r.canRecover },
    profile: memberToProfile(r.id, r.person, absoluteUrl),
    sharedInterests: r.sparks.filter((s) => s.kind === 'interest').map((s) => s.label),
    affinityReasons: reasons,
    communitySupport: { supporters: 0, evaluations: 0, isSimulated: false },
    status: STATUS_OF[r.state],
  };
}

/** Tarjeta de la otra persona en la lista de conexiones: solo nombre, edad, ciudad y foto principal. */
export function cardToProfile(
  id: string,
  card: PersonCard,
  absoluteUrl: (path: string) => string,
): PublicProfile {
  const photos: ConnectionPhoto[] = card.photo ? [card.photo] : [];
  return memberToProfile(
    id,
    {
      firstName: card.firstName,
      age: card.age,
      city: card.city,
      bio: '',
      occupation: null,
      interests: [],
      lifestyle: [],
      traits: [],
      prompts: [],
      photos,
    },
    absoluteUrl,
  );
}

export function toConnectionSummary(
  m: MatchSummary,
  absoluteUrl: (path: string) => string,
): ConnectionSummary {
  return {
    id: m.id,
    createdAt: m.createdAt,
    status: m.status,
    celebrate: m.celebrate,
    profile: cardToProfile(m.id, m.person, absoluteUrl),
  };
}

export function toConnectionDetail(
  m: MatchDetail,
  absoluteUrl: (path: string) => string,
): ConnectionDetail {
  return {
    id: m.id,
    createdAt: m.createdAt,
    status: m.status,
    profile: m.person ? memberToProfile(m.id, m.person, absoluteUrl) : null,
    sparks: toSparks(m.sparks),
    chatAvailable: m.chat.available === true,
  };
}
