import { fixtureKey } from '@/data/mock/scope';
import AsyncStorage from '@react-native-async-storage/async-storage';

import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { createMockRepositories } from '@/data/mock';
import { ROLES_STORAGE_KEY } from '@/session/SessionProvider';
import { renderWithProviders } from '@/test/utils';

import { WelcomeScreen } from './WelcomeScreen';

const mockReplace = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({ replace: mockReplace }),
  Redirect: () => null,
}));

describe('WelcomeScreen', () => {
  beforeEach(() => mockReplace.mockClear());

  it('shows identity, mechanic and age note', async () => {
    await renderWithProviders(<WelcomeScreen />);
    // El logotipo es SVG: se identifica por su etiqueta accesible, no por texto.
    expect(screen.getByLabelText('cupii')).toBeTruthy();
    expect(screen.getByText('El amor es cosa de todos')).toBeTruthy();
    expect(screen.getByText('La comunidad propone parejas. Tú decides.')).toBeTruthy();
    expect(screen.getByText('Solo para mayores de 18 años')).toBeTruthy();
  });

  it.each([
    ['Ser Cupido', ['cupid']],
    ['Encontrar pareja', ['candidate']],
    ['Ambas cosas', ['cupid', 'candidate']],
  ])('persists roles for "%s" and opens the profile wizard', async (label, roles) => {
    await renderWithProviders(<WelcomeScreen />);
    await fireEvent.press(screen.getByRole('button', { name: label }));
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/profile/setup'));
    expect(
      JSON.parse((await AsyncStorage.getItem(fixtureKey(ROLES_STORAGE_KEY))) ?? 'null'),
    ).toEqual(roles);
  });

  describe('cuenta sin consentimiento de datos sensibles', () => {
    const account = {
      id: 'acc-1',
      email: 'a@b.co',
      emailVerified: true,
      ageStatus: 'declared' as const,
      birthDate: '1990-03-04',
      status: 'active' as const,
      createdAt: '2026-01-01T00:00:00Z',
      requirements: [],
      methods: { password: true, identities: [] },
      consents: [],
    };
    const doc = {
      kind: 'sensitive_profile_data' as const,
      version: '2026-01',
      title: 'Datos sensibles',
      summary: '',
      required: false,
      provisional: true,
    };
    const setup = async () => {
      const repositories = createMockRepositories({ latencyMs: 0 });
      // Cuenta real: el perfil lo sirve la API (aquí simulada) y el consentimiento es obligatorio.
      Object.assign(repositories.me, { source: 'api' });
      const updateConsents = jest.fn(() => Promise.resolve());
      await renderWithProviders(<WelcomeScreen />, {
        repositories,
        auth: {
          status: 'signedIn',
          scope: { kind: 'account', accountId: 'acc-1' },
          account,
          getLegalDocuments: () => Promise.resolve([doc]),
          updateConsents,
        },
      });
      return { updateConsents };
    };

    it('«Ser Cupido» no pide consentimiento', async () => {
      await setup();
      await fireEvent.press(screen.getByRole('button', { name: 'Ser Cupido' }));
      await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/profile/setup'));
      expect(screen.queryByTestId('consent-card')).toBeNull();
    });

    it('buscar pareja pide el consentimiento antes de guardar el modo', async () => {
      const { updateConsents } = await setup();
      await fireEvent.press(screen.getByRole('button', { name: 'Ambas cosas' }));
      expect(await screen.findByTestId('consent-card')).toBeTruthy();
      expect(mockReplace).not.toHaveBeenCalled();
      expect(updateConsents).not.toHaveBeenCalled();

      await fireEvent.press(screen.getByTestId('consent-check-accept'));
      await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/profile/setup'));
      expect(updateConsents).toHaveBeenCalledWith([
        { kind: 'sensitive_profile_data', version: '2026-01', granted: true },
      ]);
    });

    it('«Ahora no» cierra la tarjeta sin elegir modo', async () => {
      await setup();
      await fireEvent.press(screen.getByRole('button', { name: 'Encontrar pareja' }));
      await fireEvent.press(await screen.findByTestId('consent-dismiss'));
      expect(screen.queryByTestId('consent-card')).toBeNull();
      expect(mockReplace).not.toHaveBeenCalled();
    });
  });
});
