import type {
  AssignedPair,
  AssignmentBatch,
  CandidatePair,
  EvaluationInput,
  LocalityOption,
  MyPhoto,
  MyProfile,
  MyProfileInput,
  Page,
  ProfileCatalog,
  PhotoCrop,
  PhotoUploadInput,
  PhotoUploadOptions,
  ProfileDraft,
  Recommendation,
  RoleFlags,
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
 * Parejas asignadas a la persona como Cupido (Fase 5, solo fuente `api`). NO registra votos: la
 * valoración llega en la Fase 6. `dispose` (en el repositorio de cuentas) cancela lo que esté en vuelo.
 */
export interface CupidAssignmentsRepository {
  /** Asignaciones abiertas (sin efectos). */
  listAssignments(): Promise<AssignmentBatch>;
  /** Repone hasta `want` abiertas (idempotente: nunca más que el tope del servidor). */
  requestAssignments(want: number): Promise<AssignmentBatch>;
  getAssignment(id: string): Promise<AssignedPair>;
  /** Confirma que la pareja se mostró de verdad (idempotente en el servidor). */
  confirmView(id: string): Promise<AssignedPair>;
  /** Solo prueba (si `previewNavigation`): cierra la asignación sin votar y sin contar. */
  previewSkip(id: string): Promise<void>;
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
  recommendations: RecommendationRepository;
  profile: ProfileRepository;
  me: MyProfileRepository;
  /** Solo en la fuente mock: restablece el estado de la demo. */
  demo?: { reset(): Promise<void> };
}
