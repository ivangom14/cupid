import type {
  CandidatePair,
  EvaluationInput,
  MyPhoto,
  MyProfile,
  MyProfileInput,
  Page,
  ProfileCatalog,
  ProfileDraft,
  Recommendation,
  SearchPreferences,
  UserSummary,
} from '@/domain';

export interface CupidRepository {
  getPairs(cursor?: string | null): Promise<Page<CandidatePair>>;
  /** Idempotente por pairId: una nueva valoración sustituye a la anterior. */
  submitEvaluation(input: EvaluationInput): Promise<{ accepted: boolean }>;
}

export interface RecommendationRepository {
  list(): Promise<Recommendation[]>;
  /** Decide sobre una propuesta. `pending` la devuelve a «Nuevas» (deshacer la última decisión). */
  respond(id: string, decision: 'accepted' | 'dismissed' | 'pending'): Promise<Recommendation>;
}

export interface ProfileRepository {
  getMe(): Promise<UserSummary>;
}

/** Perfil propio (Fase 2). Los roles viven en la sesión; la completitud se calcula en el dominio. */
export interface MyProfileRepository {
  getCatalog(): Promise<ProfileCatalog>;
  /** `null` = aún no creado. */
  getMyProfile(): Promise<MyProfile | null>;
  /** Valida con el dominio; lanza `ProfileValidationError` con `{ field, code }[]`. */
  saveProfile(input: MyProfileInput): Promise<MyProfile>;
  updatePreferences(preferences: SearchPreferences): Promise<MyProfile>;
  getDraft(): Promise<ProfileDraft | null>;
  saveDraft(draft: ProfileDraft): Promise<void>;
  discardDraft(): Promise<void>;
  /** Fotos ficticias de prueba (solo mock); la fuente `api` devuelve `[]`. */
  listSamplePhotos(): Promise<MyPhoto[]>;
}

export interface Repositories {
  cupid: CupidRepository;
  recommendations: RecommendationRepository;
  profile: ProfileRepository;
  me: MyProfileRepository;
  /** Solo en la fuente mock: restablece el estado de la demo. */
  demo?: { reset(): Promise<void> };
}
