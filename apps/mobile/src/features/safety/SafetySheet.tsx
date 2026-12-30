import type { ReactNode } from 'react';

import { AppText, Sheet } from '@/components';

interface Props {
  visible: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** Acciones principales: fijas bajo el contenido, visibles a 320×568. */
  footer?: ReactNode;
  /** Etiqueta «Demo» (acciones locales de la demostración). */
  demo?: boolean;
  testID?: string;
}

/** Hoja inferior de las acciones de seguridad (la hoja genérica con la etiqueta «Demo»). */
export function SafetySheet({ demo, ...props }: Props) {
  return (
    <Sheet
      {...props}
      titleAccessory={
        demo ? (
          <AppText variant="overline" tone="muted" testID="safety-demo-tag">
            Demo
          </AppText>
        ) : undefined
      }
    />
  );
}
