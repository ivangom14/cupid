import { EmptyState } from '@/components';
import { ConnectionError } from '@/domain/profile';

/** La demo no tiene resultados reales: no se inventan recompensas. */
export function RewardsAccountsOnly() {
  return (
    <EmptyState
      title="Las recompensas son de las cuentas"
      message="En el modo demo no hay resultados reales, así que no mostramos recompensas."
    />
  );
}

export const loadMessage = (error: unknown, fallback: string) =>
  error instanceof ConnectionError && error.kind === 'network'
    ? 'Parece que no tienes conexión. Comprueba la red y vuelve a intentarlo.'
    : fallback;
