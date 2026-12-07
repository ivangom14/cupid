import { reasonsForRecommendation } from '@/domain';

import { identities, me, pairs, recommendations } from './fixtures';
import { meEligibility, pairIdentities, pairScenarios, type Scenario } from './catalog/scenarios';
import { ALLOWED_PROMPT_QUESTIONS, type Eligibility } from './catalog/types';

const INTENTS = ['long_term', 'long_term_open', 'short_term_open', 'friends_first', 'figuring_out'];

const eligible = (viewer: Eligibility, otherGender: string, otherAge: number, km: number) =>
  viewer.interestedIn.includes(otherGender as never) &&
  otherAge >= viewer.ageRange[0] &&
  otherAge <= viewer.ageRange[1] &&
  km <= viewer.maxDistanceKm;

describe('demo catalog integrity', () => {
  it('has 27 identities with unique lowercase ids and unique single-word first names', () => {
    expect(identities).toHaveLength(27);
    const ids = identities.map((i) => i.id);
    expect(new Set(ids).size).toBe(27);
    for (const id of ids) expect(id).toBe(id.toLowerCase());
    const names = identities.map((i) => i.displayName);
    expect(new Set(names).size).toBe(27);
    for (const n of names) expect(n).toMatch(/^\p{L}+$/u);
  });

  it('has complete, adult, synthetic identities', () => {
    for (const p of identities) {
      expect(p.isSynthetic).toBe(true);
      expect(p.age).toBeGreaterThanOrEqual(18);
      expect(p.persona.length).toBeGreaterThan(20);
      expect(p.tagline.length).toBeGreaterThan(0);
      expect(p.tagline.length).toBeLessThanOrEqual(70);
      expect(p.bio.length).toBeGreaterThan(80);
      expect(p.city).toMatch(/\S/);
      expect(p.occupation).toBeTruthy();
      expect(p.interests.length).toBeGreaterThanOrEqual(4);
      expect(p.interests.length).toBeLessThanOrEqual(6);
      expect(new Set(p.interests).size).toBe(p.interests.length);
      expect(p.lifestyle.length).toBeGreaterThanOrEqual(2);
      expect(p.lifestyle.length).toBeLessThanOrEqual(3);
      expect(p.goals.length).toBeGreaterThanOrEqual(1);
      expect(p.goals.length).toBeLessThanOrEqual(2);
      expect(INTENTS).toContain(p.relationshipIntent);
      expect(p.lookingFor).toBeTruthy();
      expect(p.idealPlan).toBeTruthy();
      expect(p.prompts).toHaveLength(3);
      expect(new Set(p.prompts.map((q) => q.question)).size).toBe(3);
      for (const q of p.prompts) {
        expect(ALLOWED_PROMPT_QUESTIONS).toContain(q.question);
        expect(q.answer.length).toBeGreaterThan(10);
      }
      expect(p.portraits.length).toBeGreaterThanOrEqual(2);
      expect(p.portraits.length).toBeLessThanOrEqual(3);
      for (const por of p.portraits) {
        expect(por.skin).toBe(p.portraits[0]!.skin);
        expect(por.hair).toBe(p.portraits[0]!.hair);
        for (const idx of [por.skin, por.hairColor, por.outfit, por.backdrop]) {
          expect(idx).toBeGreaterThanOrEqual(0);
          expect(idx).toBeLessThanOrEqual(5);
        }
      }
      expect(p.eligibility.ageRange[0]).toBeLessThanOrEqual(p.age);
      expect(p.eligibility.interestedIn.length).toBeGreaterThan(0);
    }
  });

  it('is diverse in age, orientation, intent and city', () => {
    const ages = identities.map((i) => i.age);
    expect(Math.min(...ages)).toBeLessThanOrEqual(24);
    expect(Math.max(...ages)).toBeGreaterThanOrEqual(55);
    expect(new Set(identities.map((i) => i.relationshipIntent)).size).toBe(5);
    expect(new Set(identities.map((i) => i.city.split(' (')[0])).size).toBeGreaterThanOrEqual(8);
    const genders = new Set(identities.map((i) => i.eligibility.gender));
    expect(genders).toEqual(new Set(['woman', 'man', 'nonbinary']));
    const sameGender = identities.filter((i) =>
      i.eligibility.interestedIn.includes(i.eligibility.gender),
    );
    expect(sameGender.length).toBeGreaterThanOrEqual(4);
  });

  it('reuses interest labels so that real overlaps exist', () => {
    const counts = new Map<string, number>();
    for (const i of identities)
      for (const t of i.interests) counts.set(t, (counts.get(t) ?? 0) + 1);
    expect([...counts.values()].filter((n) => n >= 3).length).toBeGreaterThanOrEqual(10);
  });

  it('keeps internal data out of public profiles', () => {
    const publicProfiles = [
      ...pairs.flatMap((p) => [p.first, p.second]),
      ...recommendations.map((r) => r.profile),
    ];
    for (const p of publicProfiles) {
      for (const key of ['persona', 'eligibility', 'gender', 'interestedIn', 'ageRange']) {
        expect(p).not.toHaveProperty(key);
      }
    }
    for (const p of pairs.flatMap((x) => [x.first, x.second])) expect(p.distanceKm).toBeUndefined();
  });

  it('uses the names without surnames in every public surface', () => {
    expect(me.displayName).toBe('Ana');
    for (const pair of pairs) {
      for (const p of [pair.first, pair.second]) expect(p.displayName).toMatch(/^\p{L}+$/u);
    }
  });
});

