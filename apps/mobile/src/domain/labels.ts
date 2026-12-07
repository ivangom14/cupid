import type { AffinityReason, EvaluationVerdict, RelationshipIntent } from './types';

const INTENT_LABELS: Record<RelationshipIntent, string> = {
  long_term: 'Relación estable',
  long_term_open: 'Estable, sin prisa',
  short_term_open: 'Algo casual, abierto a más',
  friends_first: 'Primero amistad',
  figuring_out: 'Aún lo estoy descubriendo',
};

export function intentLabel(intent: RelationshipIntent): string {
  return INTENT_LABELS[intent];
}

export const REASON_LABELS: Record<AffinityReason, string> = {
  shared_interests: 'Intereses',
  lifestyle: 'Estilo de vida',
  life_goals: 'Metas',
  values: 'Valores',
  humor: 'Humor',
  plans: 'Planes',
};

export const VERDICT_LABELS: Record<EvaluationVerdict | 'skip', string> = {
  fit: '¡Flechazo!',
  unsure: 'Tengo dudas',
  no_fit: 'No encajan',
  skip: 'Saltar',
};
