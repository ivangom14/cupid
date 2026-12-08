import type { FieldError, ProfileFormValues } from '@/domain/profile';

/** Propiedades comunes de todos los pasos (los reutilizan el asistente y la edición por secciones). */
export interface StepProps {
  values: ProfileFormValues;
  onChange: (patch: Partial<ProfileFormValues>) => void;
  errors: readonly FieldError[];
  today: Date;
}
