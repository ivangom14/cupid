import { intentLabel } from './labels';
import type { AffinitySpark, CandidatePair, PublicProfile } from './types';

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

export const MAX_HIGHLIGHTS = 2;

/**
 * Intereses propios que ayudan a conocer a la persona sin repetir las «Chispas en común»:
 * los primeros que NO comparte con la otra persona del par (máx. 2).
 */
export function highlightsFor(person: PublicProfile, other: PublicProfile): string[] {
  return person.interests.filter((x) => !other.interests.includes(x)).slice(0, MAX_HIGHLIGHTS);
}

export const MAX_REASONS = 3;

type Comparable = Pick<PublicProfile, 'interests' | 'relationshipIntent'> & {
  lifestyle?: readonly string[];
};

const listEs = (items: readonly string[]): string => {
  const lower = items.map((x) => x.toLowerCase());
  if (lower.length <= 1) return lower.join('');
  return `${lower.slice(0, -1).join(', ')} y ${lower[lower.length - 1]}`;
};

/**
 * Motivos de «Para ti» derivados SOLO de los datos de ambas personas (nunca porcentajes ni
 * probabilidades). Máx. 3 frases cortas en segunda persona del plural.
 */
export function reasonsForRecommendation(me: Comparable, other: Comparable): string[] {
  const reasons: string[] = [];
  const interests = common(me.interests, other.interests);
  if (interests.length > 0) reasons.push(`Os gusta ${listEs(interests.slice(0, 2))}`);
  if (me.relationshipIntent && me.relationshipIntent === other.relationshipIntent) {
    reasons.push(`Buscáis lo mismo: ${intentLabel(me.relationshipIntent).toLowerCase()}`);
  }
  const lifestyle = common(me.lifestyle ?? [], other.lifestyle ?? []);
  if (lifestyle.length > 0)
    reasons.push(`Estilo de vida parecido: ${listEs(lifestyle.slice(0, 2))}`);
  if (interests.length > 2) reasons.push(`Y también ${listEs(interests.slice(2, 4))}`);
  return reasons.slice(0, MAX_REASONS);
}
