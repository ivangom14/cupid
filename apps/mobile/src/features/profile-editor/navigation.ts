import { Alert, Platform } from 'react-native';

import type { Role } from '@/domain';
import type { RoleFlags } from '@/domain/profile';

interface RouterLike {
  back: () => void;
  canGoBack: () => boolean;
  replace: (href: string) => void;
}

/** Vuelve a la pantalla anterior o, si no hay historial (web, enlace directo), a la raíz. */
export function leave(router: RouterLike): void {
  if (router.canGoBack()) router.back();
  else router.replace('/');
}

export function rolesFromFlags(flags: RoleFlags): Role[] {
  return [
    ...(flags.cupid ? (['cupid'] as const) : []),
    ...(flags.seeking ? (['candidate'] as const) : []),
  ];
}

/**
 * Pide confirmación para descartar cambios. En nativo usa `Alert`; en web devuelve false para que
 * la pantalla muestre su confirmación en línea.
 */
export function confirmDiscardNative(onDiscard: () => void): boolean {
  if (Platform.OS === 'web') return false;
  Alert.alert('¿Descartar los cambios?', 'Los cambios sin guardar se perderán.', [
    { text: 'Seguir editando', style: 'cancel' },
    { text: 'Descartar', style: 'destructive', onPress: onDiscard },
  ]);
  return true;
}
