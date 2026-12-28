import AsyncStorage from '@react-native-async-storage/async-storage';
import { demoKey } from '@/data/storageScope';
import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { Alert } from 'react-native';

import { emptyFormValues } from '@/domain';

import { createMockRepositories } from '@/data/mock';
import { recommendations } from '@/data/mock/fixtures';
import type { Repositories } from '@/data/repositories';
import type { MyProfileInput, SearchPreferences } from '@/domain';
import { ACTIVITY_STORAGE_KEY, ROLES_STORAGE_KEY } from '@/session/SessionProvider';
import { renderWithProviders } from '@/test/utils';

import { ProfileScreen } from './ProfileScreen';

const mockReplace = jest.fn();
const mockPush = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({ replace: mockReplace, push: mockPush }),
}));

const input: MyProfileInput = {
  basics: {
    firstName: 'Lucía',
    birthDate: '1995-06-15',
    city: 'Sevilla',
    cityId: null,
    gender: 'woman',
  },
  about: { bio: '', occupation: null, interests: [] },
  photos: [],
};
const prefs: SearchPreferences = {
  genders: ['man'],
  anyGender: false,
  ageMin: 28,
  ageMax: 42,
  maxDistanceKm: 50,
};
const complete: MyProfileInput = {
  ...input,
  photos: [
    {
      id: 'device-1',
      ref: { kind: 'device', uri: 'file:///p.jpg' },
      source: { uri: 'file:///p.jpg' },
      width: 800,
      height: 1000,
      mimeType: 'image/jpeg',
      byteSize: 1000,
      processingStatus: 'ready',
      moderationStatus: 'not_reviewed',
    },
  ],
};

async function withProfile(profile: MyProfileInput | null, withPrefs = false) {
  const repositories: Repositories = createMockRepositories({ latencyMs: 0, persist: false });
  if (profile) {
    await repositories.me.saveProfile(profile);
    if (withPrefs) await repositories.me.updatePreferences(prefs);
  }
  return repositories;
}

const loaded = () => screen.findByTestId(/^(profile-header|profile-cta)$/);

beforeEach(() => {
  mockPush.mockClear();
  mockReplace.mockClear();
});

const stored = async () => AsyncStorage.getItem(demoKey(ROLES_STORAGE_KEY));

