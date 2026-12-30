import { myReputation } from '@/features/reputation/testKit';
import { reward } from '@/features/rewards/testKit';

import {
  earnedBadges,
  joinNames,
  nextBadge,
  noveltiesSince,
  qualityLabel,
  riseLabel,
  ringSegments,
  ringText,
  snapshotOf,
  type BadgeView,
} from './reputation';
import { badgeRewards, MARK_LABEL, ownedRewards, perksForLevel, SECTION_TITLE } from './rewards';

const badge = (id: string, over: Partial<BadgeView> = {}): BadgeView => ({
  id,
  category: 'experience',
  icon: 'link',
  name: id,
  description: '',
  howTo: '',
  earned: false,
  earnedAt: null,
  progress: null,
  ...over,
});

describe('Logros (R3): utilidades puras', () => {
  it('splits the ring into one segment per requirement, partial only with figures', () => {
    expect(ringSegments(myReputation().progress)).toEqual([
      { id: 'recommendations', met: true, fraction: 1 },
      { id: 'connections', met: false, fraction: 1 / 3 },
      { id: 'quality', met: false, fraction: 0 },
    ]);
    expect(ringSegments({ fraction: 1, nextLevel: null, requirements: [] })).toEqual([
      { id: 'top', met: true, fraction: 1 },
    ]);
    expect(ringText(myReputation().progress)).toBe(
      '1 de 3 requisitos cumplidos para Cupido destacado',
    );
  });

  it('picks the most advanced pending badge as the next one, and orders the earned ones', () => {
    const items = [
      badge('a', { earned: true, earnedAt: '2026-01-01T00:00:00Z' }),
      badge('b'),
      badge('c', { progress: 0.2 }),
      badge('d', { progress: 0.6 }),
      badge('e', { earned: true, earnedAt: '2026-06-01T00:00:00Z' }),
    ];
    expect(nextBadge(items)?.id).toBe('d');
    expect(nextBadge([badge('x'), badge('y')])?.id).toBe('x');
    expect(nextBadge([badge('z', { earned: true })])).toBeUndefined();
    expect(earnedBadges(items).map((b) => b.id)).toEqual(['e', 'a']);
  });

  it('finds novelties only against a previous visit and never for a level going down', () => {
    const now = myReputation();
    expect(noveltiesSince(null, now)).toEqual({ levelUp: null, badges: [], freshSegments: [] });
    expect(noveltiesSince({ level: 1, nextLevel: 2, badges: [], met: [] }, now)).toEqual({
      levelUp: 2,
      badges: ['first_connection'],
      freshSegments: [],
    });
    expect(noveltiesSince({ ...snapshotOf(now), met: [] }, now).freshSegments).toEqual([0]);
    expect(noveltiesSince({ ...snapshotOf(now), level: 4 }, now).levelUp).toBeNull();
  });

  it('places rewards on their minimum level; repeatable ones on every new level', () => {
    const frame = reward('featured_frame');
    const spot = reward('level_spotlight', { repeatable: true, state: 'active' });
    const seal = reward('trusted_seal', {
      requirements: [{ kind: 'min_level', level: 5, met: false }],
      state: 'unlocked',
    });
    const rising = reward('rising_spotlight', {
      requirements: [{ kind: 'badge', badge: 'good_eye', met: false }],
    });
    const items = [frame, spot, seal, rising];
    expect(perksForLevel(2, items)).toEqual([]);
    expect(perksForLevel(3, items).map((r) => r.id)).toEqual(['featured_frame', 'level_spotlight']);
    expect(perksForLevel(5, items).map((r) => r.id)).toEqual(['level_spotlight', 'trusted_seal']);
    expect(badgeRewards(items).map((r) => r.id)).toEqual(['rising_spotlight']);
    expect(ownedRewards(items).map((r) => r.id)).toEqual(['level_spotlight', 'trusted_seal']);
  });

  it('uses the approved names (rewards-2) and short texts', () => {
    expect(MARK_LABEL.public_frame).toBe('Marco de nivel');
    expect(SECTION_TITLE).toEqual({ featured: 'En temporada', rising: 'Promesas' });
    expect(qualityLabel('good')).toBe('Calidad: Buena');
    expect(joinNames(['Ana'])).toBe('Ana');
    expect(joinNames(['Ana', 'Luis', 'Eva'])).toBe('Ana, Luis y Eva');
    expect(riseLabel(1)).toBe('Subes 1 puesto esta semana');
    expect(riseLabel(0)).toBeNull();
    expect(riseLabel(-2)).toBeNull();
  });
});
