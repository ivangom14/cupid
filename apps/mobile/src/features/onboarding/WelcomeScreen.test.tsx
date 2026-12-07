import AsyncStorage from '@react-native-async-storage/async-storage';
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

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
    ['Ser Cupido', ['cupid'], '/onboarding'],
    ['Encontrar pareja', ['candidate'], '/recommendations'],
    ['Ambas cosas', ['cupid', 'candidate'], '/onboarding'],
  ])('persists roles for "%s" and navigates', async (label, roles, route) => {
    await renderWithProviders(<WelcomeScreen />);
    await fireEvent.press(screen.getByRole('button', { name: label }));
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith(route));
    expect(JSON.parse((await AsyncStorage.getItem(ROLES_STORAGE_KEY)) ?? 'null')).toEqual(roles);
  });
});
