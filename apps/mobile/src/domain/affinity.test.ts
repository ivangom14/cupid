import { reasonsForRecommendation } from './affinity';
import { VERDICT_LABELS } from './labels';

describe('labels', () => {
  it('has Spanish labels for the two verdicts', () => {
    expect(VERDICT_LABELS).toEqual({
      fit: '¡Flechazo!',
      no_fit: 'No encajan',
    });
  });
});

describe('reasonsForRecommendation', () => {
  it('only states what both profiles share, without percentages', () => {
    const me = { interests: ['Libros', 'Yoga', 'Cine'] };
    const other = { interests: ['Yoga', 'Libros', 'Surf'] };
    const reasons = reasonsForRecommendation(me, other);
    expect(reasons).toEqual(['Os gusta libros y yoga']);
    expect(reasons.join(' ')).not.toMatch(/Buscáis lo mismo/);
    for (const r of reasons) expect(r).not.toMatch(/%/);
  });

  it('returns nothing when there is nothing in common', () => {
    expect(reasonsForRecommendation({ interests: ['A'] }, { interests: ['B'] })).toEqual([]);
  });
});

describe('reasonsForRecommendation with many shared interests', () => {
  it('names at most four, in two short sentences', () => {
    const all = { interests: ['A', 'B', 'C', 'D', 'E'] };
    expect(reasonsForRecommendation(all, all)).toEqual(['Os gusta a y b', 'Y también c y d']);
  });
});
