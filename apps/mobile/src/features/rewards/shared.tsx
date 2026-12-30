import { EmptyState } from '@/components';
import { ConnectionError } from '@/domain/profile';

/** Sin repositorio de recompensas (no ocurre en la app): nunca se inventan recompensas. */
export function RewardsAccountsOnly() {
  return (
    <EmptyState
      title="No disponible ahora"
      message="No podemos mostrar tus recompensas en este momento. Inténtalo de nuevo más tarde."
    />
  );
}

export const loadMessage = (error: unknown, fallback: string) =>
  error instanceof ConnectionError && error.kind === 'network'
    ? 'Parece que no tienes conexión. Comprueba la red y vuelve a intentarlo.'
    : fallback;
