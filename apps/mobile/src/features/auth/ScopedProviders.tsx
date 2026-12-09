import { useQueryClient } from '@tanstack/react-query';
import { useRef, type ReactNode } from 'react';

import { DataSourceProvider } from '@/data/DataSourceProvider';
import { useAuth } from '@/session/authContext';
import { SessionProvider } from '@/session/SessionProvider';

/**
 * Datos y sesión locales viven en el ámbito de la cuenta (o de la demo) que da `useAuth`. Al cambiar
 * de ámbito se vacía la caché global de TanStack Query: nada de otra cuenta puede quedar visible.
 */
export function ScopedProviders({ children }: { children: ReactNode }) {
  const { scope } = useAuth();
  const queryClient = useQueryClient();
  const scopeKey = scope ? (scope.kind === 'account' ? scope.accountId : 'demo') : null;
  const previous = useRef(scopeKey);
  // Se vacía durante el render (antes de que los hijos lean la caché): con un `useEffect` los hijos
  // pintarían un fotograma con las consultas de la cuenta anterior (p. ej. `staleTime: Infinity`).
  // Es idempotente (solo ante un cambio real de ámbito) y no depende de nada externo mutable.
  if (previous.current !== scopeKey) {
    previous.current = scopeKey;
    queryClient.clear();
  }
  return (
    <DataSourceProvider scope={scope}>
      <SessionProvider scope={scope}>{children}</SessionProvider>
    </DataSourceProvider>
  );
}
