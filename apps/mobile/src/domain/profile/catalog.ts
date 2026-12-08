import type { DeepReadonly } from '@/contracts/deepReadonly';
import { PROFILE_CATALOG as GENERATED_CATALOG } from '@/contracts/catalog.generated';

import type {
  Gender,
  InterestCategoryId,
  InterestId,
  LifestyleCategoryId,
  LifestyleId,
  ProfileCatalog,
  PromptId,
  TraitId,
} from './types';
import type { RelationshipIntent } from '../types';

/** Catálogo del perfil (generado desde la API). Etiquetas en español; los ids son la clave. */
export const PROFILE_CATALOG: DeepReadonly<ProfileCatalog> = GENERATED_CATALOG;
export const PROFILE_LIMITS = PROFILE_CATALOG.limits;

export type CatalogIntent = (typeof PROFILE_CATALOG.intents)[number];

const INTERESTS = PROFILE_CATALOG.interestCategories.flatMap((c) => c.interests);
const LIFESTYLE = PROFILE_CATALOG.lifestyleCategories.flatMap((c) => c.options);

function indexLabels<T extends string>(items: readonly { id: T; label: string }[]) {
  return new Map<string, T>(items.map((i) => [i.label, i.id]));
}

const INTEREST_BY_LABEL = indexLabels(INTERESTS);
const LIFESTYLE_BY_LABEL = indexLabels(LIFESTYLE);

const labelOf = <T extends string>(items: readonly { id: T; label: string }[]) => {
  const map = new Map<string, string>(items.map((i) => [i.id, i.label]));
  return (id: T): string => map.get(id) ?? id;
};

export const interestLabel: (id: InterestId) => string = labelOf(INTERESTS);
export const lifestyleLabel: (id: LifestyleId) => string = labelOf(LIFESTYLE);
export const traitLabel: (id: TraitId) => string = labelOf(PROFILE_CATALOG.traits);
export const genderLabel: (id: Gender) => string = labelOf(PROFILE_CATALOG.genders);
export const promptLabel: (id: PromptId) => string = labelOf(PROFILE_CATALOG.prompts);
export const catalogIntentLabel: (id: RelationshipIntent) => string = labelOf(
  PROFILE_CATALOG.intents,
);

export function intentDescription(id: RelationshipIntent): string {
  return PROFILE_CATALOG.intents.find((i) => i.id === id)?.description ?? '';
}

/** Intereses del catálogo agrupados por categoría (orden del catálogo). */
export function interestsByCategory(): DeepReadonly<ProfileCatalog>['interestCategories'] {
  return PROFILE_CATALOG.interestCategories;
}

export function lifestyleByCategory(): DeepReadonly<ProfileCatalog>['lifestyleCategories'] {
  return PROFILE_CATALOG.lifestyleCategories;
}

/** Id de un interés a partir de su etiqueta exacta (datos sintéticos antiguos), o null. */
export function labelToInterestId(label: string): InterestId | null {
  return INTEREST_BY_LABEL.get(label) ?? null;
}

export function labelToLifestyleId(label: string): LifestyleId | null {
  return LIFESTYLE_BY_LABEL.get(label) ?? null;
}

export function lifestyleCategoryOf(id: string): {
  id: LifestyleCategoryId;
  exclusive: boolean;
} | null {
  const category = PROFILE_CATALOG.lifestyleCategories.find((c) =>
    c.options.some((o) => o.id === id),
  );
  return category ? { id: category.id, exclusive: category.exclusive } : null;
}

export function interestCategoryOf(id: InterestId): InterestCategoryId | null {
  return (
    PROFILE_CATALOG.interestCategories.find((c) => c.interests.some((i) => i.id === id))?.id ?? null
  );
}

export const INTEREST_IDS: ReadonlySet<string> = new Set(INTERESTS.map((i) => i.id));
export const LIFESTYLE_IDS: ReadonlySet<string> = new Set(LIFESTYLE.map((i) => i.id));
export const TRAIT_IDS: ReadonlySet<string> = new Set(PROFILE_CATALOG.traits.map((i) => i.id));
export const PROMPT_IDS: ReadonlySet<string> = new Set(PROFILE_CATALOG.prompts.map((i) => i.id));
export const INTENT_IDS: ReadonlySet<string> = new Set(PROFILE_CATALOG.intents.map((i) => i.id));
export const GENDER_IDS: ReadonlySet<string> = new Set(PROFILE_CATALOG.genders.map((i) => i.id));
export const MIME_TYPES: ReadonlySet<string> = new Set(PROFILE_CATALOG.limits.photoMimeTypes);

/** Copia mutable del catálogo (la fuente `as const` es inmutable). */
export function cloneCatalog(): ProfileCatalog {
  return JSON.parse(JSON.stringify(PROFILE_CATALOG)) as ProfileCatalog;
}
