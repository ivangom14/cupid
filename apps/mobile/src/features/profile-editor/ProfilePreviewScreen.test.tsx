import { screen } from '@testing-library/react-native';

import { createMockRepositories } from '@/data/mock';
import { renderWithProviders } from '@/test/utils';

import { ProfilePreviewScreen } from './ProfilePreviewScreen';
import { toProfileInput } from './formModel';
import { birthYearFor, validValues } from './testSupport';

jest.mock('expo-router', () => ({
  useRouter: () => ({ replace: jest.fn(), back: jest.fn(), canGoBack: () => true }),
  Redirect: () => null,
}));

describe('ProfilePreviewScreen', () => {
  it('shows the public view without birth date, gender or preferences', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    await repositories.me.saveProfile(toProfileInput(validValues({ bio: 'Hola' })));
    await repositories.me.updatePreferences({
      genders: ['man'],
      ageMin: 25,
      ageMax: 40,
      maxDistanceKm: 50,
      intents: [],
      strict: { age: true, distance: false, intent: false },
    });
    await renderWithProviders(<ProfilePreviewScreen />, { repositories, roles: ['candidate'] });
    expect(await screen.findByTestId('profile-detail-sheet')).toBeTruthy();
    expect(screen.getByText('Vista previa · así te ven')).toBeTruthy();
    expect(screen.getAllByText(/Lucía/).length).toBeGreaterThan(0);
    expect(screen.queryByText(new RegExp(String(birthYearFor(30))))).toBeNull();
    expect(screen.queryByText('Mujer')).toBeNull();
    expect(screen.queryByText(/preferencias/i)).toBeNull();
  });

  it('shows an empty state with a call to action when there is no profile', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    await renderWithProviders(<ProfilePreviewScreen />, { repositories, roles: ['cupid'] });
    expect(await screen.findByText('Aún no tienes perfil')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Crear mi perfil' })).toBeTruthy();
    expect(screen.queryByTestId('profile-detail-sheet')).toBeNull();
  });
});
