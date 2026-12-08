import { fireEvent, screen } from '@testing-library/react-native';

import { emptyFormValues, type MyPhoto, type ProfileFormValues } from '@/domain/profile';

export const SAMPLE_PHOTO: MyPhoto = {
  id: 'photo-1',
  ref: { kind: 'device', uri: 'file:///sample-1.jpg' },
  source: { uri: 'file:///sample-1.jpg' },
  width: 800,
  height: 1000,
  mimeType: 'image/jpeg',
  byteSize: null,
  processingStatus: 'ready',
  moderationStatus: 'approved',
};

/** Año de nacimiento para tener `age` años hoy (nacido el 1 de enero: ya los cumplió este año). */
export const birthYearFor = (age: number) => new Date().getFullYear() - age;

/** Valores válidos de quien busca pareja (edad declarada de 30 años). */
export function validValues(overrides: Partial<ProfileFormValues> = {}): ProfileFormValues {
  return {
    ...emptyFormValues(),
    firstName: 'Lucía',
    birthDate: { day: '1', month: '1', year: String(birthYearFor(30)) },
    city: 'Madrid',
    gender: 'woman',
    photos: [SAMPLE_PHOTO],
    ...overrides,
  };
}

/** Elige una opción de un `SelectField` nativo (abre la hoja y pulsa la opción). */
export async function pickOption(testID: string, value: string) {
  await fireEvent.press(await screen.findByTestId(testID));
  await fireEvent.press(await screen.findByTestId(`${testID}-option-${value}`));
}

/** Rellena los tres selectores de la fecha de nacimiento. */
export async function pickBirthDate(day: string, month: string, year: string) {
  await pickOption('field-birthDate-day', day);
  await pickOption('field-birthDate-month', month);
  await pickOption('field-birthDate-year', year);
}
