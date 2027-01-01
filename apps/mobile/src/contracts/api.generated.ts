// Generado por scripts/generate-contracts.mjs a partir de contracts/*. No editar a mano.

export interface About {
  bio: string;
  interests: InterestId[];
  occupation: string | null;
}

export interface AboutInput {
  bio?: string;
  interests?: string[];
  occupation?: string | null;
}

/** Generic 202 answer (identical whether or not the email exists). */
export interface Accepted {
  status?: 'accepted';
}

/** The authenticated account (private: only returned to its owner). */
export interface Account {
  ageDeclarationLocked?: boolean;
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
  receiptToken: string;
  status?: 'deleted';
  storageCleanupPending?: boolean;
}

export type AccountRequirement = 'verify_email' | 'accept_documents' | 'declare_age';

export type AccountStatus = 'active' | 'disabled' | 'deleted';

export interface AccountViewOut {
  accountId: string;
  blocksMade: number;
  blocksReceived: number;
  cases: CaseSummaryOut[];
  measures: ActionOut[];
  reportsMade: number;
  reportsReceivedByCategory: {
    [key: string]: number;
  };
  restrictions: {
    [key: string]: unknown;
  }[];
  status: string;
}

export interface ActionIn {
  confirm: true;
  durationHours?: number | null;
  expectedVersion: number;
  justification: string;
  kind: ActionKind;
  preventive?: boolean;
  reasonCode: ReportCategory;
  target?: ActionTargetIn | null;
}

export type ActionKind =
  | 'no_violation'
  | 'warning'
  | 'correction_request'
  | 'content_removal'
  | 'restrict_publish'
  | 'restrict_evaluate'
  | 'restrict_discover'
  | 'restrict_contact'
  | 'suspension_temporary'
  | 'suspension_indefinite'
  | 'permanent_disable';

export interface ActionOut {
  appliedBy?: string | null;
  createdAt: string;
  endsAt?: string | null;
  id: string;
  justification?: string | null;
  kind: ActionKind;
  preventive: boolean;
  reasonCode: string;
  revokeReason?: string | null;
  revokedAt?: string | null;
  startsAt: string;
  status: 'active' | 'completed' | 'expired' | 'revoked';
  targetField?: string | null;
  targetPhotoId?: string | null;
}

export interface ActionTargetIn {
  field?: string | null;
  photoId?: string | null;
}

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

export interface AddEmailRequest {
  code: string;
  email: string;
  password?: string | null;
}

export interface AdminMeOut {
  accountId: string;
  permissions: string[];
  reauthWindowMinutes: number;
  roles: string[];
}

export interface AdminOverviewOut {
  assignedToMe: number;
  casesByStatus: {
    [key: string]: number;
  };
  openByPriority: {
    [key: string]: number;
  };
  overdueByPriority: {
    [key: string]: number;
  };
  pendingAppeals: number;
  photosToReview: number;
  slaPolicyVersion: string;
  unassigned: number;
}

export type AgeStatus = 'undeclared' | 'declared' | 'verified';

export interface AppealAdminOut {
  actionId: string;
  caseId?: string | null;
  createdAt: string;
  id: string;
  measureKind?: ActionKind | null;
  resolutionNote?: string | null;
  resolvedAt?: string | null;
  reviewer?: string | null;
  statement?: string | null;
  status: 'pending' | 'in_review' | 'upheld' | 'rejected' | 'closed';
}

export interface AppealAdminPage {
  items: AppealAdminOut[];
  nextCursor?: string | null;
}

export interface AppealIn {
  operationId: string;
  statement?: string | null;
}

export interface AppealOut {
  createdAt: string;
  id: string;
  status: 'pending' | 'in_review' | 'upheld' | 'rejected' | 'closed';
}

export interface AppealSummary {
  createdAt: string;
  id: string;
  outcome?: 'upheld' | 'rejected' | null;
  resolvedAt?: string | null;
  status: 'pending' | 'in_review' | 'upheld' | 'rejected' | 'closed';
}

export interface AssignIn {
  assignee: string;
}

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

export interface AuditEntryOut {
  action: string;
  actor?: string | null;
  actorKind: string;
  caseId?: string | null;
  id: number;
  occurredAt: string;
  reason?: string | null;
  resourceId?: string | null;
  resourceKind: string;
  result: string;
}

export interface AuditPage {
  items: AuditEntryOut[];
  nextCursor?: string | null;
}

export type AuthErrorCode =
  | 'invalid_request'
  | 'email_invalid'
  | 'email_reserved'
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
  | 'age_declaration_locked'
  | 'invalid_code'
  | 'consent_required_for_service'
  | 'not_found'
  | 'phone_invalid'
  | 'phone_not_supported'
  | 'phone_in_use'
  | 'email_in_use'
  | 'email_already_set'
  | 'password_required';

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
  phone?: boolean;
  phoneRegions?: string[];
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

