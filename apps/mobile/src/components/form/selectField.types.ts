export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

export interface SelectFieldProps {
  label: string;
  /** `null` = sin elegir (se muestra `placeholder`). */
  value: string | null;
  options: readonly SelectOption[];
  placeholder: string;
  onChange: (value: string) => void;
  error?: string | null;
  /** Borde de error sin mensaje propio (el mensaje lo muestra un grupo de campos). */
  invalid?: boolean;
  /** Oculta la etiqueta visible (sigue siendo el nombre accesible), p. ej. en filas compactas. */
  hideLabel?: boolean;
  testID: string;
}
