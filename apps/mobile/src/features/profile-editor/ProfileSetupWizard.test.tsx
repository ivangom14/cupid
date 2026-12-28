/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { createMockRepositories } from '@/data/mock';
import type { Repositories } from '@/data/repositories';
import { PROFILE_CATALOG, PROFILE_LIMITS, defaultPreferences } from '@/domain/profile';
import { renderWithProviders } from '@/test/utils';

import { ProfileSetupWizard } from './ProfileSetupWizard';
import { birthYearFor, pickBirthDate, pickOption, validValues } from './testSupport';

const mockReplace = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({ replace: mockReplace, back: jest.fn(), canGoBack: () => true }),
  Redirect: () => null,
}));

jest.mock('@/features/profile-photos', () => {
  const { Pressable, Text } = require('react-native');
  const { SAMPLE_PHOTO } = require('./testSupport');
  return {
    PhotoManager: ({
      photos,
      onChange,
    }: {
      photos: unknown[];
      onChange: (p: unknown[]) => void;
    }) => (
      <Pressable testID="mock-add-photo" onPress={() => onChange([...photos, SAMPLE_PHOTO])}>
        <Text>{`Añadir foto (${photos.length})`}</Text>
      </Pressable>
    ),
  };
});

const newRepos = () => createMockRepositories({ latencyMs: 0, persist: false });

const press = async (testID: string) => fireEvent.press(await screen.findByTestId(testID));
const type = async (testID: string, text: string) =>
  await fireEvent.changeText(await screen.findByTestId(testID), text);

async function fillBasics(year: number, name = 'Lucía') {
  await type('field-firstName', name);
  await pickBirthDate('1', '1', String(year));
  await type('field-city', 'Madrid');
  await press('gender-woman');
}

const renderWizard = (repositories: Repositories, roles: ('cupid' | 'candidate')[]) =>
  renderWithProviders(<ProfileSetupWizard />, { repositories, roles });

