import { pairs } from '@/data/mock/fixtures';

import { applicableReasons, sparksForPair } from './affinity';
import { intentLabel, REASON_LABELS, VERDICT_LABELS } from './labels';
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

  it('prioritises up to two shared interests, then intent, lifestyle, goals, nearby; max 4', () => {
    const pair = mk(
      {
        interests: ['A', 'B', 'C'],
        lifestyle: ['L'],
        goals: ['G'],
        relationshipIntent: 'long_term',
      },
      {
        interests: ['A', 'B', 'C'],
        lifestyle: ['L'],
        goals: ['G'],
        relationshipIntent: 'long_term',
      },
      { distanceBetweenKm: 6 },
    );
    expect(sparksForPair(pair)).toEqual([
      { kind: 'interest', label: 'A' },
      { kind: 'interest', label: 'B' },
      { kind: 'intent', label: 'Relación estable' },
      { kind: 'lifestyle', label: 'L' },
    ]);
  });

  it('adds nearby only within 10 km, with an approximate label', () => {
    const near = sparksForPair(mk({}, {}, { distanceBetweenKm: 6 }));
    expect(near).toEqual([{ kind: 'nearby', label: 'A 6 km' }]);
    expect(sparksForPair(mk({}, {}, { distanceBetweenKm: 11 }))).toEqual([]);
  });

  it('does not claim intent when intents differ or are missing', () => {
    const pair = mk({ relationshipIntent: 'long_term' }, { relationshipIntent: 'friends_first' });
    expect(sparksForPair(pair).some((s) => s.kind === 'intent')).toBe(false);
    expect(sparksForPair(mk({ relationshipIntent: 'long_term' }, {})).length).toBe(0);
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
        if (s.kind === 'intent')
          expect(pair.first.relationshipIntent).toBe(pair.second.relationshipIntent);
        if (s.kind === 'nearby') expect(pair.distanceBetweenKm).toBeLessThanOrEqual(10);
      }
    }
  });
});

describe('applicableReasons', () => {
  it('offers only values and humor when nothing else is supported', () => {
    expect(applicableReasons(mk({ interests: ['A'] }, { interests: ['B'] }))).toEqual([
      'values',
      'humor',
    ]);
  });

  it('offers data-backed reasons plus values and humor', () => {
    const pair = mk(
      { interests: ['A'], lifestyle: ['L'], goals: ['G'], idealPlan: 'p' },
      { interests: ['A'], lifestyle: ['L'], goals: ['G'], idealPlan: 'q' },
    );
    expect(applicableReasons(pair).sort()).toEqual(
      ['shared_interests', 'lifestyle', 'life_goals', 'values', 'humor', 'plans'].sort(),
    );
  });

  it('requires both people to have an ideal plan for «plans»', () => {
    expect(applicableReasons(mk({ idealPlan: 'p' }, {}))).not.toContain('plans');
  });
});

describe('labels', () => {
  it('has Spanish labels for intents, reasons and verdicts', () => {
    expect(intentLabel('long_term_open')).toBe('Estable, sin prisa');
    expect(intentLabel('figuring_out')).toBe('Aún lo estoy descubriendo');
    expect(REASON_LABELS.life_goals).toBe('Metas');
    expect(VERDICT_LABELS).toEqual({
      fit: '¡Flechazo!',
      unsure: 'Tengo dudas',
      no_fit: 'No encajan',
      skip: 'Saltar',
    });
  });
});
