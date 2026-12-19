// Generado por scripts/generate-contracts.mjs a partir de contracts/*. No editar a mano.

export interface About {
  bio: string;
  interests: InterestId[];
  lifestyle: LifestyleId[];
  occupation: string | null;
  traits: TraitId[];
}

export interface AboutInput {
  bio?: string;
  interests?: string[];
  lifestyle?: string[];
  occupation?: string | null;
  traits?: string[];
}

/** Generic 202 answer (identical whether or not the email exists). */
export interface Accepted {
  status?: 'accepted';
}

/** The authenticated account (private: only returned to its owner). */
export interface Account {
  ageStatus: AgeStatus;
  birthDate: string | null;
  consents: ConsentState[];
  createdAt: string;
  email: string | null;
  emailVerified: boolean;
  id: string;
  methods: SignInMethods;
  requirements: AccountRequirement[];
  status: AccountStatus;
}

export interface AccountDeleted {
  status?: 'deleted';
  storageCleanupPending?: boolean;
}

export type AccountRequirement = 'verify_email' | 'accept_documents' | 'declare_age';

export type AccountStatus = 'active' | 'disabled' | 'deleted';

export interface ActivityCounts {
  evaluated: number;
  fits: number;
  noFits: number;
}

export interface ActivityDay {
  day: string;
  evaluated: number;
  fits: number;
  noFits: number;
}

export type AgeStatus = 'undeclared' | 'declared' | 'verified';

export interface AssignmentPhoto {
  crop: PhotoCrop | null;
  height: number;
  position: number;
  urls: AssignmentPhotoUrls;
  width: number;
}

/** Relative, assignment-bound signed URLs (valid until `mediaExpiresAt`). */
export interface AssignmentPhotoUrls {
  full: string;
  thumb: string;
}

/** Body of `POST /cupid/assignments` (top-up). Unknown fields ⇒ 422. */
export interface AssignmentRequest {
  want?: number;
}

/** Public subset: only OPEN assignments are ever returned to their Cupid. */
export type AssignmentStatus = 'assigned' | 'viewed';

export type AuthErrorCode =
  | 'invalid_request'
  | 'email_invalid'
  | 'password_too_short'
  | 'password_too_long'
  | 'password_too_common'
  | 'password_contains_email'
  | 'documents_required'
  | 'document_version_outdated'
  | 'invalid_credentials'
  | 'invalid_or_expired_code'
  | 'account_disabled'
  | 'email_not_verified'
  | 'account_requirements_pending'
  | 'not_authenticated'
  | 'token_expired'
  | 'session_expired'
  | 'session_revoked'
  | 'invalid_refresh_token'
  | 'refresh_conflict'
  | 'csrf_check_failed'
  | 'rate_limited'
  | 'provider_disabled'
  | 'invalid_provider_token'
  | 'link_required'
  | 'identity_in_use'
  | 'last_sign_in_method'
  | 'no_password_credential'
  | 'reauthentication_required'
  | 'birth_date_invalid'
  | 'birth_date_in_future'
  | 'underage'
  | 'adult_confirmation_required'
  | 'birth_date_locked'
  | 'consent_required_for_service'
  | 'not_found';

/** RFC 9457 problem returned by identity endpoints. */
export interface AuthProblem {
  code: AuthErrorCode;
  detail: string;
  instance: string;
  requestId: string | null;
  retryAfterSeconds?: number | null;
  status: number;
  title: string;
  type: string;
}

export type AuthProvider = 'apple' | 'google';

export interface AuthProviders {
  apple: boolean;
  emailPassword: boolean;
  google: boolean;
}

export interface AuthResult {
  account: Account;
  tokens: AuthTokens;
}

export interface AuthTokens {
  accessToken: string;
  accessTokenExpiresAt: string;
  refreshToken: string | null;
  refreshTokenExpiresAt: string;
  tokenType?: 'Bearer';
}

