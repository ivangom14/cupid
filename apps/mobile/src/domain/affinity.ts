import { intentLabel } from './labels';
import type { AffinityReason, AffinitySpark, CandidatePair, PublicProfile } from './types';

export const MAX_SPARKS = 4;
export const NEARBY_KM = 10;

const common = (a: readonly string[], b: readonly string[]): string[] =>
  a.filter((x) => b.includes(x));

/** «Chispas en común»: hasta 4 puntos de afinidad, derivados solo de los datos del par. */
export function sparksForPair(pair: CandidatePair): AffinitySpark[] {
  const { first, second } = pair;
  const sparks: AffinitySpark[] = [];

  for (const label of pair.sharedInterests.slice(0, 2)) {
    sparks.push({ kind: 'interest', label });
  }
  if (first.relationshipIntent && first.relationshipIntent === second.relationshipIntent) {
    sparks.push({ kind: 'intent', label: intentLabel(first.relationshipIntent) });
  }
  const lifestyle = common(first.lifestyle, second.lifestyle)[0];
  if (lifestyle) sparks.push({ kind: 'lifestyle', label: lifestyle });
  const goal = common(first.goals, second.goals)[0];
  if (goal) sparks.push({ kind: 'goal', label: goal });
  if (pair.distanceBetweenKm <= NEARBY_KM) {
    sparks.push({
      kind: 'nearby',
      label: `A ${Math.max(1, Math.round(pair.distanceBetweenKm))} km`,
    });
  }
  return sparks.slice(0, MAX_SPARKS);
}

const hasPlan = (p: PublicProfile): boolean => Boolean(p.idealPlan && p.idealPlan.trim());

/** Motivos de afinidad ofrecibles: solo los que sustentan los datos (+ valores y humor, subjetivos). */
export function applicableReasons(pair: CandidatePair): AffinityReason[] {
  const { first, second } = pair;
  const reasons: AffinityReason[] = [];
  if (pair.sharedInterests.length > 0) reasons.push('shared_interests');
  if (common(first.lifestyle, second.lifestyle).length > 0) reasons.push('lifestyle');
  if (common(first.goals, second.goals).length > 0) reasons.push('life_goals');
  reasons.push('values', 'humor');
  if (hasPlan(first) && hasPlan(second)) reasons.push('plans');
  return reasons;
}
