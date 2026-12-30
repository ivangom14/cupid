import type { ModeChoice, Role } from './types';

export type TabName = 'cupid' | 'recommendations' | 'messages' | 'reputation' | 'profile';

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
  // «Mensajes» (Fase 9) aparece para quien busca pareja, junto a «Para ti»: solo hay chat entre matches.
  if (roles.includes('candidate')) tabs.push('recommendations', 'messages');
  // «Logros» (Fase 10, R3): reputación, insignias y clasificación, el aliciente de quien es Cupido.
  if (roles.includes('cupid')) tabs.push('reputation');
  tabs.push('profile');
  return tabs;
}

export function isRole(value: unknown): value is Role {
  return value === 'cupid' || value === 'candidate';
}

export function firstAllowedTab(roles: readonly Role[]): TabName {
  return allowedTabs(roles)[0] ?? 'profile';
}

const ROLE_ORDER: readonly Role[] = ['cupid', 'candidate'];

/** Activa/desactiva un rol de forma independiente. Devuelve null si quedaría sin roles. */
export function toggleRole(roles: readonly Role[], role: Role, enabled: boolean): Role[] | null {
  const next = ROLE_ORDER.filter((r) => (r === role ? enabled : roles.includes(r)));
  return next.length > 0 ? next : null;
}
