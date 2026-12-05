import type { ModeChoice, Role } from './types';

export type TabName = 'cupid' | 'recommendations' | 'profile';

export const MODE_CHOICES: readonly ModeChoice[] = ['cupid', 'candidate', 'both'];

export function rolesFromChoice(choice: ModeChoice): Role[] {
  switch (choice) {
    case 'cupid':
      return ['cupid'];
    case 'candidate':
      return ['candidate'];
    case 'both':
      return ['cupid', 'candidate'];
  }
}

/** Returns null when roles are empty/invalid (no choice has been made yet). */
export function choiceFromRoles(roles: readonly Role[]): ModeChoice | null {
  const cupid = roles.includes('cupid');
  const candidate = roles.includes('candidate');
  if (cupid && candidate) return 'both';
  if (cupid) return 'cupid';
  if (candidate) return 'candidate';
  return null;
}

export function allowedTabs(roles: readonly Role[]): TabName[] {
  const tabs: TabName[] = [];
  if (roles.includes('cupid')) tabs.push('cupid');
  if (roles.includes('candidate')) tabs.push('recommendations');
  tabs.push('profile');
  return tabs;
}

export function isRole(value: unknown): value is Role {
  return value === 'cupid' || value === 'candidate';
}

export function firstAllowedTab(roles: readonly Role[]): TabName {
  return allowedTabs(roles)[0] ?? 'profile';
}
