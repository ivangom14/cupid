import { verdictColors } from '@/design';
import type { AffinityReason, EvaluationVerdict } from '@/domain';

export const REASON_LABELS: Record<AffinityReason, string> = {
  shared_interests: 'Intereses compartidos',
  lifestyle: 'Estilo de vida',
  life_goals: 'Metas de vida',
  values: 'Valores',
  humor: 'Sentido del humor',
  plans: 'Planes parecidos',
};

export const REASON_ORDER = Object.keys(REASON_LABELS) as AffinityReason[];

export const VERDICTS: readonly {
  verdict: EvaluationVerdict;
  label: string;
  colors: (typeof verdictColors)[EvaluationVerdict];
}[] = [
  { verdict: 'fit', label: 'Creo que encajan', colors: verdictColors.fit },
  { verdict: 'unsure', label: 'Tengo dudas', colors: verdictColors.unsure },
  { verdict: 'no_fit', label: 'No creo que encajan', colors: verdictColors.no_fit },
];
