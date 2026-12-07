import type { CandidatePair, EvaluationInput, Page, Recommendation, UserSummary } from '@/domain';

export interface CupidRepository {
  getPairs(cursor?: string | null): Promise<Page<CandidatePair>>;
  /** Idempotente por pairId: una nueva valoración sustituye a la anterior. */
  submitEvaluation(input: EvaluationInput): Promise<{ accepted: boolean }>;
  /** Retira la valoración de un par (deshacer). No falla si no existía. */
  retractEvaluation(pairId: string): Promise<void>;
}

export interface RecommendationRepository {
  list(): Promise<Recommendation[]>;
  /** Decide sobre una propuesta. `pending` la devuelve a «Nuevas» (deshacer la última decisión). */
  respond(id: string, decision: 'accepted' | 'dismissed' | 'pending'): Promise<Recommendation>;
}

export interface ProfileRepository {
  getMe(): Promise<UserSummary>;
}

export interface Repositories {
  cupid: CupidRepository;
  recommendations: RecommendationRepository;
  profile: ProfileRepository;
  /** Solo en la fuente mock: restablece el estado de la demo. */
  demo?: { reset(): Promise<void> };
}
