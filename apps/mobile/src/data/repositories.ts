import type {
  AppealOut,
  BlockOut,
  BlockPage,
  CategoryOut,
  DeviceList,
  DeviceRegistrationIn,
  DeviceUpdateIn,
  DeviceView,
  MeasuresOut,
  NotificationPage,
  NotificationPreferences,
  NotificationPreferencesIn,
  NotificationView,
  ReadAllOut,
  ReportPage,
  ReportReceiptOut,
  SafetyCenter,
  SafetyStatus,
  UnreadCount,
} from '@/contracts/api.generated';
import type {
  BadgeCatalog,
  Feedback,
  MyReputation,
  PublicCupidReputation,
  RankingPage,
  RankingStatus,
  RecommendationFeedbackView,
  ReputationHistory,
} from '@/domain/reputation';
import type {
  DiscoverPage,
  RewardDetail,
  RewardHistoryPage,
  RewardsOverview,
  RewardsSeenOut,
  SpotlightStatus,
} from '@/domain/rewards';
import type { ChatRealtime } from './realtime/chatRealtime';
import type {
  AssignedPair,
  ConversationDetail,
  ConversationPage,
  ConversationsSummary,
  MessagePage,
  MessageQuery,
  MessageReceipt,
  ReadState,
  AssignmentBatch,
  ConnectionDetail,
  ConnectionPage,
  ConnectionReceipt,
  CupidActivity,
  CupidImpact,
  DecisionKind,
  RecommendationList,
  RevertKind,
  EvaluationDecision,
  EvaluationHistoryPage,
  EvaluationReceipt,
  CandidatePair,
  EvaluationInput,
  LocalityOption,
  MyPhoto,
  MyProfile,
  MyProfileInput,
  Page,
  PairQuip,
  ProfileCatalog,
  PhotoCrop,
  PhotoUploadInput,
  PhotoUploadOptions,
  ProfileDraft,
  Recommendation,
  ReportCategory,
  RoleFlags,
  SafetyTargetRef,
  SearchPreferences,
  UserSummary,
  WriteOptions,
} from '@/domain';

export interface CupidRepository {
  getPairs(cursor?: string | null): Promise<Page<CandidatePair>>;
  /** Idempotente por pairId: una nueva valoración sustituye a la anterior. */
  submitEvaluation(input: EvaluationInput): Promise<{ accepted: boolean }>;
}

/**
 * Parejas asignadas a la persona como Cupido y sus evaluaciones (Fases 5-6, solo fuente `api`).
 * `dispose` (en el repositorio de cuentas) cancela lo que esté en vuelo.
 */
export interface CupidAssignmentsRepository {
  /** Asignaciones abiertas (sin efectos). */
  listAssignments(): Promise<AssignmentBatch>;
  /** Repone hasta `want` abiertas (idempotente: nunca más que el tope del servidor). */
  requestAssignments(want: number): Promise<AssignmentBatch>;
  getAssignment(id: string): Promise<AssignedPair>;
  /** Frase divertida de la pareja asignada (generada o de respaldo); nunca un juicio. */
  getQuip(assignmentId: string): Promise<PairQuip>;
  /** Confirma que la pareja se mostró de verdad (idempotente en el servidor). */
  confirmView(id: string): Promise<AssignedPair>;
  /**
   * Registra la decisión (Fase 6). `operationId` lo genera el cliente UNA vez por decisión y se repite
   * en cada reintento (idempotencia). El recibo trae los contadores del servidor.
   */
  evaluate(
    assignmentId: string,
    decision: EvaluationDecision,
    operationId: string,
  ): Promise<EvaluationReceipt>;
  /** Consulta el resultado de una operación anterior (tras un corte de red). */
  getOperation(operationId: string): Promise<EvaluationReceipt>;
  /** Actividad propia como Cupido (siempre del servidor). */
  getActivity(): Promise<CupidActivity>;
  /** Historial propio, solo decisión y fecha (nunca perfiles ni fotos). */
  listHistory(cursor?: string | null): Promise<EvaluationHistoryPage>;
}

/**
 * «Para ti» real, decisiones y conexiones (Fase 7, solo fuente `api`). Cada escritura lleva un
 * `operationId` que el cliente genera UNA vez y repite en los reintentos. Nunca recurre al mock;
 * tras `dispose` no sale ni resuelve ninguna petición.
 */