export interface Basics {
  birthDate: string | null;
  city: LocalityOption | null;
  firstName: string | null;
  gender: Gender | null;
}

/** The birth date is NOT accepted: it comes from the account (Phase 3, locked). */
export interface BasicsInput {
  cityId?: string | null;
  firstName?: string | null;
  gender?: string | null;
}

export interface ChangePasswordRequest {
  currentPassword: string;
  newPassword: string;
}

/** Prepared for Phase 9: no messaging exists yet (the app never pretends otherwise). */
export interface ChatCapability {
  available?: boolean;
}

export type ClientType = 'native' | 'web';

/** `code` of the problem+json errors of the Phase 7 routes (recommendations, matches...). */
export type ConnectionErrorCode =
  | 'recommendation_not_found'
  | 'recommendation_expired'
  | 'recommendation_unavailable'
  | 'decision_conflict'
  | 'undo_not_allowed'
  | 'already_matched'
  | 'operation_id_reused'
  | 'operation_not_found'
  | 'match_not_found'
  | 'seeking_required'
  | 'cupid_role_required'
  | 'rate_limited';

export interface ConnectionPhoto {
  crop: PhotoCrop | null;
  height: number;
  position: number;
  urls: MediaUrls;
  width: number;
}

/** RFC 9457 problem of the connection routes. */
export interface ConnectionProblem {
  code?: ConnectionErrorCode | null;
  detail: string;
  instance: string;
  matchId?: string | null;
  requestId: string | null;
  retryAfterSeconds?: number | null;
  status: number;
  title: string;
  type: string;
}

/** Result of a state-changing operation (the ORIGINAL result when `replayed`). `matchId` is set only when THIS operation created the match or found it already created. */
export interface ConnectionReceipt {
  kind: OperationKind;
  matchId: string | null;
  matchStatus: MatchStatus | null;
  operationId: string;
  recommendationId: string | null;
  recordedAt: string;
  replayed: boolean;
  state: RecommendationState | null;
}

/** A real coincidence declared by BOTH people («Chispas en común»). */
export interface ConnectionSpark {
  id: string | null;
  kind: ConnectionSparkKind;
  label: string;
}

export type ConnectionSparkKind = 'interest' | 'lifestyle' | 'trait' | 'nearby';

export interface ConsentDecision {
  granted: boolean;
  kind: ConsentKind;
  version: string;
}

export type ConsentKind =
  | 'terms_of_use'
  | 'privacy_notice'
  | 'adult_declaration'
  | 'sensitive_profile_data'
  | 'marketing_emails';

export interface ConsentState {
  current: boolean;
  kind: ConsentKind;
  recordedAt: string;
  required: boolean;
  status: ConsentStatus;
  version: string;
}

export type ConsentStatus = 'accepted' | 'withdrawn';

export interface ConsentsUpdate {
  decisions: ConsentDecision[];
}

/** The caller's own activity as a Cupid, from the server (survives logout and devices). */
export interface CupidActivity {
  dailyLimit: number;
  last30Days: ActivityCounts;
  last7Days: ActivityCounts;
  lastEvaluatedAt: string | null;
  recentDays: ActivityDay[];
  remainingToday: number;
  today: ActivityCounts;
  totals: ActivityCounts;
}

/** One pair authorised for this Cupid. `id` is the only handle the client ever needs. */
export interface CupidAssignment {
  assignedAt: string;
  expiresAt: string;
  first: PairMember;
  id: string;
  mediaExpiresAt: string;
  second: PairMember;
  sparks: Spark[];
  status: AssignmentStatus;
  viewedAt: string | null;
}

/** The Cupid's open assignments, oldest first (the first one is the one to show). */
export interface CupidAssignmentBatch {
  exhausted: boolean;
  items: CupidAssignment[];
  maxOpen: number;
}

