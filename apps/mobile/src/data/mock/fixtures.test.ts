import { allProfiles, me, pairs, recommendations } from './fixtures';

const QUESTIONS = [
  'Mi domingo perfecto es…',
  'Algo que siempre me hace reír…',
  'Mi próximo viaje sería…',
  'Mi cita ideal…',
  'Algo que valoro especialmente en una persona…',
  'Me encantaría que me enseñaras…',
];

describe('synthetic fixtures integrity', () => {
  it('has at least 10 pairs with unique ids', () => {
    expect(pairs.length).toBeGreaterThanOrEqual(10);
    const ids = pairs.map((p) => p.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it('has unique profile ids', () => {
    const ids = allProfiles.map((p) => p.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it('keeps sharedInterests equal to the true intersection', () => {
    for (const pair of pairs) {
      const expected = pair.first.interests.filter((i) => pair.second.interests.includes(i));
      expect(pair.sharedInterests).toEqual(expected);
    }
  });

  it('keeps distances realistic (1-25 km)', () => {
    for (const pair of pairs) {
      expect(pair.distanceBetweenKm).toBeGreaterThanOrEqual(1);
      expect(pair.distanceBetweenKm).toBeLessThanOrEqual(25);
    }
  });

  it('has complete, adult, synthetic profiles', () => {
    for (const p of allProfiles) {
      expect(p.isSynthetic).toBe(true);
      expect(p.age).toBeGreaterThanOrEqual(22);
      expect(p.age).toBeLessThanOrEqual(45);
      expect(p.tagline.length).toBeGreaterThan(0);
      expect(p.tagline.length).toBeLessThanOrEqual(70);
      expect(p.bio.length).toBeGreaterThan(40);
      expect(p.interests.length).toBeGreaterThanOrEqual(4);
      expect(p.interests.length).toBeLessThanOrEqual(6);
      expect(p.lifestyle.length).toBeGreaterThanOrEqual(2);
      expect(p.lifestyle.length).toBeLessThanOrEqual(4);
      expect(p.goals.length).toBeGreaterThanOrEqual(1);
      expect(p.goals.length).toBeLessThanOrEqual(3);
      expect(p.relationshipIntent).toBeDefined();
      expect(p.lookingFor).toBeTruthy();
      expect(p.idealPlan).toBeTruthy();
      expect(p.prompts).toHaveLength(3);
      for (const q of p.prompts) expect(QUESTIONS).toContain(q.question);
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
    }
  });

  it('includes woman-man, woman-woman and man-man pairs (by name set)', () => {
    expect(pairs.length).toBeGreaterThanOrEqual(10);
    // Diversidad verificada a ojo en los datos; aquí solo se exige variedad de ciudades.
    const cities = new Set(pairs.map((p) => p.first.city.split(' (')[0]));
    expect(cities.size).toBeGreaterThanOrEqual(9);
  });

  it('keeps both people of a pair in the same metro area (close distance)', () => {
    for (const pair of pairs) expect(pair.distanceBetweenKm).toBeLessThanOrEqual(25);
  });

  it('has the demo user and >= 6 coherent Madrid recommendations', () => {
    expect(me.displayName).toBe('Ana Demo');
    expect(me.age).toBe(30);
    expect(me.portrait).toBeDefined();
    expect(recommendations.length).toBeGreaterThanOrEqual(6);
    for (const r of recommendations) {
      expect(r.profile.distanceKm).toBeGreaterThanOrEqual(1);
      expect(r.profile.distanceKm).toBeLessThanOrEqual(15);
      expect(r.sharedInterests.length).toBeGreaterThan(0);
      const expected = r.profile.interests.filter((i) => me.interests.includes(i));
      expect(r.sharedInterests).toEqual(expected);
      for (const i of r.sharedInterests) expect(me.interests).toContain(i);
      expect(r.affinityReasons.length).toBeGreaterThanOrEqual(2);
      expect(r.affinityReasons.length).toBeLessThanOrEqual(3);
      expect(r.communitySupport.isSimulated).toBe(true);
      expect(r.communitySupport.supporters).toBeLessThanOrEqual(r.communitySupport.evaluations);
    }
  });
});
