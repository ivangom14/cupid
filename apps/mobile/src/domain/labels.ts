import type { EvaluationVerdict, RelationshipIntent } from './types';

const INTENT_LABELS: Record<RelationshipIntent, string> = {
  long_term: 'Relación estable',
  long_term_open: 'Estable, sin prisa',
  short_term_open: 'Algo casual, abierto a más',
  open_to_options: 'Ver qué surge',
  friends_first: 'Primero amistad',
  figuring_out: 'Aún lo estoy descubriendo',
};

export function intentLabel(intent: RelationshipIntent): string {
  return INTENT_LABELS[intent];
}

export const VERDICT_LABELS: Record<EvaluationVerdict, string> = {
  fit: '¡Flechazo!',
  no_fit: 'No encajan',
};