/** The caller's OWN aggregate impact as a Cupid. No lists, names, dates per pair, whether a connection is still active or who ended it (ADR 0020 §10). */
export interface CupidImpact {
  attributionVersion: string;
  connections: number;
  evaluated: number;
  fits: number;
  recommendations: number;
  supportedPairs: number;
}

export type DecisionKind = 'interested' | 'declined';

/** `operationId` is generated by the client ONCE per decision and repeated on retries. */
export interface DecisionRequest {
  decision: DecisionKind;
  operationId: string;
}

export interface DeclareAgeRequest {
  birthDate: string;
  confirmsAdult: boolean;
}

export interface DeleteAccountRequest {
  confirm: 'DELETE';
  password?: string | null;
}

export interface DocumentAcceptance {
  kind: ConsentKind;
  version: string;
}

/** Computed by the server on every read (never stored, never sent by the client). */
export interface Eligibility {
  accountActive: boolean;
  ageConfirmed: boolean;
  blockers: EligibilityBlocker[];
  consentGranted: boolean;
  eligible: boolean;
  profileComplete: boolean;
  seekingRequested: boolean;
  visible: boolean;
}

/** Why an account would not be a candidate (future matching, Phase 5). */
export type EligibilityBlocker =
  'seeking_off' | 'profile_incomplete' | 'consent_missing' | 'account_inactive' | 'age_unconfirmed';

export interface EmailRequest {
  email: string;
}

export type EvaluationDecision = 'fit' | 'no_fit';

export interface EvaluationHistoryItem {
  decision: EvaluationDecision;
  evaluatedAt: string;
  id: string;
}

export interface EvaluationHistoryPage {
  items: EvaluationHistoryItem[];
  nextCursor: string | null;
}

/** Result of an evaluation operation (the original one when `replayed`). */
export interface EvaluationReceipt {
  activity: ActivityCounts;
  assignmentId: string;
  decision: EvaluationDecision;
  operationId: string;
  recordedAt: string;
  replayed: boolean;
}

/** One binary decision on an open assignment. `operationId` is generated by the client ONCE per decision and repeated on every retry (idempotency). Unknown fields => 422 (mass-assignment of identity, counters or state is refused loudly, as in `AssignmentRequest`). */
export interface EvaluationRequest {
  decision: EvaluationDecision;
  operationId: string;
}

export interface FieldError {
  code: ValidationCode;
  field: string;
}

/** Private and sensitive: never part of the public profile. */
export type Gender = 'woman' | 'man' | 'nonbinary' | 'another';

export interface GenderOption {
  id: Gender;
  label: string;
}

export interface InterestCategory {
  id: InterestCategoryId;
  interests: InterestOption[];
  label: string;
}

export type InterestCategoryId =
  | 'sport'
  | 'music'
  | 'travel'
  | 'food'
  | 'screen'
  | 'culture'
  | 'nature'
  | 'tech'
  | 'reading'
  | 'art'
  | 'social'
  | 'animals';

export type InterestId =
  | 'running'
  | 'cycling'
  | 'swimming'
  | 'padel'
  | 'football'
  | 'yoga'
  | 'skating'
  | 'climbing'
  | 'gym'
  | 'surfing'
  | 'live_music'
  | 'guitar'
  | 'dance'
  | 'flamenco'
  | 'singing'
  | 'festivals'
  | 'travel'
  | 'getaways'
  | 'beach'
  | 'languages'
  | 'market_cooking'
  | 'specialty_coffee'
  | 'wine'
  | 'baking'
  | 'tapas'
  | 'indie_film'
  | 'series'
  | 'documentaries'
  | 'classic_film'
  | 'museums'
  | 'theatre'
  | 'podcasts'
  | 'history'
  | 'city_walks'
  | 'hiking'
  | 'mountains'
  | 'gardening'
  | 'camping'
  | 'beach_walks'
  | 'video_games'
  | 'programming'
  | 'science'
  | 'gadgets'
  | 'books'
  | 'poetry'
  | 'comics'
  | 'book_clubs'
  | 'photography'
  | 'illustration'
  | 'ceramics'
  | 'painting'
  | 'design'
  | 'board_games'
  | 'volunteering'
  | 'karaoke'
  | 'friends_plans'
  | 'dogs'
  | 'cats'
  | 'birdwatching'
  | 'animal_shelters';

