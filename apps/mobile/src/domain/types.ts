export type Role = 'cupid' | 'candidate';
export type ModeChoice = 'cupid' | 'candidate' | 'both';

/** Intención de relación declarada (Fase 1B: solo datos sintéticos). */
export type RelationshipIntent =
  'long_term' | 'long_term_open' | 'short_term_open' | 'friends_first' | 'figuring_out';

/** Parámetros de un retrato ilustrado original (no es una foto real). */
export interface PortraitSpec {
  /** Semilla para variaciones menores. */
  seed: number;
  /** 0-5: índice en tokens `portrait.skin`. */
  skin: number;
  hair: 'short' | 'curly' | 'long' | 'bun' | 'buzz' | 'wavy' | 'bob';
  /** 0-5: índice en tokens `portrait.hair`. */
  hairColor: number;
  /** 0-5: índice en tokens `portrait.outfit`. */
  outfit: number;
  accessory: 'none' | 'glasses' | 'earrings' | 'cap';
  /** 0-5: índice en tokens `portrait.backdrop`. */
  backdrop: number;
}

/** Pregunta/respuesta personal tipo «Mi domingo perfecto es…». */
export interface ProfilePrompt {
  id: string;
  question: string;
  answer: string;
}

export interface PublicProfile {
  id: string;
  displayName: string;
  age: number;
  /** Ubicación aproximada (ciudad o barrio), nunca exacta. */
  city: string;
  /** Distancia aproximada respecto a quien mira (km). */
  distanceKm?: number;
  occupation?: string;
  /** Línea breve para la primera vista (≤ 70 caracteres). */
  tagline: string;
  bio: string;
  interests: string[];
  lifestyle: string[];
  goals: string[];
  relationshipIntent?: RelationshipIntent;
  /** «Qué busca», texto breve. */
  lookingFor?: string;
  idealPlan?: string;
  prompts: ProfilePrompt[];
  /** ≥ 1 retrato; el primero es el principal. */
  portraits: PortraitSpec[];
  /** @deprecated Fase 1; se mantiene por compatibilidad del avatar por iniciales. */
  avatarSeed: number;
  isSynthetic: true;
}

export type SparkKind = 'interest' | 'lifestyle' | 'goal' | 'intent' | 'plan' | 'nearby';

/** Punto de afinidad entre dos personas («Chispas en común»), derivado de sus datos. */
export interface AffinitySpark {
  kind: SparkKind;
  label: string;
}

export interface CandidatePair {
  id: string;
  first: PublicProfile;
  second: PublicProfile;
  /** Distancia aproximada entre ambas personas (km). Coherente con sus preferencias. */
  distanceBetweenKm: number;
  sharedInterests: string[];
  affinityHints: string[];
}

export type EvaluationVerdict = 'fit' | 'unsure' | 'no_fit';
export type AffinityReason =
  'shared_interests' | 'lifestyle' | 'life_goals' | 'values' | 'humor' | 'plans';

export interface EvaluationInput {
  pairId: string;
  verdict: EvaluationVerdict;
  reasons: AffinityReason[];
}

export interface CommunitySupport {
  supporters: number;
  evaluations: number;
  isSimulated: boolean;
}

export type RecommendationStatus = 'pending' | 'accepted' | 'dismissed';

export interface Recommendation {
  id: string;
  profile: PublicProfile;
  sharedInterests: string[];
  affinityReasons: string[];
  communitySupport: CommunitySupport;
  status: RecommendationStatus;
}

export interface UserSummary {
  id: string;
  displayName: string;
  age: number;
  city: string;
  bio: string;
  interests: string[];
  portrait: PortraitSpec;
  relationshipIntent?: RelationshipIntent;
  /** Estadísticas de ejemplo (sintéticas), distintas de la actividad local real de la demo. */
  stats: { evaluations: number; recommendationsReceived: number; proposalsAccepted: number };
  isSynthetic: true;
}

export interface Page<T> {
  items: T[];
  nextCursor: string | null;
}
