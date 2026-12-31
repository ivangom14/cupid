import { countryOf, flagOf, searchCountries, supportedCountries } from './countries';
import { cleanPhoneInput, isPlausiblePhone, maskPhone } from './phone';

describe('teléfono (solo presentación y UX)', () => {
  it('limpia la entrada y valida por longitud', () => {
    expect(cleanPhoneInput('+34 612-34a5 (678)+')).toBe('+34 612-345 (678)');
    expect(isPlausiblePhone('612 345 678')).toBe(true);
    expect(isPlausiblePhone('123')).toBe(false);
    expect(isPlausiblePhone('1234567890123456')).toBe(false);
  });

  it('enmascara dejando las tres últimas cifras', () => {
    expect(maskPhone('612 345 678', '+34')).toBe('+34\u00a0•••\u00a0•••\u00a0678');
    expect(maskPhone('+33612345678', '+34')).toBe('•••\u00a0•••\u00a0678');
  });

  it('países admitidos con España primero; búsqueda sin acentos y por prefijo', () => {
    const list = supportedCountries(['DE', 'MX', 'ES', 'ZZ']);
    expect(list.map((c) => c.code)).toEqual(['ES', 'DE', 'MX']);
    expect(searchCountries(list, 'mex').map((c) => c.code)).toEqual(['MX']);
    expect(searchCountries(list, '+49').map((c) => c.code)).toEqual(['DE']);
    expect(supportedCountries([]).map((c) => c.code)).toEqual(['ES']);
    expect(countryOf('??').code).toBe('ES');
    expect(flagOf('ES')).toBe('🇪🇸');
  });
});
