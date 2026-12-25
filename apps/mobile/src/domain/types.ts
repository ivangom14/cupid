import type { PhotoCrop } from '@/contracts/api.generated';

export type Role = 'cupid' | 'candidate';
export type ModeChoice = 'cupid' | 'candidate' | 'both';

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

/**
 * Foto de perfil. `source` es una URL remota (perfiles reales, futuro) o un módulo de imagen
 * empaquetado (`require(...)`, solo fotos sintéticas de la demo). Si no carga, la interfaz usa
 * el retrato ilustrado con el mismo índice como respaldo.
 */
export interface ProfilePhoto {
  id: string;
  source: { uri: string } | number;
  /** Variante reducida de la misma imagen (mismas proporciones), para avatares. */
  thumbSource?: { uri: string };
  /** Descripción accesible breve de la escena (sin rasgos sensibles). */
  alt: string;
  /** Dimensiones originales en píxeles: permiten un recorte por punto de interés sin deformar. */
  width?: number;
  height?: number;
  /** Punto de interés normalizado (0–1), normalmente el centro de la cara. Sin él, recorte centrado. */
  focus?: { x: number; y: number };
  /** Encuadre 4:5 guardado (rectángulo normalizado sobre la imagen original). Prevalece sobre `focus`. */
  crop?: PhotoCrop;
  /** Ancho relativo de la cara respecto al ancho de la foto (0–1): encuadre de miniaturas. */
  faceSize?: number;
}

export interface PublicProfile {
  id: string;
  /** Solo el nombre de pila (nunca apellidos). */
  displayName: string;
  age: number;
  /** Ubicación aproximada (ciudad o barrio), nunca exacta. */
  city: string;
  /**
   * Distancia aproximada respecto a la persona usuaria (km). Solo tiene sentido en «Para ti»;
   * en el modo Cupido no se muestra (sería ambigua respecto al evaluador).
   */
  distanceKm?: number;
  occupation?: string;
  /** Línea breve para la primera vista (≤ 70 caracteres). */
  tagline: string;
  bio: string;
  interests: string[];
  lifestyle: string[];
  /** Rasgos de personalidad (etiquetas del catálogo). Solo perfiles servidos por la API. */
  traits?: string[];
  goals: string[];
  idealPlan?: string;
  prompts: ProfilePrompt[];
  /** Fotos (0-4), la primera es la principal. Vacío ⇒ se usan los retratos ilustrados. */
  photos: ProfilePhoto[];
  /** ≥ 1 retrato ilustrado: respaldo de cada foto (mismo índice) o galería si no hay fotos. */
  portraits: PortraitSpec[];
  /** @deprecated Fase 1; se mantiene por compatibilidad del avatar por iniciales. */
  avatarSeed: number;
  /** `true` en el catálogo ficticio de la demo; `false` en el perfil propio de la persona usuaria. */
  isSynthetic: boolean;
}

export type SparkKind = 'interest' | 'lifestyle' | 'trait' | 'goal' | 'plan' | 'nearby';

/** Punto de afinidad entre dos personas («Chispas en común»), derivado de sus datos. */
export interface AffinitySpark {
  kind: SparkKind;
  label: string;
}

export interface CandidatePair {
  id: string;
  first: PublicProfile;
  second: PublicProfile;
  /** Distancia aproximada entre ambas personas (km). Solo demo: la API nunca la expone. */
  distanceBetweenKm?: number;
  /** Cuentas (Fase 5): id de la asignación del servidor (única referencia que el cliente necesita). */
  assignmentId?: string;
  /** Cuentas (Fase 5): chispas calculadas por el servidor (solo coincidencias reales de ambas). */
  sparks?: AffinitySpark[];
  sharedInterests: string[];
  affinityHints: string[];
}

/** Fase 1C: decisión binaria. fit = «¡Flechazo!» (recomendación, nunca match); no_fit = «No encajan». */
export type EvaluationVerdict = 'fit' | 'no_fit';

export interface EvaluationInput {
  pairId: string;
  verdict: EvaluationVerdict;
}

export interface CommunitySupport {
  supporters: number;
  evaluations: number;
  isSimulated: boolean;
}

export type RecommendationStatus = 'pending' | 'accepted' | 'dismissed';

/** Qué puede hacer la persona con su decisión (solo recomendaciones reales; lo decide el servidor). */
export interface RecommendationControls {
  canUndo: boolean;
  canWithdraw: boolean;
  canRecover: boolean;
}

export interface Recommendation {
  id: string;
  /** `community` = recomendación real respaldada por Cupidos (sin cifras); sin valor = demo. */
  origin?: 'community';
  /** Solo recomendaciones reales: qué reversiones permite hoy el servidor. */
  controls?: RecommendationControls;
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
  /** Estadísticas de ejemplo (sintéticas), distintas de la actividad local real de la demo. */
  stats: { evaluations: number; recommendationsReceived: number; proposalsAccepted: number };
  isSynthetic: true;
}

export interface Page<T> {
  items: T[];
  nextCursor: string | null;
}
