// Puente entre el sistema push y la app (Fase 12): registro del dispositivo, avisos en primer plano
// y apertura desde un push. Solo en cuentas listas; en la demo no hace nada.
import { useQueryClient } from '@tanstack/react-query';
import { usePathname, useRouter } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';

import { useRepositories } from '@/data/DataSourceProvider';
import { resolveAuthRoute } from '@/domain/auth';
import { parsePushData, targetRoute } from '@/domain/notifications';
import { invalidateNotifications, refreshUnread } from '@/features/notifications/hooks';
import { useAuth } from '@/session/authContext';
import { useSession } from '@/session/SessionProvider';

import {
  installForegroundHandler,
  onReceived,
  onResponse,
  onTokenRotated,
  takeInitialResponse,
  type PushResponse,
} from './native';
import { forgetRegistration, syncDevice } from './registration';

export function PushBridge(): null {
  const repo = useRepositories().notifications;
  const { status, account } = useAuth();
  const { ready, roles } = useSession();
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();
  const accountReady = resolveAuthRoute(status, account) === 'app';
  const accountId = accountReady && repo ? (account?.id ?? null) : null;

  // La apertura desde un push espera a que la cuenta esté lista; sin sesión se descarta.
  const [pending, setPending] = useState<PushResponse | null>(null);
  const handled = useRef(new Set<string>());
  const consumed = useRef<string | null>(null);
  const receive = useCallback((response: PushResponse) => {
    if (handled.current.has(response.id)) return;
    handled.current.add(response.id);
    setPending(response);
  }, []);

  useEffect(() => {
    installForegroundHandler();
    const received = onReceived(() => invalidateNotifications(queryClient));
    const responses = onResponse(receive);
    void takeInitialResponse()
      .then((response) => response && receive(response))
      .catch(() => undefined);
    return () => {
      received.remove();
      responses.remove();
    };
  }, [queryClient, receive]);

  useEffect(() => {
    if (!pending || consumed.current === pending.id) return;
    if (
      status === 'signedOut' ||
      status === 'demo' ||
      status === 'expired' ||
      status === 'disabled'
    ) {
      consumed.current = pending.id;
      return;
    }
    if (!repo || !accountId || !ready) return;
    consumed.current = pending.id;
    const data = parsePushData(pending.data);
    if (!data) {
      router.push('/notifications');
      return;
    }
    if (data.nid) {
      void repo
        .markRead(data.nid)
        .catch(() => undefined)
        .finally(() => invalidateNotifications(queryClient));
    }
    const route = targetRoute(data.target, roles);
    router.push(route ?? '/notifications');
  }, [pending, status, repo, accountId, ready, roles, router, queryClient]);

  useEffect(() => {
    if (!repo || !accountId) return;
    void syncDevice(repo, accountId);
    const state = AppState.addEventListener('change', (next) => {
      if (next === 'active') void syncDevice(repo, accountId);
    });
    // Solo si el token del dispositivo cambia de verdad (pedir el de Expo puede volver a avisar).
    let last: string | null = null;
    const rotated = onTokenRotated((token) => {
      if (token === last) return;
      last = token;
      void syncDevice(repo, accountId);
    });
    return () => {
      state.remove();
      rotated.remove();
      forgetRegistration();
    };
  }, [repo, accountId]);

  // Al cambiar de pantalla se actualiza el contador si está obsoleto.
  useEffect(() => {
    if (accountId) refreshUnread(queryClient);
  }, [pathname, accountId, queryClient]);

  return null;
}
