import type { RoleFlags, WizardStepId } from '@/domain/profile';

import { AboutStep } from './AboutStep';
import { BasicsStep } from './BasicsStep';
import { PhotosStep } from './PhotosStep';
import { PreferencesStep } from './PreferencesStep';
import { PreviewStep } from './PreviewStep';
import { PromptsStep } from './PromptsStep';
import type { StepProps } from './types';

interface Props extends StepProps {
  step: WizardStepId;
  /** Roles en el asistente; en la edición por secciones no se pasan (los modos se gestionan en «Mis modos»). */
  flags?: RoleFlags;
  seeking?: boolean;
  onRoleChange?: (role: 'cupid' | 'seeking', enabled: boolean) => void;
  rolesError?: string | null;
  /** Cuentas: fecha de nacimiento de solo lectura (de la cuenta). */
  birthDateReadOnly?: boolean;
  /** Cuentas: el género solo se pide a quien busca pareja. */
  showGender?: boolean;
}

/** Cuerpo de un paso; lo comparten el asistente y la edición por secciones. */
export function StepContent({
  step,
  flags,
  onRoleChange,
  rolesError,
  seeking,
  birthDateReadOnly,
  showGender,
  ...common
}: Props) {
  switch (step) {
    case 'basics':
      return (
        <BasicsStep
          {...common}
          roles={flags}
          onRoleChange={onRoleChange}
          rolesError={rolesError}
          birthDateReadOnly={birthDateReadOnly}
          showGender={showGender}
        />
      );
    case 'photos':
      return <PhotosStep {...common} seeking={seeking ?? flags?.seeking ?? false} />;
    case 'about':
      return <AboutStep {...common} />;
    case 'preferences':
      return <PreferencesStep {...common} />;
    case 'prompts':
      return <PromptsStep {...common} />;
    case 'preview':
      return <PreviewStep {...common} />;
  }
}