export interface InterestOption {
  id: InterestId;
  label: string;
}

export interface LegalDocument {
  kind: ConsentKind;
  provisional: boolean;
  required: boolean;
  summary: string;
  title: string;
  version: string;
}

export interface LegalDocuments {
  documents: LegalDocument[];
}

export interface LifestyleCategory {
  exclusive: boolean;
  id: LifestyleCategoryId;
  label: string;
  options: LifestyleOption[];
}

export type LifestyleCategoryId =
  'schedule' | 'activity' | 'pets' | 'food' | 'work' | 'mobility' | 'home' | 'pace' | 'habits';

export type LifestyleId =
  | 'early_bird'
  | 'night_owl'
  | 'regular_exercise'
  | 'has_dog'
  | 'has_cat'
  | 'home_cooking'
  | 'vegetarian'
  | 'remote_work'
  | 'car_free'
  | 'houseplants'
  | 'quiet_life'
  | 'spontaneous'
  | 'non_smoker';

export interface LifestyleOption {
  id: LifestyleId;
  label: string;
}

export interface LinkedIdentity {
  emailHint: string | null;
  linkedAt: string;
  provider: AuthProvider;
}

export interface LivenessResponse {
  environment: string;
  service: string;
  status: 'ok';
  version: string;
}

/** A Spanish municipality (approximate location; never the user's exact position). */
export interface LocalityOption {
  id: string;
  name: string;
  province: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LogoutRequest {
  refreshToken?: string | null;
}

export interface MatchDetail {
  chat: ChatCapability;
  createdAt: string;
  id: string;
  mediaExpiresAt: string | null;
  person: PersonProfile | null;
  sparks: ConnectionSpark[];
  status: MatchStatus;
}

export interface MatchPage {
  items: MatchSummary[];
  nextCursor: string | null;
}

export type MatchStatus = 'active' | 'ended' | 'unavailable';

export interface MatchSummary {
  celebrate: boolean;
  createdAt: string;
  id: string;
  mediaExpiresAt: string;
  person: PersonCard;
  status: MatchStatus;
}

/** `code` of the problem+json errors of /cupid/* (Phase 5). */
export type MatchmakingErrorCode =
  | 'cupid_role_required'
  | 'assignment_not_found'
  | 'assignment_expired'
  | 'assignment_unavailable'
  | 'rate_limited'
  | 'evaluation_conflict'
  | 'operation_id_reused'
  | 'operation_not_found'
  | 'daily_limit_reached';

/** RFC 9457 problem of the matchmaking routes. */
export interface MatchmakingProblem {
  code?: MatchmakingErrorCode | null;
  detail: string;
  instance: string;
  requestId: string | null;
  retryAfterSeconds?: number | null;
  status: number;
  title: string;
  type: string;
}

export type MediaKind = 'recommendations' | 'matches';

export type MediaSide = 'other' | 'low' | 'high';

/** Relative signed URLs (valid until `mediaExpiresAt`). */
export interface MediaUrls {
  full: string;
  thumb: string;
}

export interface MemberPrompt {
  answer: string;
  questionId: PromptId;
}

/** Owner projection (private). Photos are listed by GET /me/photos. */
export interface MyProfile {
  about: About;
  ageVerified: boolean;
  basics: Basics;
  completeness: ProfileCompleteness;
  declaredAge: number | null;
  eligibility: Eligibility;
  photoCount: number;
  preferences: StoredSearchPreferences | null;
  profileStatus: ProfileStatus;
  prompts: PromptAnswer[];
  roles: Roles;
  updatedAt: string | null;
  version: number;
}

export interface OidcLinkRequest {
  idToken: string;
  nonce: string;
}

export interface OidcNonce {
  expiresAt: string;
  nonce: string;
}

export interface OidcSignInRequest {
  acceptedDocuments?: DocumentAcceptance[];
  idToken: string;
  nonce: string;
}

export interface OnboardingDraft {
  revision: number;
  step: WizardStep;
  updatedAt: string;
  values: {
    [key: string]: unknown;
  };
}

export interface OnboardingDraftEnvelope {
  draft: OnboardingDraft | null;
}

/** Wizard values exactly as typed (never published). Size-capped on the server. */
export interface OnboardingDraftInput {
  expectedRevision?: number | null;
  step: string;
  values: {
    [key: string]: unknown;
  };
}

export type OperationKind = 'decide' | 'undo' | 'withdraw' | 'recover' | 'end_match';

/** Body of undo / withdraw / recover / end (idempotent by `operationId`). */
export interface OperationRequest {
  operationId: string;
}

/** Public profile of one person of the pair (no surname, no distance, no identifiers). */
export interface PairMember {
  age: number;
  bio: string;
  city: string | null;
  firstName: string;
  interests: InterestId[];
  lifestyle: LifestyleId[];
  occupation: string | null;
  photos: AssignmentPhoto[];
  prompts: MemberPrompt[];
  slot: PairSlot;
  traits: TraitId[];
}

export type PairSlot = 'first' | 'second';

export interface PersonCard {
  age: number;
  city: string | null;
  firstName: string;
  photo: ConnectionPhoto | null;
}

/** Public projection of the other person (no surname, no distance, no identifiers). */
export interface PersonProfile {
  age: number;
  bio: string;
  city: string | null;
  firstName: string;
  interests: InterestId[];
  lifestyle: LifestyleId[];
  occupation: string | null;
  photos: ConnectionPhoto[];
  prompts: PersonPrompt[];
  traits: TraitId[];
}

export interface PersonPrompt {
  answer: string;
  questionId: PromptId;
}

/** Normalised rectangle (fractions 0-1 of the full image); aspect 4:5 in pixels. */
export interface PhotoCrop {
  height: number;
  width: number;
  x: number;
  y: number;
}

export interface PhotoCropInput {
  height: number;
  width: number;
  x: number;
  y: number;
}

export interface PhotoCropUpdate {
  crop: PhotoCropInput;
}

export interface PhotoMeta {
  byteSize: number;
  createdAt: string;
  crop: PhotoCrop | null;
  height: number;
  id: string;
  mimeType: string;
  moderationStatus: PhotoModerationStatus;
  position: number;
  processingStatus: PhotoProcessingStatus;
  urls: PhotoUrls;
  urlsExpireAt: string;
  width: number;
}

/** Accepted uploads. HEIC/HEIF is converted to JPEG by the clients (ADR 0014). */
export type PhotoMimeType = 'image/jpeg' | 'image/png' | 'image/webp';

export type PhotoModerationStatus = 'not_reviewed' | 'approved' | 'rejected';

export interface PhotoOrder {
  photoIds: string[];
}

export type PhotoProcessingStatus = 'pending_upload' | 'processing' | 'ready' | 'failed';

export interface PhotoUpload {
  expiresAt: string;
  photo?: PhotoMeta | null;
  photoId: string;
  status: PhotoProcessingStatus;
  uploadPath: string;
}

/** Reserve a slot. Idempotent by `clientUploadId` (a UUID the client keeps per attempt). */
export interface PhotoUploadRequest {
  byteSize: number;
  clientUploadId: string;
  crop?: PhotoCropInput | null;
  mimeType: string;
  replacesPhotoId?: string | null;
}

/** Signed paths relative to the API origin (`/api/v1/media/...`); valid until urlsExpireAt. */
export interface PhotoUrls {
  full: string;
  thumb: string;
}

export type PhotoVariant = 'full' | 'thumb';

/** RFC 9457 problem. 422s carry `errors` as FieldError[]; 409 conflicts `currentVersion`. */
export interface ProblemDetail {
  code?: ProfileErrorCode | null;
  currentVersion?: number | null;
  detail: string;
  errors?: FieldError[] | null;
  instance: string;
  requestId: string | null;
  retryAfterSeconds?: number | null;
  status: number;
  title: string;
  type: string;
}

export interface ProfileCatalog {
  genders: GenderOption[];
  interestCategories: InterestCategory[];
  lifestyleCategories: LifestyleCategory[];
  limits: ProfileLimits;
  prompts: PromptOption[];
  traits: TraitOption[];
}

export interface ProfileCompleteness {
  cupidReady: boolean;
  missingRecommended: RequirementId[];
  missingRequired: RequirementId[];
  percent: number;
  seekingReady: boolean;
}

/** `code` of the problem+json errors of /me/* (Phase 4); 422s also carry `errors`. */
export type ProfileErrorCode =
  | 'validation_failed'
  | 'version_conflict'
  | 'consent_required'
  | 'not_found'
  | 'photo_limit_reached'
  | 'file_too_large'
  | 'unsupported_media_type'
  | 'upload_not_pending'
  | 'rate_limited';

export interface ProfileLimits {
  bioMax: number;
  cityMax: number;
  cityMin: number;
  distanceMaxKm: number;
  distanceMinKm: number;
  distanceSliderMinKm: number;
  distanceStepKm: number;
  draftMaxBytes: number;
  firstNameMax: number;
  firstNameMin: number;
  interestsMax: number;
  interestsRecommended: number;
  lifestyleMax: number;
  localityQueryMin: number;
  localityResultsMax: number;
  maxAge: number;
  minAge: number;
  occupationMax: number;
  photoAspect: number;
  photoMaxAspectRatio: number;
  photoMaxBytes: number;
  photoMaxDimension: number;
  photoMaxPixels: number;
  photoMimeTypes: PhotoMimeType[];
  photoMinDimension: number;
  photosMax: number;
  photosMinForSeeking: number;
  promptAnswerMax: number;
  promptsMax: number;
  traitsMax: number;
}

export type ProfileStatus = 'not_started' | 'incomplete' | 'complete';

/** Sections present replace the stored ones. `expectedVersion`: optimistic concurrency. */
export interface ProfileUpdate {
  about?: AboutInput | null;
  basics?: BasicsInput | null;
  expectedVersion?: number | null;
  prompts?: PromptAnswerInput[] | null;
}

export interface PromptAnswer {
  answer: string;
  questionId: PromptId;
}

export interface PromptAnswerInput {
  answer: string;
  questionId: string;
}

export type PromptId = 'sunday' | 'date' | 'laugh' | 'talk' | 'win' | 'know';

export interface PromptOption {
  id: PromptId;
  label: string;
}

export interface PublicPhoto {
  crop: PhotoCrop | null;
  height: number;
  id: string;
  position: number;
  url: string | null;
  width: number;
}

/** What others may see. No birth date, gender, preferences, roles, email or location. */
export interface PublicProfileView {
  age: number;
  bio: string;
  city: string | null;
  firstName: string;
  interests: InterestId[];
  lifestyle: LifestyleId[];
  occupation: string | null;
  photos: PublicPhoto[];
  prompts: PromptAnswer[];
  traits: TraitId[];
}

export interface ReadinessChecks {
  database: 'ok' | 'unavailable';
}

export interface ReadinessResponse {
  checks: ReadinessChecks;
  status: 'ok' | 'unavailable';
}

/** One recommendation of the caller. `id` is THEIR handle (the other person has another). */
export interface Recommendation {
  availableAt: string;
  canRecover: boolean;
  canUndo: boolean;
  canWithdraw: boolean;
  decidedAt: string | null;
  expiresAt: string;
  id: string;
  mediaExpiresAt: string;
  origin: RecommendationOrigin;
  person: PersonProfile;
  sparks: ConnectionSpark[];
  state: RecommendationState;
  viewedAt: string | null;
}

/** Why the caller does (not) receive recommendations (natural states in the app). */
export type RecommendationEligibility =
  'ready' | 'not_seeking' | 'consent_required' | 'profile_incomplete';

/** `items`: undecided recommendations, best first (at most `limit`). `reviewed`: the caller's decided recommendations whose opportunity is still open (interest waiting / recoverable). */
export interface RecommendationFeed {
  eligibility: RecommendationEligibility;
  hasMore: boolean;
  items: Recommendation[];
  pendingCelebrations: number;
  reviewed: Recommendation[];
}

export type RecommendationOrigin = 'community';

/** The CALLER's own decision. Never the other person's. */
export type RecommendationState = 'pending' | 'interested' | 'declined';

export interface RefreshRequest {
  refreshToken?: string | null;
}

export interface RegisterRequest {
  acceptedDocuments: DocumentAcceptance[];
  email: string;
  password: string;
}

export type RequirementId =
  | 'first_name'
  | 'birth_date'
  | 'city'
  | 'gender'
  | 'photo'
  | 'preference_genders'
  | 'bio'
  | 'interests'
  | 'prompts'
  | 'more_photos'
  | 'lifestyle';

export interface ResetPasswordRequest {
  code: string;
  email: string;
  newPassword: string;
}

export interface Roles {
  cupid: boolean;
  seeking: boolean;
}

export interface RolesUpdate {
  cupid: boolean;
  seeking: boolean;
}

export interface SearchPreferencesInput {
  ageMax: number;
  ageMin: number;
  anyGender?: boolean;
  expectedVersion?: number | null;
  genders: string[];
  maxDistanceKm: number;
}

export interface SessionInfo {
  clientType: ClientType;
  createdAt: string;
  current: boolean;
  deviceLabel: string | null;
  id: string;
  lastSeenAt: string;
}

export interface SessionList {
  sessions: SessionInfo[];
}

export interface SignInMethods {
  identities: LinkedIdentity[];
  password: boolean;
}

/** A real coincidence declared by BOTH people. `id` = catalog id (null for `nearby`). */
export interface Spark {
  id: string | null;
  kind: SparkKind;
  label: string;
}

export type SparkKind = 'interest' | 'lifestyle' | 'trait' | 'nearby';

export interface StoredSearchPreferences {
  ageMax: number;
  ageMin: number;
  anyGender: boolean;
  genders: Gender[];
  maxDistanceKm: number;
  version: number;
}

export type TraitId =
  | 'curiosity'
  | 'calm'
  | 'humor'
  | 'spontaneity'
  | 'organization'
  | 'empathy'
  | 'adventure'
  | 'creativity'
  | 'sociability'
  | 'introspection';

export interface TraitOption {
  id: TraitId;
  label: string;
}

export type ValidationCode =
  | 'required'
  | 'too_short'
  | 'too_long'
  | 'invalid_format'
  | 'invalid_date'
  | 'future_date'
  | 'underage'
  | 'too_old'
  | 'unknown_option'
  | 'duplicate'
  | 'too_many'
  | 'exclusive_conflict'
  | 'invalid_range'
  | 'out_of_range'
  | 'unsupported_type'
  | 'file_too_large'
  | 'too_small'
  | 'conflict'
  | 'invalid_crop'
  | 'invalid_image'
  | 'dimensions_too_large'
  | 'invalid_aspect';

export interface VerifyEmailRequest {
  code: string;
  email: string;
  password: string;
}

export type WizardStep = 'basics' | 'photos' | 'about' | 'preferences' | 'prompts' | 'preview';
