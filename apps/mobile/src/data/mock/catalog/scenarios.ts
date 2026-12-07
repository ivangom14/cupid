import type {
  CandidatePair,
  CommunitySupport,
  PortraitSpec,
  PublicProfile,
  Recommendation,
  UserSummary,
} from '@/domain';
import { intentLabel, reasonsForRecommendation } from '@/domain';

import { identities } from './identities';
import type { Eligibility, Identity } from './types';

/** Etiquetas internas (no públicas) que describen qué situación ilustra cada par. */
export type Scenario =
  | 'many_affinities'
  | 'complementary'
  | 'different_goals'
  | 'few_affinities'
  | 'nearby_city'
  | 'same_gender'
  | 'casual_both'
  | 'moderate';

const byId = new Map(identities.map((i) => [i.id, i]));

function identity(id: string): Identity {
  const found = byId.get(id);
  if (!found) throw new Error(`Unknown identity: ${id}`);
  return found;
}

/** Perfil público: sin `persona` ni datos internos de elegibilidad. */
export function toPublicProfile(i: Identity): PublicProfile {
  const { persona: _persona, eligibility: _eligibility, ...publicProfile } = i;
  return { ...publicProfile };
}

const intersect = (a: readonly string[], b: readonly string[]): string[] =>
  a.filter((x) => b.includes(x));

const joinEs = (items: readonly string[]): string => {
  const lower = items.map((x) => x.toLowerCase());
  if (lower.length <= 1) return lower.join('');
  return `${lower.slice(0, -1).join(', ')} y ${lower[lower.length - 1]}`;
};

/** Frases veraces derivadas solo de los datos de ambas personas (puede ser vacío). */
function hintsFor(a: PublicProfile, b: PublicProfile, shared: string[]): string[] {
  const hints: string[] = [];
  if (shared.length > 0) hints.push(`Les gusta ${joinEs(shared.slice(0, 3))}`);
  if (a.relationshipIntent && a.relationshipIntent === b.relationshipIntent) {
    hints.push(`Buscan lo mismo: ${intentLabel(a.relationshipIntent).toLowerCase()}`);
  }
  const goal = intersect(a.goals, b.goals)[0];
  if (goal) hints.push(`Los dos quieren: ${goal.toLowerCase()}`);
  const lifestyle = intersect(a.lifestyle, b.lifestyle)[0];
  if (lifestyle && hints.length < 3)
    hints.push(`Estilo de vida parecido: ${lifestyle.toLowerCase()}`);
  return hints.slice(0, 3);
}

// ---------------------------------------------------------------------------
// Pares candidatos (modo Cupido)
// ---------------------------------------------------------------------------

interface PairSpec {
  firstId: string;
  secondId: string;
  distanceBetweenKm: number;
  scenarios: Scenario[];
}

const PAIR_SPECS: PairSpec[] = [
  // Primero, parejas en las que ambas personas tienen fotos (mezcla de afinidades y de nº de fotos).
  { firstId: 'lucia', secondId: 'hugo', distanceBetweenKm: 4, scenarios: ['many_affinities'] },
  { firstId: 'irene', secondId: 'diego', distanceBetweenKm: 4, scenarios: ['many_affinities'] },
  {
    firstId: 'rocio',
    secondId: 'alvaro',
    distanceBetweenKm: 3,
    scenarios: ['complementary', 'few_affinities'],
  },
  {
    firstId: 'nuria',
    secondId: 'javier',
    distanceBetweenKm: 5,
    scenarios: ['complementary', 'few_affinities'],
  },
  { firstId: 'marcos', secondId: 'sara', distanceBetweenKm: 3, scenarios: ['moderate'] },
  { firstId: 'sara', secondId: 'nuria', distanceBetweenKm: 4, scenarios: ['same_gender'] },
  {
    firstId: 'irene',
    secondId: 'marcos',
    distanceBetweenKm: 5,
    scenarios: ['different_goals', 'few_affinities'],
  },
  // Después, parejas con retratos ilustrados (identidades sin fotos todavía).
  {
    firstId: 'mateo',
    secondId: 'unai',
    distanceBetweenKm: 3,
    scenarios: ['many_affinities', 'same_gender'],
  },
  { firstId: 'julia', secondId: 'pau', distanceBetweenKm: 5, scenarios: ['many_affinities'] },
  {
    firstId: 'lorena',
    secondId: 'marina',
    distanceBetweenKm: 6,
    scenarios: ['same_gender', 'different_goals', 'few_affinities'],
  },
  {
    firstId: 'adrian',
    secondId: 'ismael',
    distanceBetweenKm: 13,
    scenarios: ['same_gender', 'nearby_city', 'moderate'],
  },
  {
    firstId: 'candela',
    secondId: 'rafa',
    distanceBetweenKm: 5,
    scenarios: ['casual_both', 'many_affinities'],
  },
  {
    firstId: 'vera',
    secondId: 'hugo',
    distanceBetweenKm: 5,
    scenarios: ['different_goals', 'few_affinities'],
  },
  { firstId: 'noa', secondId: 'lorena', distanceBetweenKm: 4, scenarios: ['many_affinities'] },
  {
    firstId: 'samir',
    secondId: 'pau',
    distanceBetweenKm: 10,
    scenarios: ['nearby_city', 'different_goals', 'few_affinities'],
  },
  { firstId: 'marta', secondId: 'jorge', distanceBetweenKm: 4, scenarios: ['many_affinities'] },
  { firstId: 'toni', secondId: 'aina', distanceBetweenKm: 3, scenarios: ['complementary'] },
];