describe('ProfileSetupWizard', () => {
  beforeEach(() => mockReplace.mockClear());

  it('creates a Cupid-only profile with just step 1', async () => {
    const repositories = newRepos();
    await renderWizard(repositories, ['cupid']);
    expect(await screen.findByTestId('wizard-save')).toBeTruthy();
    expect(screen.queryByTestId('wizard-progress')).toBeNull();
    expect(screen.getByText('Perfil de prueba · solo en este dispositivo')).toBeTruthy();
    await fillBasics(birthYearFor(30));
    expect(screen.getByText('30 años (edad declarada)')).toBeTruthy();
    await press('wizard-save');
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/onboarding'));
    const saved = await repositories.me.getMyProfile();
    expect(saved?.basics.firstName).toBe('Lucía');
    expect(saved?.preferences).toBeNull();
    expect(await repositories.me.getDraft()).toBeNull();
  });

  it('precarga la fecha de nacimiento declarada en la cuenta (editable)', async () => {
    await renderWithProviders(<ProfileSetupWizard />, {
      repositories: newRepos(),
      roles: ['cupid'],
      auth: {
        status: 'signedIn',
        scope: { kind: 'account', accountId: 'acc-1' },
        account: {
          id: 'acc-1',
          email: 'a@b.co',
          emailVerified: true,
          ageStatus: 'declared',
          birthDate: '1990-03-04',
          status: 'active',
          createdAt: '2026-01-01T00:00:00Z',
          requirements: [],
          methods: { password: true, identities: [] },
          consents: [],
        },
      },
    });
    expect(await screen.findByTestId('field-birthDate-year')).toHaveAccessibilityValue({
      text: '1990',
    });
    expect(screen.getByTestId('field-birthDate-day')).toHaveAccessibilityValue({ text: '4' });
  });

  it('walks every step for someone seeking a partner and saves', async () => {
    const repositories = newRepos();
    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByLabelText('Paso 1 de 5')).toBeTruthy();
    await fillBasics(birthYearFor(30));
    await press('wizard-next');

    // Fotos
    expect(await screen.findByText('Tus fotos')).toBeTruthy();
    expect(screen.getByLabelText('Paso 2 de 5')).toBeTruthy();
    // Sin foto, Siguiente está desactivado y la ayuda dice qué falta; tocarlo enseña el error.
    expect(screen.getByTestId('wizard-next')).toBeDisabled();
    expect(screen.getByTestId('wizard-next-help')).toHaveTextContent(
      'Para continuar: añade al menos una foto para buscar pareja.',
    );
    await press('wizard-next');
    expect(await screen.findByText('Añade al menos una foto para buscar pareja')).toBeTruthy();
    await press('mock-add-photo');
    expect(screen.getByTestId('wizard-next')).toBeEnabled();
    await press('wizard-next');

    // Sobre ti
    expect(await screen.findByTestId('step-about')).toBeTruthy();
    await type('field-bio', 'Me gusta caminar.');
    // Los intereses están todos a la vista, sin categorías que desplegar.
    await fireEvent.press(screen.getByRole('checkbox', { name: 'Deporte' }));
    await press('wizard-next');

    // Preferencias (ya no hay paso «Qué buscas»)
    expect(await screen.findByText('Solo tú ves tus preferencias')).toBeTruthy();
    expect(screen.getByLabelText('Paso 4 de 5')).toBeTruthy();
    expect(screen.queryByText(/Qué buscas|Qué buscan|imprescindible/i)).toBeNull();
    expect(screen.getByTestId('wizard-next')).toBeDisabled();
    await press('pref-gender-man');
    await press('wizard-next');

    // Ya no hay paso de preguntas.
    // Vista previa
    expect(await screen.findByText('Así te verán otras personas en cupii')).toBeTruthy();
    expect(screen.getByLabelText('Paso 5 de 5')).toBeTruthy();
    expect(screen.getByTestId('preview-name').props.children).toBe('Lucía, 30');
    // Privacidad: las preferencias no salen en la vista previa; tampoco hay intención.
    expect(screen.queryByText(/Hombres|50 km|años\b.*–|Cualquier género/)).toBeNull();
    expect(screen.queryByText(/Qué busca|Relación estable|Relación seria/i)).toBeNull();
    expect(screen.queryByText('Mujer')).toBeNull();
    expect(screen.queryByText(/Solo tú ves/)).toBeNull();
    expect(screen.queryByText(new RegExp(String(birthYearFor(30))))).toBeNull();
    await press('wizard-save');

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/recommendations'));
    const saved = await repositories.me.getMyProfile();
    expect(saved?.about.interests).toEqual(['sport']);
    expect(saved).not.toHaveProperty('prompts');
    expect(saved?.preferences?.genders).toEqual(['man']);
    expect(saved?.photos).toHaveLength(1);
    expect(await repositories.me.getDraft()).toBeNull();
  });

  it('recovers the draft on the last step after remounting', async () => {
    const repositories = newRepos();
    const first = await renderWizard(repositories, ['candidate']);
    await fillBasics(birthYearFor(30));
    await press('wizard-next');
    await screen.findByText('Tus fotos');
    await waitFor(async () => expect((await repositories.me.getDraft())?.step).toBe('photos'));
    first.unmount();

    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByText('Tus fotos')).toBeTruthy();
    await press('wizard-back');
    expect(await screen.findByTestId('field-firstName')).toHaveProp('value', 'Lucía');
    expect(screen.getByTestId('field-city')).toHaveProp('value', 'Madrid');
  });

  it('autosaves what is typed without changing step', async () => {
    const repositories = newRepos();
    const first = await renderWizard(repositories, ['candidate']);
    await type('field-firstName', 'Noelia');
    await waitFor(
      async () => expect((await repositories.me.getDraft())?.values.firstName).toBe('Noelia'),
      { timeout: 3000 },
    );
    first.unmount();

    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByTestId('field-firstName')).toHaveProp('value', 'Noelia');
  });

  it('keeps the data when going back', async () => {
    await renderWizard(newRepos(), ['candidate']);
    await fillBasics(birthYearFor(30));
    await press('wizard-next');
    await press('mock-add-photo');
    await press('wizard-back');
    expect(await screen.findByTestId('field-firstName')).toHaveProp('value', 'Lucía');
    await press('wizard-next');
    expect(await screen.findByText('Añadir foto (1)')).toBeTruthy();
  });

  it('requires the first name and the birth date: Guardar is disabled, tapping shows why', async () => {
    await renderWizard(newRepos(), ['cupid']);
    const save = await screen.findByTestId('wizard-save');
    expect(save).toBeDisabled();
    expect(screen.getByTestId('wizard-next-help')).toHaveTextContent(
      'Para continuar: escribe tu nombre de pila; indica tu fecha de nacimiento.',
    );
    // Sin tocar nada no hay errores a la vista…
    expect(screen.queryByText('Escribe tu nombre de pila')).toBeNull();
    // …y tocar el botón desactivado los enseña bajo cada campo (no es un callejón sin salida).
    await fireEvent.press(save);
    expect(await screen.findByText('Escribe tu nombre de pila')).toBeTruthy();
    expect(screen.getByText('Indica tu fecha de nacimiento')).toBeTruthy();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it('shows a field error once the field has been touched', async () => {
    await renderWizard(newRepos(), ['cupid']);
    const name = await screen.findByTestId('field-firstName');
    await fireEvent.changeText(name, 'Lu');
    await fireEvent.changeText(name, '');
    expect(await screen.findByText('Escribe tu nombre de pila')).toBeTruthy();
  });

  it('requires at least one mode', async () => {
    await renderWizard(newRepos(), ['cupid']);
    await press('role-cupid');
    expect(await screen.findByText('Elige al menos un modo')).toBeTruthy();
    expect(screen.getByTestId('role-cupid')).toHaveProp('accessibilityState', {
      checked: true,
      disabled: false,
    });
  });

  it('blocks a saved draft whose minimum age is above the maximum', async () => {
    const repositories = newRepos();
    const prefs = { ...defaultPreferences(30), genders: ['man' as const], ageMin: 50, ageMax: 40 };
    await repositories.me.saveDraft({
      step: 'preferences',
      values: validValues({ preferences: prefs }),
      updatedAt: new Date().toISOString(),
    });
    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByText('Solo tú ves tus preferencias')).toBeTruthy();
    expect(screen.getByTestId('wizard-next')).toBeDisabled();
    await fireEvent.press(screen.getByTestId('wizard-next'));
    expect(await screen.findByText('La edad mínima no puede ser mayor que la máxima')).toBeTruthy();
  });

  it('shows the ten interests at once and never lets a sixth be chosen', async () => {
    const repositories = newRepos();
    await repositories.me.saveDraft({
      step: 'about',
      values: validValues({ interests: ['sport', 'music', 'travel', 'food'] }),
      updatedAt: new Date().toISOString(),
    });
    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByText('4/5')).toBeTruthy();
    expect(screen.getAllByRole('checkbox', { name: /./ }).length).toBeGreaterThanOrEqual(10);
    for (const interest of PROFILE_CATALOG.interests) {
      expect(screen.getByRole('checkbox', { name: interest.label })).toBeTruthy();
    }
    expect(screen.queryByTestId('interests-limit')).toBeNull();

    await press('interest-reading');
    expect(screen.getByText('5/5')).toBeTruthy();
    expect(screen.getByTestId('interests-limit')).toHaveTextContent(
      'Ya tienes 5. Quita alguno para elegir otro.',
    );
    expect(screen.getByTestId('interest-plans')).toBeDisabled();
    await press('interest-plans');
    expect(screen.getByTestId('interest-plans')).not.toBeChecked();
    expect(screen.getByText('5/5')).toBeTruthy();

    // Quitar uno libera el hueco.
    expect(screen.getByTestId('interest-music')).toBeEnabled();
    await press('interest-music');
    expect(screen.getByText('4/5')).toBeTruthy();
    expect(screen.getByTestId('interest-plans')).toBeEnabled();
    await press('interest-plans');
    expect(screen.getByTestId('interest-plans')).toBeChecked();
  });

  it('lets you continue without any interest, bio or job', async () => {
    const repositories = newRepos();
    await repositories.me.saveDraft({
      step: 'about',
      values: validValues({ interests: [], bio: '', occupation: '' }),
      updatedAt: new Date().toISOString(),
    });
    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByText('0/5')).toBeTruthy();
    expect(screen.getByLabelText('A qué te dedicas')).toBeTruthy();
    expect(screen.getByTestId('field-bio-counter')).toHaveTextContent(`0/${PROFILE_LIMITS.bioMax}`);
    expect(screen.getByTestId('field-occupation-counter')).toHaveTextContent(
      `0/${PROFILE_LIMITS.occupationMax}`,
    );
    expect(screen.getByTestId('wizard-next')).toBeEnabled();
    await press('wizard-next');
    expect(await screen.findByText('Solo tú ves tus preferencias')).toBeTruthy();
  });

  it('shows an inline save error when saving fails', async () => {
    const repositories = newRepos();
    repositories.me.saveProfile = jest.fn().mockRejectedValue(new Error('boom'));
    await renderWizard(repositories, ['cupid']);
    await fillBasics(birthYearFor(30));
    await press('wizard-save');
    expect(await screen.findByTestId('wizard-save-error')).toBeTruthy();
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it('"Guardar y seguir luego" saves the basics to the profile and leaves', async () => {
    const repositories = newRepos();
    await renderWizard(repositories, ['candidate']);
    await fillBasics(birthYearFor(30));
    await press('wizard-next'); // paso de fotos, aún sin fotos
    await press('wizard-save-later');
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/recommendations'));
    const saved = await repositories.me.getMyProfile();
    expect(saved?.basics.firstName).toBe('Lucía');
    expect(saved?.basics.city).toBe('Madrid');
    // El borrador sigue: al volver, el asistente continúa donde se dejó.
    expect((await repositories.me.getDraft())?.step).toBe('photos');
  });

  it('does not leave with "Guardar y seguir luego" while «Lo básico» is incomplete', async () => {
    const repositories = newRepos();
    await renderWizard(repositories, ['candidate']);
    await type('field-firstName', 'Lu');
    await pickOption('field-birthDate-day', '5');
    await press('wizard-save-later');
    expect(await screen.findByTestId('wizard-save-later-blocked')).toHaveTextContent(
      'Para seguir luego, completa antes «Lo básico»: así tu perfil no queda vacío.',
    );
    expect(mockReplace).not.toHaveBeenCalled();
    expect(await repositories.me.getMyProfile()).toBeNull();
    // Sigue en «Lo básico» con la ayuda de qué falta.
    expect(screen.getByTestId('wizard-step-title')).toHaveTextContent('Lo básico');
    expect(screen.getByTestId('wizard-next-help')).toBeTruthy();
  });

  it('does not leave with an empty profile (no name)', async () => {
    const repositories = newRepos();
    await renderWizard(repositories, ['cupid']);
    await press('wizard-save-later');
    expect(await screen.findByTestId('wizard-save-later-blocked')).toBeTruthy();
    expect(mockReplace).not.toHaveBeenCalled();
    expect(await repositories.me.getMyProfile()).toBeNull();
    // Al escribir, el aviso desaparece.
    await type('field-firstName', 'Lucía');
    expect(screen.queryByTestId('wizard-save-later-blocked')).toBeNull();
  });

  it('recovers a draft in the saved step of the five-step wizard', async () => {
    const repositories = newRepos();
    await repositories.me.saveDraft({
      step: 'preview',
      values: validValues(),
      updatedAt: new Date().toISOString(),
    });
    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByLabelText('Paso 5 de 5')).toBeTruthy();
    expect(screen.queryByText('Tus preguntas')).toBeNull();
  });

  it('never shows a step about relationship intent', async () => {
    const repositories = newRepos();
    for (const step of ['basics', 'photos', 'about', 'preferences', 'preview'] as const) {
      await repositories.me.saveDraft({
        step,
        values: validValues({
          preferences: { ...defaultPreferences(30), genders: ['man'] },
        }),
        updatedAt: new Date().toISOString(),
      });
      const view = await renderWizard(repositories, ['candidate']);
      await screen.findByTestId('wizard-step-title');
      expect(
        screen.queryByText(/Qué buscas|Qué buscan|Relación estable|Relación seria/i),
      ).toBeNull();
      view.unmount();
    }
  });

  it('preferences: several genders, exclusive "Cualquier género", slider labels', async () => {
    const repositories = newRepos();
    await repositories.me.saveDraft({
      step: 'preferences',
      values: validValues(),
      updatedAt: new Date().toISOString(),
    });
    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByText('¿A quién te gustaría conocer?')).toBeTruthy();
    expect(screen.getByText('Solo tú ves tus preferencias')).toBeTruthy();
    expect(screen.getByText(/La edad y la distancia son límites/)).toBeTruthy();
    expect(screen.queryByText(/Qué buscan|imprescindible/i)).toBeNull();
    // Valores por defecto de una persona de 30 años.
    expect(screen.getByTestId('pref-age-range-value')).toHaveTextContent('22 – 38 años');
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('50 km');

    // Nada elegido: Siguiente bloqueado.
    expect(screen.getByTestId('wizard-next')).toBeDisabled();
    await press('pref-gender-man');
    await press('pref-gender-woman');
    expect(screen.getByTestId('pref-gender-man')).toBeChecked();
    expect(screen.getByTestId('pref-gender-woman')).toBeChecked();
    expect(screen.getByTestId('wizard-next')).toBeEnabled();

    // «Cualquier género» limpia los concretos…
    await press('pref-gender-any');
    expect(screen.getByTestId('pref-gender-any')).toBeChecked();
    expect(screen.getByTestId('pref-gender-man')).not.toBeChecked();
    expect(screen.getByTestId('pref-gender-woman')).not.toBeChecked();
    expect(screen.getByTestId('wizard-next')).toBeEnabled();
    // …y elegir uno concreto lo desmarca.
    await press('pref-gender-nonbinary');
    expect(screen.getByTestId('pref-gender-any')).not.toBeChecked();
    expect(screen.getByTestId('pref-gender-nonbinary')).toBeChecked();

    // Quitar la última opción: error visible y Siguiente bloqueado.
    await press('pref-gender-nonbinary');
    expect(await screen.findByText('Elige al menos una opción')).toBeTruthy();
    expect(screen.getByTestId('wizard-next')).toBeDisabled();
  });

  it('saves "Cualquier género" as anyGender with no concrete genders', async () => {
    const repositories = newRepos();
    await repositories.me.saveDraft({
      step: 'preferences',
      values: validValues(),
      updatedAt: new Date().toISOString(),
    });
    await renderWizard(repositories, ['candidate']);
    await press('pref-gender-any');
    await press('wizard-next');
    await press('wizard-save');
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/recommendations'));
    const saved = await repositories.me.getMyProfile();
    expect(saved?.preferences?.anyGender).toBe(true);
    expect(saved?.preferences?.genders).toEqual([]);
  });

  it('distance: shows a stored value off the grid and rounds only when moved', async () => {
    const repositories = newRepos();
    await repositories.me.saveDraft({
      step: 'preferences',
      values: validValues({
        preferences: { ...defaultPreferences(30), genders: ['man'], maxDistanceKm: 52 },
      }),
      updatedAt: new Date().toISOString(),
    });
    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByTestId('pref-distance-value')).toHaveTextContent('52 km');
    await fireEvent(screen.getByTestId('pref-distance'), 'accessibilityAction', {
      nativeEvent: { actionName: 'increment' },
    });
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('55 km');
    await fireEvent(screen.getByTestId('pref-distance'), 'accessibilityAction', {
      nativeEvent: { actionName: 'decrement' },
    });
    expect(screen.getByTestId('pref-distance-value')).toHaveTextContent('50 km');
    expect(PROFILE_LIMITS.distanceStepKm).toBe(5);
  });
});

