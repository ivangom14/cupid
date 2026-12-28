import type { PublicProfile } from './types';

export const MAX_REASONS = 3;

type Comparable = Pick<PublicProfile, 'interests'>;

const common = (a: readonly string[], b: readonly string[]): string[] =>
  a.filter((x) => b.includes(x));

const listEs = (items: readonly string[]): string => {
  const lower = items.map((x) => x.toLowerCase());
  if (lower.length <= 1) return lower.join('');
  return `${lower.slice(0, -1).join(', ')} y ${lower[lower.length - 1]}`;
};

/**
 * Motivos de «Para ti» derivados SOLO de los intereses de ambas personas (nunca porcentajes ni
 * probabilidades). Máx. 3 frases cortas en segunda persona del plural.
 */
export function reasonsForRecommendation(me: Comparable, other: Comparable): string[] {
  const reasons: string[] = [];
  const interests = common(me.interests, other.interests);
  if (interests.length > 0) reasons.push(`Os gusta ${listEs(interests.slice(0, 2))}`);
  if (interests.length > 2) reasons.push(`Y también ${listEs(interests.slice(2, 4))}`);
  return reasons.slice(0, MAX_REASONS);
}
