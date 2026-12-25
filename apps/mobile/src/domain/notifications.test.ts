import {
  badgeLabel,
  bellLabel,
  HALF_HOURS,
  parsePushData,
  relativeTime,
  targetRoute,
} from './notifications';

const ID = '11111111-1111-4111-8111-111111111111';
const BOTH = ['cupid', 'candidate'] as const;

describe('targetRoute', () => {
  it.each([
    ['for_you', null, '/recommendations'],
    ['connection', ID, `/connections/${ID}`],
    ['conversation', ID, `/chat/${ID}`],
    ['cupid_activity', null, '/profile'],
    ['reputation', null, '/reputation'],
    ['badges', null, '/reputation/badges'],
    ['ranking', null, '/reputation/ranking'],
    ['rewards', null, '/rewards'],
    ['reward', 'featured_frame', '/rewards/featured_frame'],
    ['account_sessions', null, '/account/sessions'],
    ['account_security', null, '/account'],
    ['safety_measures', null, '/safety/measures'],
  ])('%s → %s', (kind, ref, route) => {
    expect(targetRoute({ kind, ref }, BOTH)).toBe(route);
  });

  it.each([
    ['none', null],
    ['connection', null],
    ['connection', 'no-es-un-uuid'],
    ['connection', `${ID}/../../account`],
    ['conversation', '../admin'],
    ['reward', 'Con Mayúsculas'],
    ['reward', '../x'],
    ['reward', 'a'.repeat(41)],
    ['https://evil.example', null],
    ['/account/delete', null],
  ])('%s con ref %s no navega', (kind, ref) => {
    expect(targetRoute({ kind, ref }, BOTH)).toBeNull();
  });

  it('sin el rol de la pestaña no navega', () => {
    expect(targetRoute({ kind: 'for_you' }, ['cupid'])).toBeNull();
    expect(targetRoute({ kind: 'reputation' }, ['candidate'])).toBeNull();
    expect(targetRoute({ kind: 'cupid_activity' }, ['candidate'])).toBeNull();
  });
});

describe('parsePushData', () => {
  const good = { v: 1, nid: ID, kind: 'match.new', target: 'connection', ref: ID };
  it('acepta datos válidos', () => {
    expect(parsePushData(good)).toEqual({
      nid: ID,
      kind: 'match.new',
      target: { kind: 'connection', ref: ID },
    });
    expect(parsePushData({ ...good, nid: null, ref: null })?.nid).toBeNull();
    expect(parsePushData({ ...good, nid: 'x' })?.nid).toBeNull();
  });

  it.each([
    null,
    'texto',
    {},
    { ...good, v: 2 },
    { ...good, kind: 'algo.raro' },
    { ...good, kind: 'toString' },
    { ...good, target: '/account/delete' },
    { ...good, ref: 5 },
  ])('rechaza %j', (data) => {
    expect(parsePushData(data)).toBeNull();
  });
});

describe('textos', () => {
  const now = new Date(2026, 11, 24, 12, 0, 0);
  const at = (d: Date) => relativeTime(d.toISOString(), now);
  it('tiempo relativo', () => {
    expect(at(new Date(now.getTime() - 20_000))).toBe('ahora');
    expect(at(new Date(now.getTime() - 5 * 60_000))).toBe('hace 5 min');
    expect(at(new Date(now.getTime() - 3 * 3_600_000))).toBe('hace 3 h');
    expect(at(new Date(2026, 11, 23, 23, 0))).toBe('ayer');
    expect(at(new Date(2026, 11, 2, 9, 0))).toBe('2 dic');
    expect(at(new Date(2025, 0, 2, 9, 0))).toBe('2 ene 2025');
  });
  it('contador con tope', () => {
    expect(badgeLabel(7, false)).toBe('7');
    expect(badgeLabel(100, false)).toBe('99+');
    expect(badgeLabel(99, true)).toBe('99+');
    expect(bellLabel(0, false)).toBe('Notificaciones');
    expect(bellLabel(3, false)).toBe('Notificaciones, 3 sin leer');
    expect(bellLabel(150, true)).toBe('Notificaciones, más de 99 sin leer');
  });
  it('horas en pasos de 30 minutos', () => {
    expect(HALF_HOURS).toHaveLength(48);
    expect(HALF_HOURS.slice(0, 3)).toEqual(['00:00', '00:30', '01:00']);
    expect(HALF_HOURS[47]).toBe('23:30');
  });
});
