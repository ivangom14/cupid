export type Role = 'cupid' | 'candidate';
export type ModeChoice = 'cupid' | 'candidate' | 'both';

export interface PublicProfile {
  id: string;
  displayName: string;
  age: number;
  city: string;
  distanceKm?: number;
  occupation?: string;
  bio: string;
  interests: string[];
  lifestyle: string[];
  goals: string[];
  avatarSeed: number;
  isSynthetic: true;
}

export interface CandidatePair {
  id: string;
  first: PublicProfile;
  second: PublicProfile;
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
  stats: { evaluations: number; recommendationsReceived: number; proposalsAccepted: number };
  isSynthetic: true;
}

export interface Page<T> {
  items: T[];
  nextCursor: string | null;
}
