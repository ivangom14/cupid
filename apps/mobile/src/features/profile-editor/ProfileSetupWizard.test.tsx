/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { createMockRepositories } from '@/data/mock';
import type { Repositories } from '@/data/repositories';
import { defaultPreferences } from '@/domain/profile';
import { renderWithProviders } from '@/test/utils';

import { ProfileSetupWizard } from './ProfileSetupWizard';
import { birthYearFor, validValues } from './testSupport';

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
  fireEvent.changeText(await screen.findByTestId(testID), text);

async function fillBasics(year: number, name = 'Lucía') {
  await type('field-firstName', name);
  await type('field-birthDate-day', '1');
  await type('field-birthDate-month', '1');
  await type('field-birthDate-year', String(year));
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

  it('walks every step for someone seeking a partner and saves', async () => {
    const repositories = newRepos();
    await renderWizard(repositories, ['candidate']);
    await fillBasics(birthYearFor(30));
    await press('wizard-next');

    // Fotos
    expect(await screen.findByText('Tus fotos')).toBeTruthy();
    await press('wizard-next');
    expect(await screen.findByText('Añade al menos una foto para buscar pareja')).toBeTruthy();
    await press('mock-add-photo');
    await press('wizard-next');

    // Sobre ti
    expect(await screen.findByTestId('step-about')).toBeTruthy();
    await type('field-bio', 'Me gusta caminar.');
    fireEvent.press(screen.getByRole('button', { name: 'Deporte' }));
    await press('interest-running');
    await press('wizard-next');

    // Qué buscas
    await press('intent-long_term');
    await press('wizard-next');

    // Preferencias
    expect(await screen.findByText('Solo tú ves tus preferencias')).toBeTruthy();
    await press('pref-gender-man');
    await press('wizard-next');

    // Preguntas
    await press('prompt-add-sunday');
    await type('prompt-answer-sunday', 'Paseo y café');
    await press('wizard-next');

    // Vista previa
    expect(await screen.findByText('Así te verán otras personas en cupii')).toBeTruthy();
    expect(screen.getByTestId('preview-name').props.children).toBe('Lucía, 30');
    expect(screen.queryByText('Mujer')).toBeNull();
    expect(screen.queryByText(/Solo tú ves/)).toBeNull();
    expect(screen.queryByText(new RegExp(String(birthYearFor(30))))).toBeNull();
    await press('wizard-save');

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/recommendations'));
    const saved = await repositories.me.getMyProfile();
    expect(saved?.about.interests).toEqual(['running']);
    expect(saved?.prompts).toEqual([{ questionId: 'sunday', answer: 'Paseo y café' }]);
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

  it('blocks 17-year-olds with a message and lets 18-year-olds through', async () => {
    await renderWizard(newRepos(), ['cupid']);
    await fillBasics(birthYearFor(17));
    await press('wizard-save');
    expect(await screen.findByText('Debes tener al menos 18 años para usar cupii')).toBeTruthy();
    expect(mockReplace).not.toHaveBeenCalled();
    await type('field-birthDate-year', String(birthYearFor(18)));
    expect(screen.queryByText('Debes tener al menos 18 años para usar cupii')).toBeNull();
    await press('wizard-save');
    await waitFor(() => expect(mockReplace).toHaveBeenCalled());
  });

  it('requires the first name', async () => {
    await renderWizard(newRepos(), ['cupid']);
    await press('wizard-save');
    expect(await screen.findByText('Escribe tu nombre de pila')).toBeTruthy();
    expect(screen.getByText('Indica tu fecha de nacimiento')).toBeTruthy();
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

  it('shows an error when minimum age is above maximum', async () => {
    const repositories = newRepos();
    const prefs = { ...defaultPreferences(30), genders: ['man' as const], ageMin: 50, ageMax: 40 };
    await repositories.me.saveDraft({
      step: 'preferences',
      values: validValues({ preferences: prefs }),
      updatedAt: new Date().toISOString(),
    });
    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByText('Solo tú ves tus preferencias')).toBeTruthy();
    await press('wizard-next');
    expect(await screen.findByText('La edad mínima no puede ser mayor que la máxima')).toBeTruthy();
    expect(screen.getByText('Solo tú ves tus preferencias')).toBeTruthy();
  });

  it('limits interests to 10, traits to 3 and keeps lifestyle groups exclusive', async () => {
    const repositories = newRepos();
    await repositories.me.saveDraft({
      step: 'about',
      values: validValues({
        interests: [
          'running',
          'cycling',
          'swimming',
          'padel',
          'football',
          'yoga',
          'skating',
          'climbing',
          'gym',
          'surfing',
        ],
        traits: ['calm', 'humor', 'empathy'],
      }),
      updatedAt: new Date().toISOString(),
    });
    await renderWizard(repositories, ['candidate']);
    expect(await screen.findByText('10/10')).toBeTruthy();
    fireEvent.press(screen.getByRole('button', { name: 'Música' }));
    await press('interest-guitar');
    expect(await screen.findByTestId('interests-limit')).toBeTruthy();
    expect(screen.getByText('10/10')).toBeTruthy();
    expect(screen.getByTestId('interest-guitar')).not.toBeSelected();

    await press('trait-curiosity');
    expect(await screen.findByTestId('traits-limit')).toBeTruthy();
    expect(screen.getByTestId('trait-curiosity')).not.toBeSelected();

    await press('lifestyle-early_bird');
    await press('lifestyle-night_owl');
    expect(screen.getByTestId('lifestyle-night_owl')).toBeSelected();
    expect(screen.getByTestId('lifestyle-early_bird')).not.toBeSelected();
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

  it('saves the draft and leaves with "Guardar y seguir luego"', async () => {
    const repositories = newRepos();
    await renderWizard(repositories, ['cupid']);
    await type('field-firstName', 'Lucía');
    await press('wizard-save-later');
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/cupid'));
    expect((await repositories.me.getDraft())?.values.firstName).toBe('Lucía');
  });
});
