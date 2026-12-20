import { Redirect } from 'expo-router';
import type { ReactNode } from 'react';

import { LoadingState, Screen } from '@/components';
import { resolveAuthRoute, type AuthRoute } from '@/domain/auth';
import { SuspensionGuard } from '@/features/safety/SuspendedScreen';
import { useAuth } from '@/session/authContext';

/**
 * Deja pasar solo si la ruta lógica actual está en `allow`; si no, vuelve a `/` (que decide a dónde
 * ir). Mientras se restaura la sesión muestra la carga.
 */
export function AuthGate({
  allow,
  children,
}: {
  allow: readonly AuthRoute[];
  children: ReactNode;
}) {
  const { status, account } = useAuth();
  const route = resolveAuthRoute(status, account);
  if (route === 'loading') {
    return (
      <Screen>
        <LoadingState />
      </Screen>
    );
  }
  if (!allow.includes(route)) return <Redirect href="/" />;
  return <>{children}</>;
}

/**
 * Protege las rutas de la app: solo con acceso completo (cuenta lista o demo). Una cuenta suspendida
 * (Fase 8) ve la pantalla de suspensión en lugar de la app.
 */
export function AppGate({ children }: { children: ReactNode }) {
  return (
    <AuthGate allow={['app']}>
      <SuspensionGuard>{children}</SuspensionGuard>
    </AuthGate>
  );
}

/** Rutas de cuenta: requieren sesión real, aunque haya requisitos pendientes. */
export function AccountGate({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  if (status === 'loading') {
    return (
      <Screen>
        <LoadingState />
      </Screen>
    );
  }
  if (status !== 'signedIn') return <Redirect href="/" />;
  return <>{children}</>;
}
