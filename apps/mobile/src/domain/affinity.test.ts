import { pairs } from '@/data/mock/fixtures';

import { highlightsFor, reasonsForRecommendation, sparksForPair } from './affinity';
import { VERDICT_LABELS } from './labels';
import type { CandidatePair, PublicProfile } from './types';

const base: PublicProfile = {
  id: 'x',
  displayName: 'X',
  age: 30,
  city: 'Madrid',
  tagline: 't',
  bio: 'b',
  interests: [],
  lifestyle: [],
  goals: [],
  prompts: [],
  photos: [],
  portraits: [
    { seed: 1, skin: 0, hair: 'short', hairColor: 0, outfit: 0, accessory: 'none', backdrop: 0 },
  ],
  avatarSeed: 1,
  isSynthetic: true,
};

const mk = (
  a: Partial<PublicProfile>,
  b: Partial<PublicProfile>,
  extra: Partial<CandidatePair> = {},
) => {
  const first = { ...base, id: 'a', ...a };
  const second = { ...base, id: 'b', ...b };
  return {
    id: 'p',
    first,
    second,
    distanceBetweenKm: 20,
    sharedInterests: first.interests.filter((i) => second.interests.includes(i)),
    affinityHints: [],
    ...extra,
  } satisfies CandidatePair;
};

describe('sparksForPair', () => {
  it('returns nothing when the pair has nothing in common', () => {
    expect(sparksForPair(mk({ interests: ['A'] }, { interests: ['B'] }))).toEqual([]);
  });

  it('prioritises up to two shared interests, then lifestyle, goals, nearby; max 4', () => {
    const pair = mk(
      {
        interests: ['A', 'B', 'C'],
        lifestyle: ['L'],
        goals: ['G'],
      },
      {
        interests: ['A', 'B', 'C'],
        lifestyle: ['L'],
        goals: ['G'],
      },
      { distanceBetweenKm: 6 },
    );
    expect(sparksForPair(pair)).toEqual([
      { kind: 'interest', label: 'A' },
      { kind: 'interest', label: 'B' },
      { kind: 'lifestyle', label: 'L' },
      { kind: 'goal', label: 'G' },
    ]);
  });

  it('never repeats a label across kinds', () => {
    const pair = mk(
      { interests: ['Cocina'], lifestyle: ['cocina'], goals: ['Cocina'] },
      { interests: ['Cocina'], lifestyle: ['cocina'], goals: ['Cocina'] },
    );
    expect(sparksForPair(pair)).toEqual([{ kind: 'interest', label: 'Cocina' }]);
  });

  it('adds nearby only within 10 km, without showing kilometres in Cupid', () => {
    const near = sparksForPair(mk({}, {}, { distanceBetweenKm: 6 }));
    expect(near).toEqual([{ kind: 'nearby', label: 'Viven cerca' }]);
    expect(near[0]!.label).not.toMatch(/km/);
    expect(sparksForPair(mk({}, {}, { distanceBetweenKm: 11 }))).toEqual([]);
  });

  it('has no intent sparks: the sentimental intent no longer exists', () => {
    for (const pair of pairs) {
      expect(sparksForPair(pair).map((s) => s.kind)).not.toContain('intent');
    }
  });

  it('is true to data for every fixture pair', () => {
    for (const pair of pairs) {
      const sparks = sparksForPair(pair);
      expect(sparks.length).toBeLessThanOrEqual(4);
      for (const s of sparks) {
        if (s.kind === 'interest') expect(pair.sharedInterests).toContain(s.label);
        if (s.kind === 'lifestyle') {
          expect(pair.first.lifestyle).toContain(s.label);
          expect(pair.second.lifestyle).toContain(s.label);
        }
        if (s.kind === 'goal') {
          expect(pair.first.goals).toContain(s.label);
          expect(pair.second.goals).toContain(s.label);
        }
        if (s.kind === 'nearby') expect(pair.distanceBetweenKm).toBeLessThanOrEqual(10);
      }
    }
  });
});

describe('highlightsFor', () => {
  it('returns up to two own interests that are not shared with the other person', () => {
    const a = { ...base, interests: ['A', 'B', 'C', 'D'] };
    const b = { ...base, interests: ['A', 'C'] };
    expect(highlightsFor(a, b)).toEqual(['B', 'D']);
    expect(highlightsFor(b, a)).toEqual([]);
  });

  it('never repeats a shared interest of a fixture pair', () => {
    for (const pair of pairs) {
      for (const h of [
        ...highlightsFor(pair.first, pair.second),
        ...highlightsFor(pair.second, pair.first),
      ]) {
        expect(pair.sharedInterests).not.toContain(h);
      }
    }
  });
});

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