describe('ProfileScreen', () => {
  it('renders the profile header', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid', 'candidate'] });
    expect(await screen.findByTestId('profile-cta')).toBeTruthy();
  });

  it('shows the create-profile CTA when there is no profile', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'] });
    await fireEvent.press(await screen.findByRole('button', { name: 'Crea tu perfil' }));
    expect(mockPush).toHaveBeenCalledWith('/profile/setup');
    expect(screen.queryByText('Mi perfil')).toBeNull();
    expect(screen.queryByText('Completa tu perfil')).toBeNull();
  });

  it('offers to continue a saved draft', async () => {
    const repositories = await withProfile(null);
    await repositories.me.saveDraft({
      step: 'photos',
      values: { ...emptyFormValues(), firstName: 'Lu' },
      updatedAt: '2026-12-08T10:00:00.000Z',
    });
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'], repositories });
    expect(await screen.findByRole('button', { name: 'Continuar mi perfil' })).toBeTruthy();
  });

  it('renders header and sections for an existing profile', async () => {
    const repositories = await withProfile(complete, true);
    await renderWithProviders(<ProfileScreen />, {
      roles: ['cupid', 'candidate'],
      repositories,
    });
    const header = await screen.findByTestId('profile-header');
    expect(within(header).getByText(/^Lucía, \d+$/)).toBeTruthy();
    expect(within(header).getByText('Sevilla')).toBeTruthy();
    expect(within(header).getByText('Perfil de prueba')).toBeTruthy();
    expect(within(header).queryByText(/verificad/i)).toBeNull();
    await fireEvent.press(within(header).getByRole('button', { name: 'Ver como me ven' }));
    expect(mockPush).toHaveBeenCalledWith('/profile/preview');
    await fireEvent.press(within(header).getByRole('button', { name: 'Editar' }));
    expect(mockPush).toHaveBeenCalledWith('/profile/edit/basics');
    for (const section of ['basics', 'photos', 'about', 'preferences']) {
      expect(screen.getByTestId(`profile-row-${section}`)).toBeTruthy();
    }
    expect(screen.queryByTestId('profile-row-prompts')).toBeNull();
    expect(within(screen.getByTestId('profile-row-photos')).getByText('1 de 6')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Editar Preferencias' }));
    expect(mockPush).toHaveBeenCalledWith('/profile/edit/preferences');
    expect(screen.getByTestId('completeness-ready')).toBeTruthy();
    expect(screen.queryByTestId('profile-row-intent')).toBeNull();
    expect(
      screen.queryByText(/Qué buscas|Relación estable|Relación seria|Sin compromiso/i),
    ).toBeNull();
    expect(screen.getByText(/fecha de nacimiento exacta, tu género/)).toBeTruthy();
  });

  it('lists what is missing for a seeking profile, required first, with links', async () => {
    const repositories = await withProfile(input);
    await renderWithProviders(<ProfileScreen />, {
      roles: ['cupid', 'candidate'],
      repositories,
    });
    const section = await screen.findByTestId('completeness-section');
    expect(within(section).getByTestId('completeness-percent')).toBeTruthy();
    expect(within(section).queryByTestId('completeness-ready')).toBeNull();
    expect(within(section).getByText('Al menos una foto')).toBeTruthy();
    expect(within(section).queryByText(/Qué buscas/)).toBeNull();
    expect(within(section).getByText('A quién te gustaría conocer (privado)')).toBeTruthy();
    expect(within(section).queryByText('Tu nombre')).toBeNull();
    await fireEvent.press(within(section).getByTestId('completeness-item-photo'));
    expect(mockPush).toHaveBeenCalledWith('/profile/edit/photos');
  });

  it('hides preferences, completeness and extra sections for Cupid-only', async () => {
    const repositories = await withProfile(input);
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'], repositories });
    await screen.findByTestId('profile-header');
    expect(screen.getByTestId('profile-row-basics')).toBeTruthy();
    expect(screen.queryByTestId('profile-row-preferences')).toBeNull();
    expect(screen.queryByTestId('profile-row-photos')).toBeNull();
    expect(screen.queryByTestId('completeness-section')).toBeNull();
    expect(
      screen.getByText('Para ayudar como Cupido no necesitas perfil sentimental'),
    ).toBeTruthy();
  });

  it('turning on Busco pareja with an incomplete profile warns and links to complete it', async () => {
    const repositories = await withProfile(input);
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'], repositories });
    await screen.findByTestId('profile-header');
    expect(screen.queryByTestId('seeking-incomplete')).toBeNull();
    await fireEvent.press(screen.getByRole('switch', { name: 'Busco pareja' }));
    await waitFor(async () => expect(await stored()).toBe('["cupid","candidate"]'));
    const warning = await screen.findByTestId('seeking-incomplete');
    expect(within(warning).getByText(/No aparecerás ante otras personas/)).toBeTruthy();
    await fireEvent.press(within(warning).getByRole('button', { name: 'Completar perfil' }));
    expect(mockPush).toHaveBeenCalledWith('/profile/edit/photos');
  });

  it('no warning when the profile is ready', async () => {
    const repositories = await withProfile(complete, true);
    await renderWithProviders(<ProfileScreen />, {
      roles: ['cupid', 'candidate'],
      repositories,
    });
    await screen.findByTestId('profile-header');
    expect(screen.queryByTestId('seeking-incomplete')).toBeNull();
  });

  it('toggles each mode independently and persists', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid', 'candidate'] });
    await loaded();
    await fireEvent.press(screen.getByRole('switch', { name: 'Busco pareja' }));
    await waitFor(async () => expect(await stored()).toBe('["cupid"]'));
    expect(screen.getByRole('switch', { name: 'Cupido' })).toBeChecked();
    await fireEvent.press(screen.getByRole('switch', { name: 'Busco pareja' }));
    await waitFor(async () => expect(await stored()).toBe('["cupid","candidate"]'));
  });

  it('does not allow turning off the last active mode', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'] });
    await loaded();
    expect(screen.getByRole('switch', { name: 'Cupido' })).toBeDisabled();
    expect(screen.getByText('Necesitas al menos un modo activo.')).toBeTruthy();
    await fireEvent.press(screen.getByRole('switch', { name: 'Cupido' }));
    expect(await stored()).toBe('["cupid"]');
  });

  it('shows the sections and no leftover stats', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid', 'candidate'] });
    await loaded();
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
    await loaded();
    expect(
      screen.getByText('Activa Busco pareja para recibir propuestas de la comunidad'),
    ).toBeTruthy();
    expect(screen.queryByLabelText(/Recomendaciones recibidas/)).toBeNull();
  });

  it('replaces cupid activity with a hint when only candidate is active', async () => {
    await renderWithProviders(<ProfileScreen />, { roles: ['candidate'] });
    await loaded();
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
    expect(await AsyncStorage.getItem(demoKey(ACTIVITY_STORAGE_KEY))).toBeNull();
    alert.mockRestore();
  });

  it('reset demo also removes the test profile and its draft', async () => {
    const alert = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);
    const repositories = await withProfile(input);
    await repositories.me.saveDraft({
      step: 'about',
      values: emptyFormValues(),
      updatedAt: '2026-12-08T10:00:00.000Z',
    });
    await renderWithProviders(<ProfileScreen />, { roles: ['cupid'], repositories });
    await fireEvent.press(await screen.findByRole('button', { name: 'Reiniciar demo' }));
    expect(alert.mock.calls[0]?.[1]).toMatch(/perfil de prueba/);
    const buttons = alert.mock.calls[0]?.[2] ?? [];
    await buttons.find((b) => b.style === 'destructive')?.onPress?.();
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/welcome'));
    expect(await repositories.me.getMyProfile()).toBeNull();
    expect(await repositories.me.getDraft()).toBeNull();
    alert.mockRestore();
  });

  describe('autenticación', () => {
    const signedIn = {
      status: 'signedIn' as const,
      scope: { kind: 'account' as const, accountId: 'acc-1' },
    };

    it('en demo muestra «Reiniciar demo» y no «Cerrar sesión»', async () => {
      await renderWithProviders(<ProfileScreen />, { roles: ['cupid'] });
      expect(await screen.findByRole('button', { name: 'Reiniciar demo' })).toBeTruthy();
      expect(screen.queryByTestId('profile-sign-out')).toBeNull();
      expect(screen.queryByTestId('open-account')).toBeNull();
    });

    it('en demo permite salir de la demo y volver a la pantalla de acceso', async () => {
      const leaveDemo = jest.fn(() => Promise.resolve());
      await renderWithProviders(<ProfileScreen />, {
        roles: ['cupid'],
        auth: { status: 'demo', scope: { kind: 'demo' }, leaveDemo },
      });
      await fireEvent.press(await screen.findByTestId('profile-leave-demo'));
      await waitFor(() => expect(leaveDemo).toHaveBeenCalled());
      await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/'));
    });

    it('con cuenta real: «Cuenta y seguridad» y «Cerrar sesión», sin «Reiniciar demo»', async () => {
      const signOut = jest.fn(() => Promise.resolve());
      await renderWithProviders(<ProfileScreen />, {
        roles: ['cupid'],
        auth: { ...signedIn, signOut },
      });
      expect(screen.queryByRole('button', { name: 'Reiniciar demo' })).toBeNull();
      expect(screen.queryByTestId('profile-leave-demo')).toBeNull();
      expect(
        await screen.findByRole('button', { name: 'Borrar datos de prueba de este dispositivo' }),
      ).toBeTruthy();
      await fireEvent.press(await screen.findByTestId('open-account'));
      expect(mockPush).toHaveBeenCalledWith('/account');
      await fireEvent.press(screen.getByTestId('profile-sign-out'));
      await waitFor(() => expect(signOut).toHaveBeenCalled());
      await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/'));
    });
  });
});
