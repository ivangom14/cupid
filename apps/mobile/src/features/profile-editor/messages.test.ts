import type { ValidationCode } from '@/domain/profile';

import { errorMessage } from './messages';

// `Record` obliga a listar todos los códigos: si el contrato añade uno, esto no compila.
const CODES: Record<ValidationCode, true> = {
  required: true,
  too_short: true,
  too_long: true,
  invalid_format: true,
  invalid_date: true,
  future_date: true,
  underage: true,
  too_old: true,
  unknown_option: true,
  duplicate: true,
  too_many: true,
  exclusive_conflict: true,
  invalid_range: true,
  out_of_range: true,
  unsupported_type: true,
  file_too_large: true,
  too_small: true,
  conflict: true,
  invalid_crop: true,
  invalid_image: true,
  dimensions_too_large: true,
  invalid_aspect: true,
};

describe('errorMessage', () => {
  it.each(Object.keys(CODES) as ValidationCode[])('translates %s to Spanish text', (code) => {
    const message = errorMessage(code);
    expect(message.length).toBeGreaterThan(5);
    expect(message).not.toBe(code);
    expect(message).not.toMatch(/_/);
  });

  it('is specific for the main fields', () => {
    expect(errorMessage('underage', 'basics.birthDate')).toBe(
      'Debes tener al menos 18 años para usar cupii',
    );
    expect(errorMessage('required', 'basics.firstName')).toBe('Escribe tu nombre de pila');
    expect(errorMessage('invalid_range', 'preferences.ageMin')).toBe(
      'La edad mínima no puede ser mayor que la máxima',
    );
    expect(errorMessage('too_many', 'about.interests')).toBe('Puedes elegir hasta 10 intereses');
  });
});