describe('pair scenarios', () => {
  it('has 13-18 pairs with unique ids, each identity in at most 2 pairs', () => {
    expect(pairs.length).toBeGreaterThanOrEqual(13);
    expect(pairs.length).toBeLessThanOrEqual(18);
    expect(new Set(pairs.map((p) => p.id)).size).toBe(pairs.length);
    pairs.forEach((p, i) => expect(p.id).toBe(`pair-${i + 1}`));
    const uses = new Map<string, number>();
    for (const p of pairs) {
      for (const id of [p.first.id, p.second.id]) uses.set(id, (uses.get(id) ?? 0) + 1);
    }
    for (const n of uses.values()) expect(n).toBeLessThanOrEqual(2);
    for (const p of pairs) expect(p.first.id).not.toBe(p.second.id);
  });

  it('makes every pair mutually eligible (gender, age, distance)', () => {
    for (const pair of pairs) {
      const [a, b] = pairIdentities(pair);
      const km = pair.distanceBetweenKm;
      expect(eligible(a.eligibility, b.eligibility.gender, b.age, km)).toBe(true);
      expect(eligible(b.eligibility, a.eligibility.gender, a.age, km)).toBe(true);
    }
  });

  it('starts with pairs where both people have photos, mixing affinities and photo counts', () => {
    const lead = pairs.slice(0, 7);
    for (const p of lead) {
      expect(p.first.photos.length).toBeGreaterThanOrEqual(2);
      expect(p.second.photos.length).toBeGreaterThanOrEqual(2);
    }
    const counts = new Set(lead.flatMap((p) => [p.first.photos.length, p.second.photos.length]));
    expect(counts).toEqual(new Set([2, 3]));
    expect(lead.some((p) => p.sharedInterests.length >= 3)).toBe(true);
    expect(lead.some((p) => p.sharedInterests.length <= 1)).toBe(true);
    // Las parejas ilustradas siguen después y conservan su retrato de respaldo.
    const rest = pairs.slice(7);
    expect(rest.length).toBeGreaterThanOrEqual(6);
    for (const p of rest.flatMap((x) => [x.first, x.second])) {
      expect(p.portraits.length).toBeGreaterThanOrEqual(2);
    }
    expect(rest.some((p) => p.first.photos.length === 0 && p.second.photos.length === 0)).toBe(
      true,
    );
  });

  it('computes sharedInterests as the true intersection and truthful hints', () => {
    for (const pair of pairs) {
      const expected = pair.first.interests.filter((i) => pair.second.interests.includes(i));
      expect(pair.sharedInterests).toEqual(expected);
      expect(pair.affinityHints.length).toBeLessThanOrEqual(3);
      if (expected.length === 0) {
        for (const h of pair.affinityHints) expect(h).not.toMatch(/Les gusta/);
      }
    }
  });

  it('covers every required scenario and the labels match the data', () => {
    const labelled = (s: Scenario) => pairs.filter((p) => pairScenarios[p.id]?.includes(s));
    const shared = (p: (typeof pairs)[number]) => p.sharedInterests.length;
    const intent = (p: (typeof pairs)[number]) => [
      p.first.relationshipIntent,
      p.second.relationshipIntent,
    ];
    expect(Object.keys(pairScenarios).sort()).toEqual(pairs.map((p) => p.id).sort());

    const many = labelled('many_affinities');
    expect(many.length).toBeGreaterThanOrEqual(3);
    for (const p of many) expect(shared(p)).toBeGreaterThanOrEqual(3);

    const complementary = labelled('complementary');
    expect(complementary.length).toBeGreaterThanOrEqual(2);
    for (const p of complementary) {
      expect(shared(p)).toBeLessThanOrEqual(2);
      expect(intent(p)[0]).toBe(intent(p)[1]);
    }

    const different = labelled('different_goals');
    expect(different.length).toBeGreaterThanOrEqual(2);
    for (const p of different) expect(intent(p)[0]).not.toBe(intent(p)[1]);

    const few = labelled('few_affinities');
    expect(few.length).toBeGreaterThanOrEqual(2);
    for (const p of few) expect(shared(p)).toBeLessThanOrEqual(1);

    const nearby = labelled('nearby_city');
    expect(nearby.length).toBeGreaterThanOrEqual(1);
    for (const p of nearby) {
      expect(p.first.city.split(' (')[0]).not.toBe(p.second.city.split(' (')[0]);
    }

    const same = labelled('same_gender');
    expect(same.length).toBeGreaterThanOrEqual(2);
    for (const p of same) {
      const [a, b] = pairIdentities(p);
      expect(a.eligibility.gender).toBe(b.eligibility.gender);
    }

    const casual = labelled('casual_both');
    expect(casual.length).toBeGreaterThanOrEqual(1);
    for (const p of casual) expect(intent(p)).toEqual(['short_term_open', 'short_term_open']);
  });

  it('is not all compatible: some pairs share at most one interest', () => {
    expect(pairs.filter((p) => p.sharedInterests.length <= 1).length).toBeGreaterThanOrEqual(2);
    expect(pairs.filter((p) => p.sharedInterests.length >= 3).length).toBeGreaterThanOrEqual(3);
  });
});

