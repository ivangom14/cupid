import { AssignmentScreen } from './AssignmentScreen';

interface Props {
  /** false cuando la pestaña no está en primer plano: desactiva los atajos de teclado. */
  active?: boolean;
}

/**
 * Modo Cupido: siempre las asignaciones del servidor. La baraja local de la demo se retiró en la
 * Fase 14 (ADR 0032); no hay parejas ficticias en la app.
 */
export function CupidScreen({ active = true }: Props) {
  return <AssignmentScreen active={active} />;
}
