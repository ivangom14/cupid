// Estado del push «en este dispositivo» para Preferencias y la tarjeta contextual.
import { useCallback, useEffect, useState } from 'react';
import { AppState } from 'react-native';

import type { NotificationsRepository } from '@/data/repositories';

import {
  canUseNative,
  getPermission,
  pushSupport,
  requestPermission,
  type PermissionState,
} from './native';
import { syncDevice } from './registration';

export function useDevicePush(repo: NotificationsRepository | undefined, accountId: string | null) {
  const support = pushSupport();
  const [state, setState] = useState<PermissionState | null>(null);

  const refresh = useCallback(() => {
    if (!canUseNative()) return;
    void getPermission().then(setState, () => setState(null));
  }, []);

  useEffect(() => {
    refresh();
    const sub = AppState.addEventListener('change', (next) => {
      if (next === 'active') refresh();
    });
    return () => sub.remove();
  }, [refresh]);

  /** Solo tras una pulsación que ya explicó para qué sirve. */
  const activate = useCallback(async () => {
    if (support !== 'supported') return;
    try {
      const next = await requestPermission();
      setState(next);
      if (repo && accountId) await syncDevice(repo, accountId);
    } catch {
      refresh();
    }
  }, [support, repo, accountId, refresh]);

  return { support, state, activate };
}
