import AsyncStorage from '@react-native-async-storage/async-storage';
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { ROLES_STORAGE_KEY } from '@/session/SessionProvider';
import { renderWithProviders } from '@/test/utils';

import { WelcomeScreen } from './WelcomeScreen';

const mockReplace = jest.fn();
jest.mock('expo-router', () => ({ useRouter: () => ({ replace: mockReplace }) }));

describe('WelcomeScreen', () => {
  beforeEach(() => mockReplace.mockClear());

  it('shows identity and age note', async () => {
    await renderWithProviders(<WelcomeScreen />);
    expect(screen.getByText('cupii')).toBeTruthy();
    expect(screen.getByText('El amor es cosa de todos')).toBeTruthy();
    expect(screen.getByText('Solo para mayores de 18 años')).toBeTruthy();
  });

  it.each([
    ['Quiero ser Cupido', ['cupid'], '/cupid'],
    ['Quiero encontrar pareja', ['candidate'], '/recommendations'],
    ['Quiero ambas cosas', ['cupid', 'candidate'], '/cupid'],
  ])('persists roles for "%s" and navigates', async (label, roles, route) => {
    await renderWithProviders(<WelcomeScreen />);
    await fireEvent.press(screen.getByRole('button', { name: label }));
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith(route));
    expect(JSON.parse((await AsyncStorage.getItem(ROLES_STORAGE_KEY)) ?? 'null')).toEqual(roles);
  });
});
