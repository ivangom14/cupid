import { focusManager, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, type ReactNode } from 'react';
import { AppState, Platform } from 'react-native';

import { useSafetySignals } from '@/features/safety/hooks';
import { DataSourceProvider } from '@/data/DataSourceProvider';
import { resolveAuthRoute } from '@/domain/auth';
import { useAuth } from '@/session/authContext';
import { SessionProvider } from '@/session/SessionProvider';

/**
 * Datos y sesión locales viven en el ámbito de la cuenta (o de la demo) que da `useAuth`. Al cambiar
 * de ámbito se vacía la caché global de TanStack Query: nada de otra cuenta puede quedar visible.
 */
export function ScopedProviders({ children }: { children: ReactNode }) {
  const { scope, status, account } = useAuth();
  // Con requisitos pendientes (correo, documentos, edad) la API aún rechaza `/me/*`.
  const accountReady = resolveAuthRoute(status, account) === 'app';
  const queryClient = useQueryClient();
  const scopeKey = scope ? (scope.kind === 'account' ? scope.accountId : 'demo') : null;
  const previous = useRef(scopeKey);
  // Se vacía durante el render (antes de que los hijos lean la caché): con un `useEffect` los hijos
  // pintarían un fotograma con las consultas de la cuenta anterior (p. ej. `staleTime: Infinity`).
  // Es idempotente (solo ante un cambio real de ámbito) y no depende de nada externo mutable.
  if (previous.current !== scopeKey) {
    previous.current = scopeKey;
    // Se cancelan las consultas en vuelo y se vacía la caché: una respuesta tardía de la cuenta
    // anterior no puede acabar en la nueva.
    void queryClient.cancelQueries();
    queryClient.clear();
  }
  // Un 403 `account_suspended` / `capability_restricted` de cualquier ruta actualiza el estado real.
  useSafetySignals();
  // Al volver la app a primer plano se recargan los datos obsoletos (en web lo hace el navegador).
  useEffect(() => {
    if (Platform.OS === 'web') return;
    const subscription = AppState.addEventListener('change', (state) => {
      focusManager.setFocused(state === 'active');
    });
    return () => subscription.remove();
  }, []);
  return (
    <DataSourceProvider scope={scope}>
      <SessionProvider scope={scope} accountReady={accountReady}>
        {children}
      </SessionProvider>
    </DataSourceProvider>
  );
}
