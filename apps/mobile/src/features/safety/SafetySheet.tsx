import type { ReactNode } from 'react';

import { Sheet } from '@/components';

interface Props {
  visible: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** Acciones principales: fijas bajo el contenido, visibles a 320×568. */
  footer?: ReactNode;
  testID?: string;
}

/** Hoja inferior de las acciones de seguridad. */
export function SafetySheet(props: Props) {
  return <Sheet {...props} />;
}
