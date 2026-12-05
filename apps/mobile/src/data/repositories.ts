import type { CandidatePair, EvaluationInput, Page, Recommendation, UserSummary } from '@/domain';

export interface CupidRepository {
  getPairs(cursor?: string | null): Promise<Page<CandidatePair>>;
  submitEvaluation(input: EvaluationInput): Promise<{ accepted: boolean }>;
}

export interface RecommendationRepository {
  list(): Promise<Recommendation[]>;
  respond(id: string, decision: 'accepted' | 'dismissed'): Promise<Recommendation>;
}

export interface ProfileRepository {
  getMe(): Promise<UserSummary>;
}

export interface Repositories {
  cupid: CupidRepository;
  recommendations: RecommendationRepository;
  profile: ProfileRepository;
}
