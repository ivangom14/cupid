import {
  allowedTabs,
  choiceFromRoles,
  firstAllowedTab,
  rolesFromChoice,
  toggleRole,
} from './roles';

describe('role rules', () => {
  it('maps choices to roles', () => {
    expect(rolesFromChoice('cupid')).toEqual(['cupid']);
    expect(rolesFromChoice('candidate')).toEqual(['candidate']);
    expect(rolesFromChoice('both')).toEqual(['cupid', 'candidate']);
  });

  it('round-trips choice -> roles -> choice', () => {
    for (const c of ['cupid', 'candidate', 'both'] as const) {
      expect(choiceFromRoles(rolesFromChoice(c))).toBe(c);
    }
  });

  it('returns null for empty roles and never produces empty roles from a choice', () => {
    expect(choiceFromRoles([])).toBeNull();
    for (const c of ['cupid', 'candidate', 'both'] as const) {
      expect(rolesFromChoice(c).length).toBeGreaterThan(0);
    }
  });

  it('filters tabs by role, profile always present', () => {
    // «Ranking» (Fase 10) es solo de quien es Cupido.
    expect(allowedTabs(['cupid'])).toEqual(['cupid', 'reputation', 'profile']);
    expect(allowedTabs(['candidate'])).toEqual(['recommendations', 'messages', 'profile']);
    expect(allowedTabs(['cupid', 'candidate'])).toEqual([
      'cupid',
      'recommendations',
      'messages',
      'reputation',
      'profile',
    ]);
    expect(allowedTabs([])).toEqual(['profile']);
  });

  it('picks the first allowed tab', () => {
    expect(firstAllowedTab(['candidate'])).toBe('recommendations');
    expect(firstAllowedTab(['cupid', 'candidate'])).toBe('cupid');
  });
});

describe('toggleRole', () => {
  it('adds a role keeping a stable order', () => {
    expect(toggleRole(['candidate'], 'cupid', true)).toEqual(['cupid', 'candidate']);
    expect(toggleRole(['cupid'], 'candidate', true)).toEqual(['cupid', 'candidate']);
  });

  it('removes a role', () => {
    expect(toggleRole(['cupid', 'candidate'], 'cupid', false)).toEqual(['candidate']);
  });

  it('returns null when it would leave no roles', () => {
    expect(toggleRole(['cupid'], 'cupid', false)).toBeNull();
    expect(toggleRole([], 'cupid', false)).toBeNull();
  });

  it('is idempotent', () => {
    expect(toggleRole(['cupid'], 'cupid', true)).toEqual(['cupid']);
  });
});