export interface ConnectionsRepository {
  getFeed(limit?: number): Promise<RecommendationList>;
  /** Marca la recomendación como vista (solo métricas; idempotente). */
  confirmView(recommendationId: string): Promise<void>;
  decide(
    recommendationId: string,
    decision: DecisionKind,
    operationId: string,
  ): Promise<ConnectionReceipt>;
  revert(
    recommendationId: string,
    kind: RevertKind,
    operationId: string,
  ): Promise<ConnectionReceipt>;
  /** Resultado de una operación anterior (tras perder la respuesta). */
  getOperation(operationId: string): Promise<ConnectionReceipt>;
  listConnections(cursor?: string | null): Promise<ConnectionPage>;
  getConnection(id: string): Promise<ConnectionDetail>;
  /** Registra que esta persona vio la celebración (204, idempotente). */
  markCelebrated(id: string): Promise<void>;
  endConnection(id: string, operationId: string): Promise<ConnectionReceipt>;
  /** Impacto propio como Cupido (solo cifras agregadas). */
  getImpact(): Promise<CupidImpact>;
}

/**
 * Seguridad, bloqueos, denuncias y medidas propias (Fase 8). Fuente `api` (servidor, cuentas) o
 * `mock` (demo: acciones locales, nunca llaman a la API ni afectan a cuentas reales). Cada escritura
 * lleva un `operationId` que el cliente genera UNA vez por acción y repite en los reintentos.
 * Nada de lo que devuelve revela qué hizo o qué sabe la otra persona.
 */
export interface SafetyRepository {
  readonly source: 'mock' | 'api';
  getStatus(): Promise<SafetyStatus>;
  getCenter(): Promise<SafetyCenter>;
  listBlocks(cursor?: string | null): Promise<BlockPage>;
  /** `name` solo lo usa la demo (para listar el bloqueo local); la API lo ignora. */
  block(target: SafetyTargetRef, operationId: string, name?: string): Promise<BlockOut>;
  unblock(blockId: string): Promise<void>;
  getCategories(): Promise<CategoryOut[]>;
  report(input: {
    target: SafetyTargetRef;
    category: ReportCategory;
    description: string | null;
    operationId: string;
  }): Promise<ReportReceiptOut>;
  listReports(cursor?: string | null): Promise<ReportPage>;
  getMeasures(): Promise<MeasuresOut>;
  appeal(measureId: string, statement: string | null, operationId: string): Promise<AppealOut>;
}

/**
 * Chat privado entre matches (Fase 9, solo fuente `api`). La autorización es siempre del servidor.
 * `clientMessageId` lo genera el cliente UNA vez por mensaje y se repite en los reintentos
 * (idempotencia). Nunca recurre al mock; tras `dispose` ninguna petición sale y el socket se cierra.
 */
export interface ChatRepository {
  listConversations(cursor?: string | null): Promise<ConversationPage>;
  /** Contadores para la insignia de «Mensajes». */
  getSummary(): Promise<ConversationsSummary>;
  getConversation(id: string): Promise<ConversationDetail>;
  listMessages(id: string, query?: MessageQuery): Promise<MessagePage>;
  sendMessage(id: string, clientMessageId: string, body: string): Promise<MessageReceipt>;
  /** Monótono e idempotente en el servidor. */
  markRead(id: string, upToSeq: number): Promise<ReadState>;
  readonly realtime: ChatRealtime;
}

/**
 * Reputación, insignias y clasificación de Cupidos, y valoración privada de una recomendación
 * (Fase 10, solo fuente `api`: la demo no tiene resultados reales y no los inventa).
 */
export interface ReputationRepository {
  getReputation(): Promise<MyReputation>;
  getHistory(): Promise<ReputationHistory>;
  setRankingParticipation(participate: boolean): Promise<RankingStatus>;
  getBadges(): Promise<BadgeCatalog>;
  getRanking(cursor?: string | null): Promise<RankingPage>;
  getCupid(handle: string): Promise<PublicCupidReputation>;
  getFeedback(matchId: string): Promise<RecommendationFeedbackView>;
  sendFeedback(matchId: string, value: Feedback): Promise<RecommendationFeedbackView>;
}

/**
 * Recompensas de Cupido y «Descubrir Cupidos» (Fase 11, solo fuente `api`). El servidor concede,
 * calcula estados y decide quién aparece; el cliente solo consulta, marca como vistas sus propias
 * celebraciones y activa o desactiva su participación voluntaria.
 */
export interface RewardsRepository {
  getRewards(): Promise<RewardsOverview>;
  getReward(rewardId: string): Promise<RewardDetail>;
  getHistory(cursor?: string | null): Promise<RewardHistoryPage>;
  markSeen(grantIds: string[]): Promise<RewardsSeenOut>;
  setSpotlightParticipation(participate: boolean): Promise<SpotlightStatus>;
  discover(): Promise<DiscoverPage>;
  /** Tarjeta pública por clasificación o por «Descubrir Cupidos» (404 uniforme). */
  getPublicCupid(handle: string): Promise<PublicCupidReputation>;
}

/**
 * Notificaciones (Fase 12, solo fuente `api`). El servidor crea, agrupa y decide el push; el cliente
 * consulta, marca como leídas, cambia preferencias y registra su dispositivo.
 */
