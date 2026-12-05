import { allowedTabs, choiceFromRoles, firstAllowedTab, rolesFromChoice } from './roles';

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
    expect(allowedTabs(['cupid'])).toEqual(['cupid', 'profile']);
    expect(allowedTabs(['candidate'])).toEqual(['recommendations', 'profile']);
    expect(allowedTabs(['cupid', 'candidate'])).toEqual(['cupid', 'recommendations', 'profile']);
    expect(allowedTabs([])).toEqual(['profile']);
  });

  it('picks the first allowed tab', () => {
    expect(firstAllowedTab(['candidate'])).toBe('recommendations');
    expect(firstAllowedTab(['cupid', 'candidate'])).toBe('cupid');
  });
});
