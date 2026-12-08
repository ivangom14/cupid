import type {
  FieldError,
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
  ProfileLimits,
  PromptId,
  RequirementId,
  SearchPreferences,
  TraitId,
  ValidationCode,
} from '@/contracts/api.generated';

// Alias de los tipos generados (fuente: apps/api). Nunca se redefinen a mano.
export type {
  FieldError,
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
  ProfileLimits,
  PromptId,
  RequirementId,
  SearchPreferences,
  TraitId,
  ValidationCode,
};

/** Fecha en texto, tal como se escribe en el formulario. */
export interface BirthDateParts {
  day: string;
  month: string;
  year: string;
}

/** Origen de una foto del perfil propio (lo único que se persiste de ella). */
export type MyPhotoRef =
  | { kind: 'sample'; key: string }
  | { kind: 'device'; uri: string }
  | { kind: 'remote'; url: string };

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
  /** Fecha ISO `YYYY-MM-DD`. PRIVADA: nunca se muestra, solo la edad declarada. */
  birthDate: string;
  city: string | null;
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

/** Perfil propio. Los roles viven en la sesión; la completitud se calcula. */
export interface MyProfile {
  basics: MyBasics;
  about: MyAbout;
  prompts: MyPrompt[];
  photos: MyPhoto[];
  /** PRIVADAS. */
  preferences: SearchPreferences | null;
  updatedAt: string;
}

/** Entrada de `saveProfile`: las preferencias se guardan con `updatePreferences`. */
export type MyProfileInput = Omit<MyProfile, 'updatedAt' | 'preferences'>;

export type WizardStepId = 'basics' | 'photos' | 'about' | 'preferences' | 'prompts' | 'preview';

/** Borrador editable del asistente (textos tal como se escriben). */
export interface ProfileFormValues {
  firstName: string;
  birthDate: BirthDateParts;
  city: string;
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