describe('ProfileSetupWizard · fecha de nacimiento', () => {
  // Solo se falsea `Date`: los temporizadores y las promesas siguen siendo reales.
  beforeEach(() => {
    mockReplace.mockClear();
    jest.useFakeTimers({
      now: new Date(2026, 5, 15, 12, 0, 0),
      doNotFake: [
        'setTimeout',
        'clearTimeout',
        'setInterval',
        'clearInterval',
        'setImmediate',
        'clearImmediate',
        'nextTick',
        'queueMicrotask',
        'requestAnimationFrame',
        'cancelAnimationFrame',
        'requestIdleCallback',
        'cancelIdleCallback',
        'performance',
        'hrtime',
      ],
    });
  });
  afterEach(() => jest.useRealTimers());

  it('keeps an impossible 31 February visible and explains it, without correcting it', async () => {
    await renderWizard(newRepos(), ['cupid']);
    await pickBirthDate('31', '1', '1990');
    expect(screen.queryByText(/Ese día no existe/)).toBeNull();
    // Cambiar el mes deja un día imposible: se conserva y se avisa (no pasa a 28 ni a 1 de marzo).
    await pickOption('field-birthDate-month', '2');
    expect(await screen.findByText('Ese día no existe en febrero de 1990')).toBeTruthy();
    expect(screen.getByTestId('field-birthDate-day')).toHaveAccessibilityValue({ text: '31' });
    expect(screen.getByTestId('field-birthDate-month')).toHaveAccessibilityValue({
      text: 'Febrero',
    });
    expect(screen.queryByText(/edad declarada/)).toBeNull();
    await type('field-firstName', 'Lucía');
    expect(screen.getByTestId('wizard-save')).toBeDisabled();
    // Arreglarlo cambiando el día quita el error.
    await pickOption('field-birthDate-day', '28');
    expect(screen.queryByText(/Ese día no existe/)).toBeNull();
    expect(screen.getByText('36 años (edad declarada)')).toBeTruthy();
    expect(screen.getByTestId('wizard-save')).toBeEnabled();
  });

  it('only offers valid days, with leap years (29 February)', async () => {
    await renderWizard(newRepos(), ['cupid']);
    await pickOption('field-birthDate-month', '2');
    await pickOption('field-birthDate-year', '2000');
    await fireEvent.press(await screen.findByTestId('field-birthDate-day'));
    expect(await screen.findByTestId('field-birthDate-day-option-29')).toBeTruthy();
    expect(screen.queryByTestId('field-birthDate-day-option-30')).toBeNull();
    await fireEvent.press(screen.getByTestId('field-birthDate-day-option-29'));
    expect(screen.queryByText(/Ese día no existe/)).toBeNull();
    expect(screen.getByText('26 años (edad declarada)')).toBeTruthy();

    // 2001 no es bisiesto: el 29 se conserva y se avisa.
    await pickOption('field-birthDate-year', '2001');
    expect(await screen.findByText('Ese día no existe en febrero de 2001')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('field-birthDate-day'));
    expect(await screen.findByTestId('field-birthDate-day-option-28')).toBeTruthy();
    expect(screen.queryByTestId('field-birthDate-day-option-30')).toBeNull();
  });

  it('under 18 is blocked with a clear message; the day they turn 18 passes', async () => {
    await renderWizard(newRepos(), ['cupid']);
    await type('field-firstName', 'Lucía');
    // Hoy es 15-06-2026: nacida el 16-06-2008 cumple 18 mañana.
    await pickBirthDate('16', '6', '2008');
    expect(await screen.findByText('Debes tener al menos 18 años para usar cupii')).toBeTruthy();
    expect(screen.getByTestId('wizard-save')).toBeDisabled();
    expect(screen.getByText('17 años (edad declarada)')).toBeTruthy();
    await pickOption('field-birthDate-day', '15');
    expect(screen.queryByText('Debes tener al menos 18 años para usar cupii')).toBeNull();
    expect(screen.getByText('18 años (edad declarada)')).toBeTruthy();
    expect(screen.getByTestId('wizard-save')).toBeEnabled();
    await fireEvent.press(screen.getByTestId('wizard-save'));
    await waitFor(() => expect(mockReplace).toHaveBeenCalled());
  });

  it('offers years from 18 to 99 years ago and never "verificada"', async () => {
    await renderWizard(newRepos(), ['cupid']);
    await fireEvent.press(await screen.findByTestId('field-birthDate-year'));
    expect(await screen.findByTestId('field-birthDate-year-option-2008')).toBeTruthy();
    expect(screen.getByTestId('field-birthDate-year-option-1927')).toBeTruthy();
    expect(screen.queryByTestId('field-birthDate-year-option-2009')).toBeNull();
    expect(screen.queryByTestId('field-birthDate-year-option-1926')).toBeNull();
    expect(screen.queryByText(/verificada/i)).toBeNull();
  });

  it('flags a stored date older than 99 years instead of hiding it', async () => {
    const repositories = newRepos();
    await repositories.me.saveDraft({
      step: 'basics',
      values: validValues({ birthDate: { day: '1', month: '1', year: '1900' } }),
      updatedAt: new Date().toISOString(),
    });
    await renderWizard(repositories, ['cupid']);
    await type('field-firstName', 'Lucía');
    expect(
      await screen.findByText('Revisa la fecha: la edad máxima admitida es 99 años'),
    ).toBeTruthy();
    expect(screen.getByTestId('field-birthDate-year')).toHaveAccessibilityValue({ text: '1900' });
  });
});
