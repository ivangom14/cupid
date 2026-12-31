import { TextField } from '@/components';
import { cleanPhoneInput } from '@/domain/auth';

interface Props {
  value: string;
  onChange: (value: string) => void;
  error?: string | null;
}

/** Campo del número de móvil (sin prefijo; el país se elige aparte). */
export function PhoneNumberField({ value, onChange, error }: Props) {
  return (
    <TextField
      label="Número de móvil"
      value={value}
      onChangeText={(t) => onChange(cleanPhoneInput(t))}
      keyboardType="phone-pad"
      autoComplete="tel"
      textContentType="telephoneNumber"
      error={error}
      testID="phone-input"
    />
  );
}
