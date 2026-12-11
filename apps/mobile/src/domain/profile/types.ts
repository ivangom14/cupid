import type {
  Eligibility,
  EligibilityBlocker,
  FieldError,
  LocalityOption,
  Gender,
  InterestCategoryId,
  InterestId,
  LifestyleCategoryId,
  LifestyleId,
  PhotoCrop,
  PhotoMimeType,
  PhotoModerationStatus,
  PhotoProcessingStatus,
  ProfileCatalog,
  ProfileCompleteness,
  ProfileErrorCode,
  ProfileLimits,
  ProfileStatus,
  PromptId,
  RequirementId,
  StoredSearchPreferences,
  TraitId,
  ValidationCode,
} from '@/contracts/api.generated';

/** Preferencias sin la versión del servidor (el servidor solo publica `StoredSearchPreferences`). */
export type SearchPreferences = Omit<StoredSearchPreferences, 'version'>;

// Alias de los tipos generados (fuente: apps/api). Nunca se redefinen a mano.
export type {
  Eligibility,
  EligibilityBlocker,
  FieldError,
  LocalityOption,
  Gender,
  InterestCategoryId,
  InterestId,
  LifestyleCategoryId,
  LifestyleId,
  PhotoCrop,
  PhotoMimeType,
  PhotoModerationStatus,
  PhotoProcessingStatus,
  ProfileCatalog,
  ProfileCompleteness,
  ProfileErrorCode,
  ProfileLimits,
  ProfileStatus,
  PromptId,
  RequirementId,
  TraitId,
  ValidationCode,
};

/** Fecha en texto, tal como se escribe en el formulario. */
export interface BirthDateParts {
  day: string;
  month: string;
  year: string;
}

/**
 * Origen de una foto del perfil propio. `sample`/`device`: solo demo (local). `remote`: foto del
 * servidor (Fase 4): `url` es la variante completa firmada y temporal (nunca se persiste en local).
 */
export type MyPhotoRef =
  | { kind: 'sample'; key: string }
  | { kind: 'device'; uri: string }
  | { kind: 'remote'; url: string; thumbUrl?: string; urlsExpireAt?: string };

export interface MyPhoto {
  id: string;
  ref: MyPhotoRef;
  /** Resuelta por el repositorio a partir de `ref`; nunca se persiste. */
  source: { uri: string } | number;
  width: number;
  height: number;
  mimeType: PhotoMimeType;
  byteSize: number | null;
  processingStatus: PhotoProcessingStatus;
  moderationStatus: PhotoModerationStatus;
  focus?: { x: number; y: number };
  /**
   * Encuadre 4:5 guardado como metadato (rectángulo normalizado sobre la imagen ORIGINAL, que no
   * se recorta). Sin él, el encuadre por defecto sale de `focus` o del centro (`defaultCrop`).
   */
  crop?: PhotoCrop;
}

export interface MyBasics {
  firstName: string;
  /**
   * Fecha ISO `YYYY-MM-DD`. PRIVADA: nunca se muestra, solo la edad declarada. En cuentas (Fase 4)
   * sale de la cuenta y es de solo lectura; el servidor no la acepta en el perfil.
   */
  birthDate: string;
  /** Nombre visible del municipio (p. ej. «Madrid»). */
  city: string | null;
  /** Id estable del municipio (código INE) del catálogo de localidades; `null` sin elegir. */
  cityId: string | null;
  /** PRIVADO y sensible. */
  gender: Gender | null;
}

export interface MyAbout {
  bio: string;
  occupation: string | null;
  interests: InterestId[];
  lifestyle: LifestyleId[];
  traits: TraitId[];
}

export interface MyPrompt {
  questionId: PromptId;
  answer: string;
}

/**
 * Perfil propio. Demo: roles en la sesión y completitud calculada en el dominio. Cuentas (Fase 4):
 * todo sale del servidor, incluidos versión, estado y elegibilidad (el cliente nunca los decide).
 */
