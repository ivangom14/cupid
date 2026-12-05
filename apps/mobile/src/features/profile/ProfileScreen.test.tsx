import AsyncStorage from '@react-native-async-storage/async-storage';
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { ROLES_STORAGE_KEY } from '@/session/SessionProvider';
import { renderWithProviders } from '@/test/utils';

import { ProfileScreen } from './ProfileScreen';

const mockReplace = jest.fn();
jest.mock('expo-router', () => ({ useRouter: () => ({ replace: mockReplace }) }));

describe('ProfileScreen', () => {
  it('switches mode and persists roles', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'] });
    await screen.findByText(/Ana Demostración/);
    await fireEvent.press(screen.getByRole('radio', { name: 'Modo Ambas' }));
    await waitFor(async () =>
      expect(await AsyncStorage.getItem(ROLES_STORAGE_KEY)).toBe('["cupid","candidate"]'),
    );
    expect(screen.getByText('Busco pareja')).toBeTruthy();
  });

  it('reset demo clears roles and goes to welcome', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['both' as never] });
    await fireEvent.press(await screen.findByRole('button', { name: 'Reiniciar demo' }));
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/welcome'));
    expect(await AsyncStorage.getItem(ROLES_STORAGE_KEY)).toBeNull();
  });
});
