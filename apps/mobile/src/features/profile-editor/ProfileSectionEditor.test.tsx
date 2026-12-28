import { fireEvent, screen, waitFor } from '@testing-library/react-native';
import { Alert, Platform } from 'react-native';

import { createMockRepositories } from '@/data/mock';
import type { Repositories } from '@/data/repositories';
import { renderWithProviders } from '@/test/utils';

import { ProfileSectionEditor } from './ProfileSectionEditor';
import { toProfileInput } from './formModel';
import { validValues } from './testSupport';

const mockReplace = jest.fn();
const mockBack = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({ replace: mockReplace, back: mockBack, canGoBack: () => true }),
  Redirect: () => null,
}));

jest.mock('@/features/profile-photos', () => ({ PhotoManager: () => null }));

async function seeded(): Promise<Repositories> {
  const repositories = createMockRepositories({ latencyMs: 0, persist: false });
  await repositories.me.saveProfile(toProfileInput(validValues({ bio: 'Original' })));
  return repositories;
}

const press = async (testID: string) => fireEvent.press(await screen.findByTestId(testID));
const render = (repositories: Repositories, section: string) =>
  renderWithProviders(<ProfileSectionEditor section={section} />, {
    repositories,
    roles: ['candidate'],
  });

describe('ProfileSectionEditor', () => {
  beforeEach(() => {
    mockReplace.mockClear();
    mockBack.mockClear();
  });
  afterEach(() => jest.restoreAllMocks());

  it('loads the saved profile and persists on save', async () => {
    const repositories = await seeded();
    await render(repositories, 'about');
    const bio = await screen.findByTestId('field-bio');
    expect(bio).toHaveProp('value', 'Original');
    fireEvent.changeText(bio, 'Nueva descripción');
    await press('edit-save');
    await waitFor(() => expect(mockBack).toHaveBeenCalled());
    expect((await repositories.me.getMyProfile())?.about.bio).toBe('Nueva descripción');
  });

  it('keeps the chosen interests when editing, and saves a deselection', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    await repositories.me.saveProfile(
      toProfileInput(validValues({ interests: ['travel', 'reading', 'plans'] })),
    );
    await render(repositories, 'about');
    expect(await screen.findByText('3/5')).toBeTruthy();
    for (const id of ['travel', 'reading', 'plans']) {
      expect(screen.getByTestId(`interest-${id}`)).toBeChecked();
    }
    expect(screen.getByTestId('interest-sport')).not.toBeChecked();
    await press('interest-reading');
    await press('edit-save');
    await waitFor(() => expect(mockBack).toHaveBeenCalled());
    expect((await repositories.me.getMyProfile())?.about.interests).toEqual(['travel', 'plans']);
  });

  it('has no «Preguntas» section any more', async () => {
    await render(await seeded(), 'prompts');
    expect(await screen.findByText('Esta sección no existe.')).toBeTruthy();
  });

  it('cancels without asking when nothing changed', async () => {
    const alert = jest.spyOn(Alert, 'alert');
    await render(await seeded(), 'about');
    await press('edit-cancel');
    expect(alert).not.toHaveBeenCalled();
    expect(mockBack).toHaveBeenCalled();
  });

  it('asks for confirmation on cancel with changes and discards them', async () => {
    const repositories = await seeded();
    const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);
    await render(repositories, 'about');
    fireEvent.changeText(await screen.findByTestId('field-bio'), 'Cambio sin guardar');
    await press('edit-cancel');
    expect(alert).toHaveBeenCalledTimes(1);
    expect(mockBack).not.toHaveBeenCalled();
    const buttons = alert.mock.calls[0]?.[2] ?? [];
    buttons.find((b) => b.text === 'Descartar')?.onPress?.();
    expect(mockBack).toHaveBeenCalled();
    expect((await repositories.me.getMyProfile())?.about.bio).toBe('Original');
  });

  it('uses an inline confirmation on web', async () => {
    jest.replaceProperty(Platform, 'OS', 'web');
    const alert = jest.spyOn(Alert, 'alert');
    const repositories = await seeded();
    await render(repositories, 'about');
    fireEvent.changeText(await screen.findByTestId('field-bio'), 'Cambio sin guardar');
    await press('edit-cancel');
    expect(await screen.findByTestId('edit-discard-confirm')).toBeTruthy();
    expect(alert).not.toHaveBeenCalled();
    await press('edit-keep');
    expect(screen.queryByTestId('edit-discard-confirm')).toBeNull();
    await press('edit-cancel');
    await press('edit-discard');
    expect(mockBack).toHaveBeenCalled();
    expect((await repositories.me.getMyProfile())?.about.bio).toBe('Original');
  });

  it('shows validation errors next to the field and does not save', async () => {
    const repositories = await seeded();
    await render(repositories, 'basics');
    fireEvent.changeText(await screen.findByTestId('field-firstName'), '');
    await press('edit-save');
    expect(await screen.findByText('Escribe tu nombre de pila')).toBeTruthy();
    expect(mockBack).not.toHaveBeenCalled();
    expect((await repositories.me.getMyProfile())?.basics.firstName).toBe('Lucía');
  });

  it('saves preferences through updatePreferences', async () => {
    const repositories = await seeded();
    await render(repositories, 'preferences');
    await press('pref-gender-woman');
    await press('edit-save');
    await waitFor(() => expect(mockBack).toHaveBeenCalled());
    expect((await repositories.me.getMyProfile())?.preferences?.genders).toEqual(['woman']);
  });

  it('shows an error screen for an unknown section', async () => {
    await render(await seeded(), 'nope');
    expect(await screen.findByText('Esta sección no existe.')).toBeTruthy();
  });

  it('offers to create the profile when there is none', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    await render(repositories, 'about');
    fireEvent.press(await screen.findByRole('button', { name: 'Crear mi perfil' }));
    expect(mockReplace).toHaveBeenCalledWith('/profile/setup');
  });
});
