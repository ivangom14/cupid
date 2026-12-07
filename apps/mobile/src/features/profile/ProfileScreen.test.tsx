import AsyncStorage from '@react-native-async-storage/async-storage';
import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { Alert } from 'react-native';

import { ROLES_STORAGE_KEY } from '@/session/SessionProvider';
import { renderWithProviders } from '@/test/utils';

import { ProfileScreen } from './ProfileScreen';

const mockReplace = jest.fn();
jest.mock('expo-router', () => ({ useRouter: () => ({ replace: mockReplace }) }));

const stored = async () => AsyncStorage.getItem(ROLES_STORAGE_KEY);

describe('ProfileScreen', () => {
  it('renders the profile header', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid', 'candidate'] });
    expect(await screen.findByText(/Ana Demo/)).toBeTruthy();
    expect(within(screen.getByTestId('profile-header')).getByText('Ejemplo')).toBeTruthy();
  });

  it('toggles each mode independently and persists', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid', 'candidate'] });
    await screen.findByText(/Ana Demo/);
    await fireEvent.press(screen.getByRole('switch', { name: 'Busco pareja' }));
    await waitFor(async () => expect(await stored()).toBe('["cupid"]'));
    expect(screen.getByRole('switch', { name: 'Cupido' })).toBeChecked();
    await fireEvent.press(screen.getByRole('switch', { name: 'Busco pareja' }));
    await waitFor(async () => expect(await stored()).toBe('["cupid","candidate"]'));
  });

  it('does not allow turning off the last active mode', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'] });
    await screen.findByText(/Ana Demo/);
    expect(screen.getByRole('switch', { name: 'Cupido' })).toBeDisabled();
    expect(screen.getByText('Necesitas al menos un modo activo.')).toBeTruthy();
    await fireEvent.press(screen.getByRole('switch', { name: 'Cupido' }));
    expect(await stored()).toBe('["cupid"]');
  });

  it('hides example dating stats when candidate mode is off', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid', 'candidate'] });
    await screen.findByText(/Ana Demo/);
    expect(screen.getByTestId('impact-example')).toBeTruthy();
    await fireEvent.press(screen.getByRole('switch', { name: 'Busco pareja' }));
    await waitFor(() => expect(screen.queryByTestId('impact-example')).toBeNull());
    expect(screen.getByTestId('impact-local')).toBeTruthy();
  });

  it('hides cupid activity when cupid mode is off', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['candidate'] });
    await screen.findByText(/Ana Demo/);
    expect(screen.queryByTestId('impact-local')).toBeNull();
    expect(screen.getByTestId('impact-example')).toBeTruthy();
  });

  it('shows local impact derived from seeded activity', async () => {
    await renderWithProviders(<ProfileScreen />, {
      roles: ['cupid'],
      activity: { verdicts: { a: 'fit', b: 'fit', c: 'unsure', d: 'no_fit' }, skipped: 3 },
    });
    const local = await screen.findByTestId('impact-local');
    expect(within(local).getByLabelText('Parejas evaluadas: 4 (esta sesión)')).toBeTruthy();
    expect(within(local).getByLabelText('Flechas positivas: 2 (esta sesión)')).toBeTruthy();
    expect(within(local).getByLabelText('Dudas: 1 (esta sesión)')).toBeTruthy();
    expect(within(local).getByLabelText('Saltadas: 3 (esta sesión)')).toBeTruthy();
  });

  it('reset demo asks for confirmation, clears roles and goes to welcome', async () => {
    const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid', 'candidate'] });
    await fireEvent.press(await screen.findByRole('button', { name: 'Reiniciar demo' }));
    expect(mockReplace).not.toHaveBeenCalled();
    const buttons = alert.mock.calls[0]?.[2] ?? [];
    await buttons.find((b) => b.style === 'destructive')?.onPress?.();
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/welcome'));
    expect(await stored()).toBeNull();
    alert.mockRestore();
  });
});