describe('demo user and recommendations', () => {
  it('describes Ana (30, Madrid, long_term_open)', () => {
    expect(me.displayName).toBe('Ana');
    expect(me.age).toBe(30);
    expect(me.city).toBe('Madrid');
    expect(me.relationshipIntent).toBe('long_term_open');
    expect(me.isSynthetic).toBe(true);
    expect(meEligibility.interestedIn).toEqual(expect.arrayContaining(['man', 'woman']));
  });

  it('has 6-8 Madrid-area recommendations eligible with Ana', () => {
    expect(recommendations.length).toBeGreaterThanOrEqual(6);
    expect(recommendations.length).toBeLessThanOrEqual(8);
    for (const r of recommendations) {
      const id = identities.find((i) => i.id === r.profile.id)!;
      const km = r.profile.distanceKm!;
      expect(km).toBeGreaterThanOrEqual(2);
      expect(km).toBeLessThanOrEqual(15);
      expect(id.city).toMatch(/^(Madrid|Getafe)/);
      expect(eligible(id.eligibility, 'woman', me.age, km)).toBe(true);
      expect(eligible(meEligibility, id.eligibility.gender, id.age, km)).toBe(true);
      expect(r.status).toBe('pending');
    }
  });

  it('includes recommended profiles with 2 and 3 photos', () => {
    const counts = new Set(recommendations.map((r) => r.profile.photos.length));
    expect(counts.has(2)).toBe(true);
    expect(counts.has(3)).toBe(true);
    expect(
      recommendations.filter((r) => r.profile.photos.length > 0).length,
    ).toBeGreaterThanOrEqual(4);
    // Y las ilustradas siguen presentes.
    expect(recommendations.some((r) => r.profile.photos.length === 0)).toBe(true);
  });

  it('derives shared interests and reasons from data, with varied simulated support', () => {
    for (const r of recommendations) {
      expect(r.sharedInterests).toEqual(
        r.profile.interests.filter((i) => me.interests.includes(i)),
      );
      expect(r.affinityReasons).toEqual(reasonsForRecommendation(me, r.profile));
      expect(r.communitySupport.isSimulated).toBe(true);
      expect(r.communitySupport.supporters).toBeLessThanOrEqual(r.communitySupport.evaluations);
    }
    const supporters = recommendations.map((r) => r.communitySupport.supporters);
    expect(Math.max(...supporters)).toBeGreaterThanOrEqual(9);
    expect(Math.min(...supporters)).toBeLessThanOrEqual(3);
    expect(supporters.filter((n) => n >= 8).length).toBeLessThan(recommendations.length);
  });
});