export interface MyProfile {
  basics: MyBasics;
  about: MyAbout;
  prompts: MyPrompt[];
  photos: MyPhoto[];
  /** PRIVADAS. */
  preferences: SearchPreferences | null;
  updatedAt: string;
  /** Versión del perfil (control optimista). Solo en cuentas. */
  version?: number;
  /** Versión de las preferencias (control optimista). Solo en cuentas. */
  preferencesVersion?: number;
  /** Estado calculado por el servidor. Solo en cuentas. */
  status?: ProfileStatus;
  /** Elegibilidad futura calculada por el servidor. Solo en cuentas. */
  eligibility?: Eligibility;
  /** Completitud calculada por el servidor. Solo en cuentas. */
  completeness?: ProfileCompleteness;
}

/** Entrada de `saveProfile`: las preferencias se guardan con `updatePreferences`. */
export type MyProfileInput = Omit<
  MyProfile,
  | 'updatedAt'
  | 'preferences'
  | 'version'
  | 'preferencesVersion'
  | 'status'
  | 'eligibility'
  | 'completeness'
>;

/** Opciones de escritura con control optimista de concurrencia (409 `version_conflict`). */
export interface WriteOptions {
  expectedVersion?: number;
}

/** Foto elegida en el dispositivo y encuadrada, lista para subir (Fase 4). */
export interface PhotoUploadInput {
  /** Estable por intento: repetir la misma subida nunca crea una foto duplicada. */
  clientUploadId: string;
  uri: string;
  mimeType: PhotoMimeType;
  byteSize: number | null;
  width: number;
  height: number;
  crop: PhotoCrop | null;
  /** Sustituir esta foto cuando la nueva esté lista (si falla, la anterior se conserva). */
  replacesPhotoId: string | null;
}

/** Fase de una subida en curso, para los estados de la interfaz. */
export type PhotoUploadPhase = 'reserving' | 'uploading' | 'processing';

export interface PhotoUploadOptions {
  /** Progreso 0–1 de la transferencia, cuando la plataforma lo informa. */
  onProgress?: (fraction: number) => void;
  onPhase?: (phase: PhotoUploadPhase) => void;
  signal?: AbortSignal;
}

export type WizardStepId = 'basics' | 'photos' | 'about' | 'preferences' | 'prompts' | 'preview';

/** Borrador editable del asistente (textos tal como se escriben). */
export interface ProfileFormValues {
  firstName: string;
  birthDate: BirthDateParts;
  /** Nombre visible del municipio elegido (o el texto de una versión anterior). */
  city: string;
  /** Id del municipio elegido en el selector; `null` sin elegir. */
  cityId: string | null;
  gender: Gender | null;
  photos: MyPhoto[];
  bio: string;
  occupation: string;
  interests: InterestId[];
  lifestyle: LifestyleId[];
  traits: TraitId[];
  prompts: MyPrompt[];
  preferences: SearchPreferences | null;
}

export interface ProfileDraft {
  step: WizardStepId;
  values: ProfileFormValues;
  updatedAt: string;
}

/** Banderas de rol (independientes; al menos una activa). `seeking` = «Busco pareja». */
export interface RoleFlags {
  cupid: boolean;
  seeking: boolean;
}

/** Entrada laxa de validación: lo mismo que acepta el servidor (ids sin tipar, fecha ISO). */
export interface RawBasics {
  firstName?: string | null;
  birthDate?: string | null;
  city?: string | null;
  cityId?: string | null;
  gender?: string | null;
}

export interface RawAbout {
  bio?: string;
  occupation?: string | null;
  interests?: readonly string[];
  lifestyle?: readonly string[];
  traits?: readonly string[];
}

export interface RawPrompt {
  questionId: string;
  answer: string;
}

export interface RawPreferences {
  genders: readonly string[];
  ageMin: number;
  ageMax: number;
  maxDistanceKm: number;
  /** Sin indicar equivale a `false`. Exclusivo con `genders` no vacío (`conflict`). */
  anyGender?: boolean;
}

export interface RawPhoto {
  mimeType: string;
  byteSize: number;
  width: number;
  height: number;
  crop?: PhotoCrop | null;
}