export interface NotificationsRepository {
  list(cursor?: string | null): Promise<NotificationPage>;
  unreadCount(): Promise<UnreadCount>;
  get(id: string): Promise<NotificationView>;
  markRead(id: string): Promise<NotificationView>;
  markAllRead(upTo?: string | null): Promise<ReadAllOut>;
  getPreferences(): Promise<NotificationPreferences>;
  updatePreferences(input: NotificationPreferencesIn): Promise<NotificationPreferences>;
  /** 0 reanuda. */
  pause(hours: 0 | 1 | 8 | 24): Promise<NotificationPreferences>;
  listDevices(): Promise<DeviceList>;
  registerDevice(input: DeviceRegistrationIn): Promise<DeviceView>;
  updateDevice(id: string, input: DeviceUpdateIn): Promise<DeviceView>;
  deleteDevice(id: string): Promise<void>;
}

export interface RecommendationRepository {
  list(): Promise<Recommendation[]>;
  /** Decide sobre una propuesta. `pending` la devuelve a «Nuevas» (deshacer la última decisión). */
  respond(id: string, decision: 'accepted' | 'dismissed' | 'pending'): Promise<Recommendation>;
}

export interface ProfileRepository {
  getMe(): Promise<UserSummary>;
}

/**
 * Perfil propio. Fuente `mock` (demo, local por ámbito) o `api` (cuentas, Fase 4: el servidor es la
 * fuente de verdad; nunca se recurre al mock si la API falla). Errores: `ProfileValidationError`
 * (`{ field, code }[]`), conflicto de versión, consentimiento requerido y errores de red/API.
 */
export interface MyProfileRepository {
  /** `mock` = demo local; `api` = servidor (fotos subidas, roles y borrador en el servidor). */
  readonly source: 'mock' | 'api';
  getCatalog(): Promise<ProfileCatalog>;
  /** `null` = aún no creado (en `api`: `profileStatus = not_started`). Incluye las fotos. */
  getMyProfile(): Promise<MyProfile | null>;
  /** Valida con el dominio. En `api` envía solo las secciones (las fotos van por sus operaciones). */
  saveProfile(input: MyProfileInput, options?: WriteOptions): Promise<MyProfile>;
  updatePreferences(preferences: SearchPreferences, options?: WriteOptions): Promise<MyProfile>;
  getDraft(): Promise<ProfileDraft | null>;
  saveDraft(draft: ProfileDraft): Promise<void>;
  discardDraft(): Promise<void>;
  /** Fotos ficticias de prueba (solo mock); la fuente `api` devuelve `[]`. */
  listSamplePhotos(): Promise<MyPhoto[]>;
  /** Municipios por prefijo (api: catálogo del servidor; mock: lista local reducida). */
  searchLocalities(query: string): Promise<LocalityOption[]>;

  // --- Fotos (Fase 4). En `api` cada operación se confirma en el servidor antes de mostrarse;
  // en `mock` son locales (como en la 2E) y se guardan con el perfil o el borrador.
  listPhotos(): Promise<MyPhoto[]>;
  uploadPhoto(input: PhotoUploadInput, options?: PhotoUploadOptions): Promise<MyPhoto>;
  updatePhotoCrop(photoId: string, crop: PhotoCrop): Promise<MyPhoto>;
  /** Permutación exacta de las fotos actuales; la primera es la principal. */
  reorderPhotos(photoIds: string[]): Promise<MyPhoto[]>;
  deletePhoto(photoId: string): Promise<void>;

  /** Roles en el servidor (solo `api`); en demo los gestiona `SessionProvider` en local. */
  roles?: {
    get(): Promise<RoleFlags>;
    set(flags: RoleFlags): Promise<RoleFlags>;
  };
}

export interface Repositories {
  cupid: CupidRepository;
  /** Solo en la fuente `api` (cuentas); en la demo no existe. */
  cupidAssignments?: CupidAssignmentsRepository;
  /** Solo en la fuente `api` (cuentas): «Para ti» real, decisiones y conexiones (Fase 7). */
  connections?: ConnectionsRepository;
  /** Solo en la fuente `api` (cuentas): chat privado entre matches (Fase 9). */
  chat?: ChatRepository;
  /** Solo cuentas (`api`): reputación de Cupido (Fase 10). */
  reputation?: ReputationRepository;
  /** Solo cuentas (`api`): recompensas y «Descubrir Cupidos» (Fase 11). */
  rewards?: RewardsRepository;
  /** Solo cuentas (`api`): centro de notificaciones, preferencias y dispositivos (Fase 12). */
  notifications?: NotificationsRepository;
  recommendations: RecommendationRepository;
  profile: ProfileRepository;
  me: MyProfileRepository;
  /** Seguridad (Fase 8): `api` en cuentas, local en la demo. */
  safety: SafetyRepository;
  /** Solo en la fuente mock: restablece el estado de la demo. */
  demo?: { reset(): Promise<void> };
}
