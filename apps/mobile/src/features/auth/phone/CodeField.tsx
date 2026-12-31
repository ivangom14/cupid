import { Platform } from 'react-native';

import { TextField } from '@/components';
import { CODE_LENGTH, cleanCode, isCompleteCode } from '@/domain/auth';

interface Props {
  value: string;
  onChange: (value: string) => void;
  /** Se ha intentado enviar: muestra el aviso si el código está incompleto. */
  attempted: boolean;
}

/** Código de un solo uso recibido por SMS. */
export function CodeField({ value, onChange, attempted }: Props) {
  return (
    <TextField
      label="Código"
      value={value}
      onChangeText={(t) => onChange(cleanCode(t))}
      keyboardType="number-pad"
      autoComplete={Platform.OS === 'web' ? 'one-time-code' : 'sms-otp'}
      textContentType="oneTimeCode"
      maxLength={CODE_LENGTH}
      error={
        attempted && !isCompleteCode(value)
          ? `Escribe los ${CODE_LENGTH} dígitos del código.`
          : null
      }
      testID="phone-code"
    />
  );
}