function buildPair(spec: PairSpec, index: number): CandidatePair {
  const first = toPublicProfile(identity(spec.firstId));
  const second = toPublicProfile(identity(spec.secondId));
  const sharedInterests = intersect(first.interests, second.interests);
  return {
    id: `pair-${index + 1}`,
    first,
    second,
    distanceBetweenKm: spec.distanceBetweenKm,
    sharedInterests,
    affinityHints: hintsFor(first, second, sharedInterests),
  };
}

export const pairs: CandidatePair[] = PAIR_SPECS.map(buildPair);

/** Escenario(s) interno(s) de cada par (clave: id del par). No se expone en la app. */
export const pairScenarios: Record<string, Scenario[]> = Object.fromEntries(
  PAIR_SPECS.map((s, i) => [`pair-${i + 1}`, s.scenarios]),
);

/** Identidades (internas) de un par, para comprobar elegibilidad en pruebas y herramientas. */
export function pairIdentities(pair: CandidatePair): [Identity, Identity] {
  return [identity(pair.first.id), identity(pair.second.id)];
}

// ---------------------------------------------------------------------------
// Usuaria demo y recomendaciones («Para ti»)
// ---------------------------------------------------------------------------

const anaPortrait: PortraitSpec = {
  seed: 300,
  skin: 2,
  hair: 'wavy',
  hairColor: 1,
  outfit: 3,
  accessory: 'none',
  backdrop: 2,
};

export const me: UserSummary = {
  id: 'me',
  displayName: 'Ana',
  age: 30,
  city: 'Madrid',
  bio: 'Me gustan los planes sencillos, los libros y caminar por la sierra. Perfil de ejemplo para la demo.',
  interests: ['Cocina de mercado', 'Senderismo', 'Cine independiente', 'Libros', 'Yoga', 'Viajar'],
  portrait: anaPortrait,
  relationshipIntent: 'long_term_open',
  stats: { evaluations: 18, recommendationsReceived: 8, proposalsAccepted: 2 },
  isSynthetic: true,
};

/** Preferencias internas de la usuaria demo (no forman parte de `UserSummary`). */
export const meEligibility: Eligibility = {
  gender: 'woman',
  interestedIn: ['man', 'woman'],
  ageRange: [25, 45],
  maxDistanceKm: 30,
};

interface RecSpec {
  id: string;
  identityId: string;
  distanceKm: number;
  support: Omit<CommunitySupport, 'isSimulated'>;
}

// Deliberadamente sin ordenar: la lista del repositorio ordena por apoyo.
const REC_SPECS: RecSpec[] = [
  { id: 'rec-1', identityId: 'diego', distanceKm: 4, support: { supporters: 7, evaluations: 11 } },
  { id: 'rec-2', identityId: 'nuria', distanceKm: 2, support: { supporters: 9, evaluations: 13 } },
  {
    id: 'rec-3',
    identityId: 'javier',
    distanceKm: 6,
    support: { supporters: 12, evaluations: 16 },
  },
  { id: 'rec-4', identityId: 'marina', distanceKm: 9, support: { supporters: 2, evaluations: 9 } },
  { id: 'rec-5', identityId: 'adrian', distanceKm: 12, support: { supporters: 1, evaluations: 6 } },
  { id: 'rec-6', identityId: 'lorena', distanceKm: 7, support: { supporters: 3, evaluations: 8 } },
  { id: 'rec-7', identityId: 'sara', distanceKm: 5, support: { supporters: 6, evaluations: 10 } },
  { id: 'rec-8', identityId: 'marcos', distanceKm: 3, support: { supporters: 4, evaluations: 9 } },
];

function buildRecommendation(spec: RecSpec): Recommendation {
  const profile: PublicProfile = {
    ...toPublicProfile(identity(spec.identityId)),
    distanceKm: spec.distanceKm,
  };
  return {
    id: spec.id,
    profile,
    sharedInterests: intersect(profile.interests, me.interests),
    affinityReasons: reasonsForRecommendation(me, profile),
    communitySupport: { ...spec.support, isSimulated: true },
    status: 'pending',
  };
}

export const recommendations: Recommendation[] = REC_SPECS.map(buildRecommendation);