export interface BadgeCatalog {
  catalogVersion: string;
  items: BadgeView[];
}

export type BadgeCategory = 'quality' | 'consistency' | 'experience';

export interface BadgeView {
  category: BadgeCategory;
  description: string;
  earned: boolean;
  earnedAt: string | null;
  howTo: string;
  icon: string;
  id: string;
  name: string;
  progress?: number | null;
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

/** What a reward gives. Public marks only show where the Cupid chose to be public. */
export type Benefit =
  'public_frame' | 'public_seal' | 'public_ribbon' | 'spotlight_featured' | 'spotlight_rising';

export interface BlockOut {
  createdAt: string;
  id: string;
  person: BlockedPerson;
  source: BlockSource;
}

export interface BlockPage {
  items: BlockOut[];
  nextCursor: string | null;
}

export interface BlockRequest {
  operationId: string;
  target: TargetRefIn;
}

export type BlockSource =
  'profile' | 'cupid_pair' | 'recommendation' | 'connection' | 'safety_center' | 'report';

export interface BlockedPerson {
  firstName: string | null;
}

/** What a restriction can take away from an account (checked in the backend, never the UI). */
export type Capability = 'discover' | 'evaluate' | 'contact' | 'publish';

export interface CaseDetailOut {
  actions: ActionOut[];
  appeals: AppealAdminOut[];
  case: CaseSummaryOut;
  contentWithheld?: boolean;
  events: CaseEventOut[];
  evidence: EvidenceSummaryOut[];
  notes: NoteOut[];
  reports: CaseReportOut[];
  resolutionJustification?: string | null;
  subject: CaseSubjectOut;
  subjectPhotoId?: string | null;
}

export interface CaseEventOut {
  actor?: string | null;
  detail: {
    [key: string]: unknown;
  };
  fromStatus?: string | null;
  id: number;
  kind: string;
  occurredAt: string;
  toStatus?: string | null;
}

export interface CasePage {
  items: CaseSummaryOut[];
  nextCursor?: string | null;
}

export interface CaseReportOut {
  category: ReportCategory;
  createdAt: string;
  description?: string | null;
  id: string;
  reporter: string;
  signals: string[];
  targetKind: TargetKind;
}

export type CaseStatus =
  | 'open'
  | 'in_review'
  | 'awaiting_info'
  | 'escalated'
  | 'resolved_no_violation'
  | 'resolved_actioned'
  | 'closed';

export interface CaseSubjectOut {
  accountId?: string | null;
  accountStatus?: string | null;
  activeRestrictions: string[];
  profile?: {
    [key: string]: unknown;
  } | null;
}

export interface CaseSummaryOut {
  ageHours: number;
  assignee?: string | null;
  category: ReportCategory;
  createdAt: string;
  decision?: string | null;
  dueAt: string;
  id: string;
  overdue: boolean;
  priority: number;
  reportCount: number;
  restricted: boolean;
  status: CaseStatus;
  subjectKind: 'account' | 'photo' | 'profile_field';
  synthetic: boolean;
  updatedAt: string;
  version: number;
}

export interface CategoryOut {
  id: ReportCategory;
  targets: TargetKind[];
}

export interface CategoryPreference {
  category: NotificationCategory;
  inApp: boolean;
  inAppConfigurable: boolean;
  push: boolean;
  pushConfigurable?: boolean;
}

export interface CategoryPreferenceIn {
  category: NotificationCategory;
  inApp?: boolean | null;
  push?: boolean | null;
}

export interface CenterHelpLine {
  body: string;
  emergency: boolean;
  id: string;
  phone: string | null;
  title: string;
}

export interface CenterNorm {
  body: string;
  id: string;
  title: string;
}

export interface ChangePasswordRequest {
  currentPassword: string;
  newPassword: string;
}

/** The send was stored: `ref` is the client's `clientMessageId`. */
export interface ChatAckFrame {
  message: ChatMessage;
  ref: string;
  replayed: boolean;
  type: 'ack';
}

/** First frame of every socket: the short-lived access token (never in the URL). */
export interface ChatAuthFrame {
  token: string;
  type: 'auth';
}

/** Phase 9: `true` while the connection is accessible (the conversation has the match's id). */
export interface ChatCapability {
  available?: boolean;
}

/** Any frame the client may send. */
export type ChatClientFrame = ChatAuthFrame | ChatPingFrame | ChatSendFrame | ChatReadFrame;

/** Query the conversation again: ended, blocked, restricted or recovered (no reason). */
export interface ChatConversationChangedFrame {
  conversationId: string;
  type: 'conversation.changed';
}

/** A read cursor moved. `unreadCount` only when `reader` is `me`. */
export interface ChatConversationReadFrame {
  conversationId: string;
  reader: 'me' | 'other';
  type: 'conversation.read';
  unreadCount?: number | null;
  upToSeq: number;
}

/** `code` is a `ChatErrorCode` or `invalid_frame` / `internal_error`; `ref` is the `clientMessageId` (send) or the conversation id (read) it answers. */
export interface ChatErrorFrame {
  code: string;
  ref?: string | null;
  retryAfterSeconds?: number | null;
  type: 'error';
}

/** `clientMessageId` only on the caller's own messages. NEVER the sender's account id. */
export interface ChatMessage {
  body: string;
  clientMessageId: string | null;
  conversationId: string;
  createdAt: string;
  id: string;
  sentByMe: boolean;
  seq: number;
}

/** A committed message, to every socket of both members (`sentByMe` per recipient). */
export interface ChatMessageCreatedFrame {
  conversationId: string;
  message: ChatMessage;
  type: 'message.created';
}

/** The other person: public card only (no surname, distance, city or identifiers). */
export interface ChatPerson {
  age: number;
  firstName: string;
  photo: ConnectionPhoto | null;
}

export interface ChatPingFrame {
  type: 'ping';
}

export interface ChatPongFrame {
  type: 'pong';
}

/** RFC 9457 problem of the chat routes. */
export interface ChatProblem {
  code?: string | null;
  detail: string;
  instance: string;
  requestId: string | null;
  retryAfterSeconds?: number | null;
  status: number;
  title: string;
  type: string;
}

/** Same semantics as `POST /conversations/{id}/read`. */
export interface ChatReadFrame {
  conversationId: string;
  type: 'read';
  upToSeq: number;
}

export interface ChatReadyFrame {
  heartbeatSeconds: number;
  policyVersion: string;
  type: 'ready';
}

/** Same semantics as `POST /conversations/{id}/messages` (idempotent by `clientMessageId`). */
export interface ChatSendFrame {
  body: string;
  clientMessageId: string;
  conversationId: string;
  type: 'message.send';
}

/** Any frame the server may send. */
export type ChatServerFrame =
  | ChatReadyFrame
  | ChatPongFrame
  | ChatAckFrame
  | ChatMessageCreatedFrame
  | ChatConversationReadFrame
  | ChatConversationChangedFrame
  | ChatErrorFrame;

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

export type ConnectionSparkKind = 'interest' | 'nearby';

/** Where a consent change happened (Phase 15, `consent_records.context`). */
export type ConsentContext =
  'sign_up' | 'account_settings' | 'password_reset' | 'support' | 'system';

export interface ConsentDecision {
  granted: boolean;
  kind: ConsentKind;
  version: string;
}

export interface ConsentHistory {
  items: ConsentHistoryItem[];
  nextCursor?: string | null;
}

export interface ConsentHistoryItem {
  context: ConsentContext | null;
  kind: ConsentKind;
  recordedAt: string;
  status: ConsentStatus;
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

export interface ConversationDetail {
  createdAt: string;
  id: string;
  lastSeq: number;
  mediaExpiresAt: string;
  myReadSeq: number;
  otherReadSeq: number;
  person: ChatPerson;
  status: 'active';
  unreadCount: number;
}

export interface ConversationPage {
  items: ConversationSummary[];
  nextCursor: string | null;
}

export interface ConversationSummary {
  id: string;
  lastActivityAt: string;
  lastMessage: LastMessage | null;
  mediaExpiresAt: string;
  person: ChatPerson;
  unreadCount: number;
}

/** Counters of ACCESSIBLE conversations only (bounded to 200 conversations with unread). */
export interface ConversationsSummary {
  unreadConversations: number;
  unreadMessages: number;
}

export interface CountByCode {
  code: string;
  count: number;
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
  quip: PairQuip | null;
  second: PairMember;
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

/** A download, not a screen contract: each section is documented in its `privacy_facts`. */
export interface DataExport {
  formatVersion?: 'export-1';
  generatedAt: string;
  sections: {
    [key: string]: {
      [key: string]: unknown;
    };
  };
}

export interface DataExportRequest {
  password?: string | null;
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

/** Exactly one of `email` or `phone` (with `region` for national numbers). */
export interface DeletionCodeRequest {
  email?: string | null;
  phone?: string | null;
  region?: string | null;
}

export interface DeletionConfirmRequest {
  code: string;
  confirm: true;
  email?: string | null;
  phone?: string | null;
  region?: string | null;
}

export interface DeletionResult {
  receiptToken: string;
  status: DeletionStatus;
}

export type DeletionStatus = 'completed' | 'storage_pending';

export interface DeletionStatusRequest {
  receiptToken: string;
}

export interface DeletionStatusResult {
  deletedAt: string;
  status: DeletionStatus;
}

export interface DeviceList {
  items: DeviceView[];
  pushAvailable: boolean;
}

export type DevicePlatform = 'ios' | 'android';

export interface DeviceRegistrationIn {
  appVersion?: string | null;
  label?: string | null;
  permission: PushPermission;
  platform: DevicePlatform;
  provider?: PushProviderName;
  token: string;
}

export type DeviceStatus = 'active' | 'signed_out' | 'invalid' | 'replaced' | 'stale';

export interface DeviceUpdateIn {
  permission?: PushPermission | null;
  pushEnabled?: boolean | null;
  token?: string | null;
}

export interface DeviceView {
  createdAt: string;
  current: boolean;
  id: string;
  label: string | null;
  lastSeenAt: string;
  permission: PushPermission;
  platform: DevicePlatform;
  pushEnabled: boolean;
  status: DeviceStatus;
}

export interface DiscoverPage {
  available: boolean;
  generatedAt: string | null;
  nextRefreshAt: string | null;
  sections: DiscoverSection[];
}

export interface DiscoverSection {
  id: SpotlightSection;
  items: SpotlightCupid[];
}

export interface DocumentAcceptance {
  kind: ConsentKind;
  version: string;
}

export interface EarnedBadge {
  earnedAt: string;
  id: string;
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

export type EvidenceKind =
  'profile_snapshot' | 'photo_reference' | 'interaction_reference' | 'message_snapshot';

export interface EvidenceOut {
  capturedAt: string;
  caseId: string;
  content: {
    [key: string]: unknown;
  };
  hasPhoto: boolean;
  id: string;
  kind: EvidenceKind;
  sensitive: boolean;
}

export interface EvidenceSummaryOut {
  capturedAt: string;
  id: string;
  kind: EvidenceKind;
  purged: boolean;
  sensitive: boolean;
  withheld: boolean;
}

/** Voluntary, private answer of one member of a match about the recommendation. */
export type Feedback = 'positive' | 'negative';

export interface FieldError {
  code: ValidationCode;
  field: string;
}

export interface FieldNoticeOut {
  createdAt: string;
  field: string;
}

/** Private and sensitive: never part of the public profile. */
export type Gender = 'woman' | 'man' | 'nonbinary' | 'another';

export interface GenderOption {
  id: Gender;
  label: string;
}

/** Flat catalog `interests-2`; declaration order is the presentation order. */
export type InterestId =
  | 'sport'
  | 'music'
  | 'travel'
  | 'food'
  | 'film_series'
  | 'nature'
  | 'technology'
  | 'art_culture'
  | 'reading'
  | 'plans';

export interface InterestOption {
  id: InterestId;
  label: string;
}

export interface LastMessage {
  createdAt: string;
  preview: string;
  sentByMe: boolean;
  seq: number;
}

export interface LegalDocument {
  kind: ConsentKind;
  provisional: boolean;
  required: boolean;
  summary: string;
  title: string;
  url?: string | null;
  version: string;
}

export interface LegalDocuments {
  documents: LegalDocument[];
}

export interface LevelChange {
  at: string;
  fromLevel: LevelId | null;
  toLevel: LevelId;
}

/** Cupid levels (`rep-1`). The integer is the rank; the app maps it to its name. */
export type LevelId = 1 | 2 | 3 | 4 | 5 | 6;

export interface LevelProgress {
  fraction: number;
  nextLevel: LevelId | null;
  requirements: LevelRequirement[];
}

/** One requirement of the NEXT level. `current`/`target` are null for `quality` and `conversations`, which are only ever reported as met or not. */
export interface LevelRequirement {
  current?: number | null;
  id: Requirement;
  met: boolean;
  target?: number | null;
}

export interface LinkedIdentity {
  emailHint: string | null;
  linkedAt: string;
  provider: AuthProvider;
}

/** Phase 14B: the verified number, masked for display (`+34 ••• ••• 678`). */
export interface LinkedPhone {
  hint: string;
  linkedAt: string;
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

export interface MarkReadRequest {
  upToSeq: number;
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

export type MatchStatus = 'active' | 'ended' | 'restricted' | 'unavailable';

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

export interface MeasureOut {
  appeal?: AppealSummary | null;
  appealable: boolean;
  endsAt?: string | null;
  id: string;
  kind: ActionKind;
  notice: string;
  reason: ReportCategory;
  startsAt: string;
  status: 'active' | 'completed' | 'expired' | 'revoked';
}

export interface MeasuresOut {
  hiddenPhotos: PhotoNoticeOut[];
  items: MeasureOut[];
  removedFields: FieldNoticeOut[];
}

export type MediaKind = 'recommendations' | 'matches';

export type MediaSide = 'other' | 'low' | 'high';

/** Relative signed URLs (valid until `mediaExpiresAt`). */
export interface MediaUrls {
  full: string;
  thumb: string;
}

/** Motivation copy chosen by the backend; the app owns the text. Never «recommend more». */
export type MessageKey =
  'getting_started' | 'connections_growing' | 'near_badge' | 'keep_quality' | 'paused';

/** `items` by ascending `seq`. `hasMore`: older messages exist (no cursor / `before`) or newer ones exist (`after`). */
export interface MessagePage {
  hasMore: boolean;
  items: ChatMessage[];
}

export interface MessageReceipt {
  message: ChatMessage;
  replayed: boolean;
}

export interface MfaCodeIn {
  code: string;
}

export interface MfaStatusOut {
  active: boolean;
  elevated: boolean;
  elevatedUntil?: string | null;
  enrolled: boolean;
}

export interface ModerationProblem {
  code?: string | null;
  detail: string;
  instance: string;
  requestId?: string | null;
  status: number;
  title: string;
  type: string;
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
  roles: Roles;
  updatedAt: string | null;
  version: number;
}

export interface MyReputation {
  badgesEarned: number;
  badgesTotal: number;
  catalogVersion: string;
  computedAt: string | null;
  level: LevelId;
  levelSince: string | null;
  message: MessageKey;
  paused: boolean;
  policyVersion: string;
  progress: LevelProgress;
  ranking: RankingStatus;
  recentBadges: EarnedBadge[];
  stats: OwnReputationStats;
  tier: Tier;
  trend: Trend | null;
}

export interface NoteIn {
  body: string;
}

export interface NoteOut {
  author?: string | null;
  body: string;
  createdAt: string;
  id: string;
}

export type NotificationCategory =
  'recommendations' | 'matches' | 'messages' | 'cupid' | 'achievements' | 'rewards' | 'account';

export type NotificationErrorCode =
  | 'notification_not_found'
  | 'device_not_found'
  | 'invalid_token'
  | 'invalid_time_zone'
  | 'invalid_cursor'
  | 'version_conflict'
  | 'rate_limited';

/** Icon keys; the app maps them to its icon set. */
export type NotificationIcon =
  | 'recommendation'
  | 'connection'
  | 'message'
  | 'cupid'
  | 'level'
  | 'badge'
  | 'ranking'
  | 'reward'
  | 'security'
  | 'notice';

export type NotificationKind =
  | 'recommendation.new'
  | 'match.new'
  | 'chat.message'
  | 'cupid.impact'
  | 'reputation.level_up'
  | 'reputation.badge'
  | 'reputation.ranking_top'
  | 'reward.unlocked'
  | 'reward.expiring'
  | 'reward.revoked'
  | 'account.new_login'
  | 'account.password_changed'
  | 'account.sessions_revoked'
  | 'account.session_protected'
  | 'moderation.notice'
  | 'moderation.appeal_resolved';

export interface NotificationOpsStats {
  activeDevices: number;
  catalogVersion: string;
  deliveriesByStatus: CountByCode[];
  eventsByStatus: CountByCode[];
  failuresLastDay: CountByCode[];
  generatedAt: string;
  oldestPendingEventSeconds: number | null;
  policyVersion: string;
  provider: string;
}

export interface NotificationPage {
  items: NotificationView[];
  nextCursor: string | null;
  unreadCapped: boolean;
  unreadCount: number;
}

export interface NotificationPreferences {
  categories: CategoryPreference[];
  pausedUntil: string | null;
  policyVersion: string;
  pushMode: PushMode;
  quietHours: QuietHoursView;
  securityEmailsAlways?: boolean;
  version: number;
}

export interface NotificationPreferencesIn {
  categories?: CategoryPreferenceIn[] | null;
  expectedVersion: number;
  pushMode?: PushMode | null;
  quietHours?: QuietHoursView | null;
}

export type NotificationPriority = 'critical' | 'high' | 'normal' | 'low';

export interface NotificationProblem {
  code?: NotificationErrorCode | null;
  detail?: string | null;
  instance?: string | null;
  retryAfterSeconds?: number | null;
  status: number;
  title: string;
  type?: string;
}

export interface NotificationTarget {
  kind: NotificationTargetKind;
  ref?: string | null;
}

/** Internal destinations. The client maps each kind to ONE route of its own and validates the ref (uuid or catalog id); the server never returns paths or URLs. */
export type NotificationTargetKind =
  | 'none'
  | 'for_you'
  | 'connection'
  | 'conversation'
  | 'cupid_activity'
  | 'reputation'
  | 'badges'
  | 'ranking'
  | 'rewards'
  | 'reward'
  | 'account_sessions'
  | 'account_security'
  | 'safety_measures';

export interface NotificationView {
  body: string;
  category: NotificationCategory;
  createdAt: string;
  expired: boolean;
  groupCount: number;
  icon: NotificationIcon;
  id: string;
  kind: NotificationKind;
  priority: NotificationPriority;
  readAt: string | null;
  target: NotificationTarget;
  targetAvailable: boolean;
  title: string;
  updatedAt: string;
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

/** The caller's own, visible aggregates (same notions as «Mi impacto»). */
export interface OwnReputationStats {
  connections: number;
  months: number;
  recommendations: number;
}

/** Public profile of one person of the pair (no surname, no distance, no identifiers). */
export interface PairMember {
  age: number;
  bio: string;
  city: string | null;
  firstName: string;
  interests: InterestId[];
  occupation: string | null;
  photos: AssignmentPhoto[];
  slot: PairSlot;
}

/** A light-hearted line about the pair (never a promise, score or private datum). */
export interface PairQuip {
  retryAfterSeconds: number | null;
  source: QuipSource;
  text: string;
}

export type PairSlot = 'first' | 'second';

export interface PauseIn {
  hours: 0 | 1 | 8 | 24;
}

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
  occupation: string | null;
  photos: ConnectionPhoto[];
}

/** `phone` as typed (national or with `+prefix`); `region` = country picked (e.g. `ES`). */
export interface PhoneCodeRequest {
  phone: string;
  region?: string | null;
}

/** Phase 14B: identical answer whether or not the number has an account. */
export interface PhoneCodeSent {
  expiresInSeconds: number;
  resendAfterSeconds: number;
  status?: 'sent';
}

export interface PhoneLinkRequest {
  code: string;
  phone: string;
  region?: string | null;
}

export interface PhoneVerifyRequest {
  acceptedDocuments?: DocumentAcceptance[];
  code: string;
  phone: string;
  region?: string | null;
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

export type PhotoModerationStatus =
  'not_reviewed' | 'approved' | 'rejected' | 'restricted' | 'removed' | 'needs_review';

export interface PhotoNoticeOut {
  photoId: string;
  state: 'rejected' | 'restricted' | 'removed' | 'needs_review';
}

export interface PhotoOrder {
  photoIds: string[];
}

export type PhotoProcessingStatus = 'pending_upload' | 'processing' | 'ready' | 'failed';

export interface PhotoReviewIn {
  status: 'approved' | 'rejected' | 'needs_review';
}

export interface PhotoReviewItem {
  createdAt: string;
  photoId: string;
  position?: number | null;
  withheld?: boolean;
}

export interface PhotoReviewOut {
  photoId: string;
  status: 'approved' | 'rejected' | 'needs_review';
}

export interface PhotoReviewPage {
  items: PhotoReviewItem[];
  nextCursor?: string | null;
}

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
  interests: InterestOption[];
  limits: ProfileLimits;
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
}

export type ProfileStatus = 'not_started' | 'incomplete' | 'complete';

/** Sections present replace the stored ones. `expectedVersion`: optimistic concurrency. */
export interface ProfileUpdate {
  about?: AboutInput | null;
  basics?: BasicsInput | null;
  expectedVersion?: number | null;
}

/** Phase 15: public contact channels; null while the owner has not configured them. */
export interface PublicContacts {
  childSafetyEmail: string | null;
  privacyEmail: string | null;
  safetyEmail: string | null;
  supportUrl: string | null;
}

/** Public card of a Cupid who chose to be public (ranking and/or «Descubrir Cupidos»). */
export interface PublicCupidReputation {
  badges: EarnedBadge[];
  firstName: string;
  handle: string;
  isMe: boolean;
  level: LevelId;
  position?: number | null;
  recognitions?: Benefit[];
  spotlight?: SpotlightSection | null;
  tier: Tier;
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
  occupation: string | null;
  photos: PublicPhoto[];
}

/** The only thing the Cupid learns about a revocation (no security detail). */
export type PublicRevokeReason = 'integrity_review' | 'technical_error';

export type PushMode = 'detailed' | 'generic' | 'off';

/** What the operating system reported last (the server never assumes it is still granted). */
export type PushPermission = 'granted' | 'provisional' | 'denied' | 'undetermined';

export type PushProviderName = 'expo';

export interface QuietHoursView {
  enabled: boolean;
  end: string;
  start: string;
  timeZone: string;
}

export type QuipSource = 'generated' | 'fallback';

export interface RankingEntry {
  featuredBadges: string[];
  firstName: string;
  handle: string;
  isMe: boolean;
  isNew: boolean;
  level: LevelId;
  position: number;
  positionDelta: number | null;
  tier: Tier;
}

export interface RankingMe {
  handle: string;
  position: number;
}

export interface RankingPage {
  available: boolean;
  generatedAt: string | null;
  items: RankingEntry[];
  me: RankingMe | null;
  nextCursor: string | null;
  total: number;
}

export interface RankingParticipationIn {
  participate: boolean;
}

export interface RankingStatus {
  available: boolean;
  eligible: boolean;
  missing: ('level' | 'results' | 'paused' | 'review')[];
  participating: boolean;
  position?: number | null;
  positionDelta?: number | null;
}

export interface ReadAllIn {
  upTo?: string | null;
}

export interface ReadAllOut {
  unreadCapped: boolean;
  unreadCount: number;
  updated: number;
}

export interface ReadState {
  myReadSeq: number;
  unreadCount: number;
}

export interface ReadinessChecks {
  database: 'ok' | 'unavailable';
}

export interface ReadinessResponse {
  checks: ReadinessChecks;
  jobs: {
    [key: string]: 'ok' | 'stale' | 'failing';
  };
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
  'ready' | 'not_seeking' | 'consent_required' | 'profile_incomplete' | 'restricted';

/** `items`: undecided recommendations, best first (at most `limit`). `reviewed`: the caller's decided recommendations whose opportunity is still open (interest waiting / recoverable). */
export interface RecommendationFeed {
  eligibility: RecommendationEligibility;
  hasMore: boolean;
  items: Recommendation[];
  pendingCelebrations: number;
  reviewed: Recommendation[];
}

export interface RecommendationFeedbackIn {
  value: Feedback;
}

/** The caller's own private answer about the recommendation behind one of their connections. */
export interface RecommendationFeedbackView {
  updatedAt: string | null;
  value: Feedback | null;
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

export interface RemovePasswordRequest {
  currentPassword: string;
}

export type ReportCategory =
  | 'fake_profile'
  | 'underage'
  | 'harassment'
  | 'threats'
  | 'hate'
  | 'inappropriate_photos'
  | 'sexual_content'
  | 'unauthorized_photos'
  | 'scam'
  | 'spam'
  | 'abusive_behaviour'
  | 'safety_risk'
  | 'other'
  | 'impersonation'
  | 'extortion'
  | 'non_consensual_intimate'
  | 'child_sexual_exploitation';

export interface ReportIn {
  category: ReportCategory;
  description?: string | null;
  operationId: string;
  target: ReportTargetIn;
}

export interface ReportOut {
  category: ReportCategory;
  createdAt: string;
  id: string;
  status: 'received' | 'in_review' | 'closed';
  targetKind: TargetKind;
}

export interface ReportPage {
  items: ReportOut[];
  nextCursor?: string | null;
}

export interface ReportReceiptOut {
  createdAt: string;
  id: string;
  status: 'received' | 'in_review' | 'closed';
}

export interface ReportTargetIn {
  id: string;
  kind: TargetKind;
  position?: number | null;
  side?: 'a' | 'b' | null;
  via?: TargetKind | null;
}

export type ReputationErrorCode =
  | 'cupid_role_required'
  | 'cupid_not_found'
  | 'match_not_found'
  | 'match_unavailable'
  | 'invalid_cursor'
  | 'rate_limited'
  | 'reward_not_found';

export interface ReputationHistory {
  levelChanges: LevelChange[];
  points: ReputationHistoryPoint[];
}

export interface ReputationHistoryPoint {
  level: LevelId;
  month: string;
  tier: Tier;
}

/** RFC 9457 problem of the reputation routes. */
export interface ReputationProblem {
  code?: ReputationErrorCode | null;
  detail: string;
  instance: string;
  requestId: string | null;
  retryAfterSeconds?: number | null;
  status: number;
  title: string;
  type: string;
}

/** Requirements of levels. `QUALITY` and `CONVERSATIONS` are only ever shown as met/unmet. */
export type Requirement =
  'recommendations' | 'connections' | 'months' | 'quality' | 'conversations';

export type RequirementId =
  | 'first_name'
  | 'birth_date'
  | 'city'
  | 'gender'
  | 'photo'
  | 'preference_genders'
  | 'bio'
  | 'occupation'
  | 'interests'
  | 'more_photos';

export type RequirementKind = 'min_level' | 'max_level' | 'badge';

export interface ResetPasswordRequest {
  code: string;
  email: string;
  newPassword: string;
}

export interface ResolveAppealIn {
  note?: string | null;
  outcome: 'upheld' | 'rejected';
}

export interface RevokeIn {
  reason: string;
}

export type RewardCategory = 'recognition' | 'visibility' | 'milestone';

export interface RewardDetail {
  grants: RewardGrantView[];
  reward: RewardView;
}

/** One grant of a reward to the caller (rows of the history). `id` is the grant's own id. */
export interface RewardGrantView {
  endsAt: string | null;
  id: string;
  occurrence: string;
  revokeReason: PublicRevokeReason | null;
  revokedAt: string | null;
  rewardId: string;
  seen: boolean;
  startsAt: string | null;
  state: RewardState;
  unlockedAt: string;
}

export interface RewardHistoryPage {
  items: RewardGrantView[];
  nextCursor: string | null;
}

export type RewardKind = 'permanent' | 'conditional' | 'temporary';

/** One unlock condition, in terms the Cupid already sees (level, badges). Never a score. */
export interface RewardRequirementView {
  badge?: string | null;
  kind: RequirementKind;
  level?: LevelId | null;
  met: boolean;
}

/** Lifecycle as seen by the Cupid (computed on read; only the grant row is stored). */
export type RewardState =
  'locked' | 'available' | 'unlocked' | 'active' | 'inactive' | 'paused' | 'expired' | 'revoked';

export interface RewardView {
  benefit: Benefit;
  benefitText: string;
  category: RewardCategory;
  current: RewardGrantView | null;
  description: string;
  durationDays: number | null;
  howTo: string;
  icon: string;
  id: string;
  kind: RewardKind;
  name: string;
  public: boolean;
  repeatable: boolean;
  requirements: RewardRequirementView[];
  stackable?: false;
  state: RewardState;
  timesUnlocked: number;
}

export interface RewardsOverview {
  activeCount: number;
  catalogVersion: string;
  celebrate: RewardGrantView[];
  items: RewardView[];
  level: LevelId;
  nextReward: string | null;
  onHold: boolean;
  paused: boolean;
  policyVersion: string;
  spotlight: SpotlightStatus;
  unlockedCount: number;
}

export interface RewardsSeenIn {
  grantIds: string[];
}

export interface RewardsSeenOut {
  acknowledged: number;
}

export interface Roles {
  cupid: boolean;
  seeking: boolean;
}

export interface RolesUpdate {
  cupid: boolean;
  seeking: boolean;
}

export interface SafetyCenter {
  draft: boolean;
  draftNotice: string;
  emergencyNotice: string;
  helpLines: CenterHelpLine[];
  norms: CenterNorm[];
  tips: CenterNorm[];
  version: string;
}

export type SafetyErrorCode =
  | 'target_not_found'
  | 'block_not_found'
  | 'cannot_block_self'
  | 'account_suspended'
  | 'capability_restricted'
  | 'rate_limited';

/** RFC 9457 problem of the safety routes. */
export interface SafetyProblem {
  code?: SafetyErrorCode | null;
  detail: string;
  instance: string;
  requestId: string | null;
  retryAfterSeconds?: number | null;
  status: number;
  title: string;
  type: string;
}

/** The caller's OWN state (never anybody else's). */
export interface SafetyStatus {
  policyVersion: string;
  restricted: Capability[];
  suspended: boolean;
}

export interface SearchPreferencesInput {
  ageMax: number;
  ageMin: number;
  anyGender?: boolean;
  expectedVersion?: number | null;
  genders: string[];
  maxDistanceKm: number;
}

/** `clientMessageId` is generated by the client ONCE per message and repeated on retries. */
export interface SendMessageRequest {
  body: string;
  clientMessageId: string;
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

export interface SetPasswordRequest {
  newPassword: string;
}

export interface SignInMethods {
  identities: LinkedIdentity[];
  password: boolean;
  phone?: LinkedPhone | null;
}

export interface SpotlightCupid {
  featuredBadges: string[];
  firstName: string;
  handle: string;
  level: LevelId;
  recognitions: Benefit[];
  tier: Tier;
}

export interface SpotlightParticipationIn {
  participate: boolean;
}

export type SpotlightSection = 'featured' | 'rising';

export interface SpotlightStatus {
  eligibleSections: SpotlightSection[];
  featuredNow: SpotlightSection | null;
  missing: ('reward' | 'participation' | 'paused' | 'review' | 'profile')[];
  participating: boolean;
}

export interface StatsOut {
  accountsWithRepeatMeasures: number;
  activeRestrictions: number;
  appeals: number;
  appealsUpheld: number;
  casesOpen: number;
  casesResolved: number;
  confirmedInfractions: number;
  includeSynthetic: boolean;
  measuresApplicationsTotal: number;
  measuresApplied: {
    [key: string]: number;
  };
  measuresRevoked: number;
  photosRemoved: number;
  reportsByCategory: {
    [key: string]: number;
  };
  reportsReceived: number;
  secondsToFirstReviewAvg?: number | null;
  secondsToResolutionAvg?: number | null;
  windowDays: number;
}

export interface StoredSearchPreferences {
  ageMax: number;
  ageMin: number;
  anyGender: boolean;
  genders: Gender[];
  maxDistanceKm: number;
  version: number;
}

/** What a block or a report points at. The client never sends another person's account id. */
export type TargetKind =
  | 'assignment_member'
  | 'recommendation'
  | 'match'
  | 'photo'
  | 'profile'
  | 'message'
  | 'conversation';

/** A handle the caller legitimately holds (never another person's account id). */
export interface TargetRefIn {
  id: string;
  kind: TargetKind;
  position?: number | null;
  side?: string | null;
  via?: TargetKind | null;
}

/** Public, coarse reputation indicator (never the internal number). */
export type Tier = 'building' | 'good' | 'high' | 'very_high' | 'excellent';

export interface TransitionIn {
  expectedVersion: number;
  reason?: string | null;
  resolutionJustification?: string | null;
  to: CaseStatus;
}

export type Trend = 'rising' | 'steady' | 'falling';

export interface UnreadCount {
  unreadCapped: boolean;
  unreadCount: number;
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

export type WizardStep = 'basics' | 'photos' | 'about' | 'preferences' | 'preview';
