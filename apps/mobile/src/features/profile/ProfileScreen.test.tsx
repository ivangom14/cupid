import AsyncStorage from '@react-native-async-storage/async-storage';
import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { Alert } from 'react-native';

import { createMockRepositories } from '@/data/mock';
import { me, recommendations } from '@/data/mock/fixtures';
import { ACTIVITY_STORAGE_KEY, ROLES_STORAGE_KEY } from '@/session/SessionProvider';
import { renderWithProviders } from '@/test/utils';

import { ProfileScreen } from './ProfileScreen';

const mockReplace = jest.fn();
jest.mock('expo-router', () => ({ useRouter: () => ({ replace: mockReplace }) }));

const NAME = new RegExp(me.displayName);

const stored = async () => AsyncStorage.getItem(ROLES_STORAGE_KEY);

describe('ProfileScreen', () => {
  it('renders the profile header', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid', 'candidate'] });
    expect(await screen.findByText(NAME)).toBeTruthy();
    expect(within(screen.getByTestId('profile-header')).getByText('Ejemplo')).toBeTruthy();
  });

  it('toggles each mode independently and persists', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid', 'candidate'] });
    await screen.findByText(NAME);
    await fireEvent.press(screen.getByRole('switch', { name: 'Busco pareja' }));
    await waitFor(async () => expect(await stored()).toBe('["cupid"]'));
    expect(screen.getByRole('switch', { name: 'Cupido' })).toBeChecked();
    await fireEvent.press(screen.getByRole('switch', { name: 'Busco pareja' }));
    await waitFor(async () => expect(await stored()).toBe('["cupid","candidate"]'));
  });

  it('does not allow turning off the last active mode', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'] });
    await screen.findByText(NAME);
    expect(screen.getByRole('switch', { name: 'Cupido' })).toBeDisabled();
    expect(screen.getByText('Necesitas al menos un modo activo.')).toBeTruthy();
    await fireEvent.press(screen.getByRole('switch', { name: 'Cupido' }));
    expect(await stored()).toBe('["cupid"]');
  });

  it('shows the sections and no leftover stats', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid', 'candidate'] });
    await screen.findByText(NAME);
    expect(screen.getByText('Mi actividad como Cupido')).toBeTruthy();
    expect(screen.getByText('Mis conexiones')).toBeTruthy();
    expect(screen.getByText('Mis modos')).toBeTruthy();
    expect(screen.getByText('Configuración')).toBeTruthy();
    expect(screen.queryByText(/Dudas/)).toBeNull();
    expect(screen.queryByText(/Saltadas/)).toBeNull();
    expect(screen.queryByText('Como candidato (ejemplo)')).toBeNull();
    expect(screen.queryByText('Mi impacto')).toBeNull();
  });

  it('shows activity counters derived from seeded session data', async () => {
    await renderWithProviders(<ProfileScreen />, {
      roles: ['cupid'],
      activity: { verdicts: { a: 'fit', b: 'no_fit', c: 'unsure' as never }, skipped: 3 },
    });
    const section = await screen.findByTestId('activity-section');
    expect(within(section).getByLabelText('Parejas evaluadas: 2')).toBeTruthy();
    expect(within(section).getByLabelText('Flechazos enviados: 1')).toBeTruthy();
    expect(within(section).getByText('En este dispositivo')).toBeTruthy();
  });

  it('counts accepted proposals from the repository', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    await repositories.recommendations.respond(recommendations[0]!.id, 'accepted');
    await renderWithProviders(<ProfileScreen />, {
      roles: ['cupid', 'candidate'],
      repositories,
    });
    const section = await screen.findByTestId('connections-section');
    await waitFor(() =>
      expect(
        within(section).getByLabelText(`Recomendaciones recibidas: ${recommendations.length}`),
      ).toBeTruthy(),
    );
    expect(within(section).getByLabelText('Propuestas que me interesan: 1')).toBeTruthy();
    expect(within(section).getByText('Demo')).toBeTruthy();
  });

  it('replaces connections with a hint when only cupid is active', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'] });
    await screen.findByText(NAME);
    expect(
      screen.getByText('Activa Busco pareja para recibir propuestas de la comunidad'),
    ).toBeTruthy();
    expect(screen.queryByLabelText(/Recomendaciones recibidas/)).toBeNull();
  });

  it('replaces cupid activity with a hint when only candidate is active', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['candidate'] });
    await screen.findByText(NAME);
    expect(screen.queryByLabelText(/Parejas evaluadas/)).toBeNull();
    expect(screen.getByText(/Activa Cupido en Mis modos/)).toBeTruthy();
  });

  it('reset demo asks for confirmation, clears roles and goes to welcome', async () => {
    const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);
    await renderWithProviders(<ProfileScreen />, {
      roles: ['cupid', 'candidate'],
      activity: { verdicts: { a: 'fit', b: 'no_fit' } },
    });
    await fireEvent.press(await screen.findByRole('button', { name: 'Reiniciar demo' }));
    expect(mockReplace).not.toHaveBeenCalled();
    const buttons = alert.mock.calls[0]?.[2] ?? [];
    await buttons.find((b) => b.style === 'destructive')?.onPress?.();
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/welcome'));
    expect(await stored()).toBeNull();
    expect(await AsyncStorage.getItem(ACTIVITY_STORAGE_KEY)).toBeNull();
    alert.mockRestore();
  });
});
