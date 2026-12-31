/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError } from '@/domain/auth';
import { account, renderAuth, router } from '@/features/auth/testSupport';

import { AccountScreen } from './AccountScreen';
import { ChangePasswordScreen } from './ChangePasswordScreen';
import { DeleteAccountScreen } from './DeleteAccountScreen';
import { PrivacyScreen } from './PrivacyScreen';
import { SessionsScreen } from './SessionsScreen';

jest.mock('expo-router', () => require('@/features/auth/testSupport').routerMock);

// Apple/Google visibles para cubrir su código (en la app están ocultos: config/authMethods).
const mockSocial = { visible: true };
jest.mock('@/config/authMethods', () => ({
  get SOCIAL_SIGN_IN_VISIBLE() {
    return mockSocial.visible;
  },
}));

beforeEach(() => {
  jest.clearAllMocks();
  mockSocial.visible = true;
});

const press = async (id: string) => fireEvent.press(await screen.findByTestId(id));
const type = async (id: string, text: string) =>
  fireEvent.changeText(await screen.findByTestId(id), text);
const signedIn = (a = account()) => ({ status: 'signedIn' as const, account: a });

describe('AccountScreen', () => {
  it('muestra correo y estado de verificación', async () => {
    await renderAuth(<AccountScreen />, signedIn());
    expect(await screen.findByText('ana@example.com')).toBeTruthy();
    expect(screen.getByText('Verificado')).toBeTruthy();
    expect(screen.queryByTestId('verify-email')).toBeNull();
  });

  it('correo sin verificar ofrece verificarlo', async () => {
    await renderAuth(<AccountScreen />, signedIn(account({ emailVerified: false })));
    await press('verify-email');
    expect(router.push).toHaveBeenCalledWith('/auth/verify');
  });

  it('vincula un proveedor disponible y desvincula con confirmación', async () => {
    const { auth } = await renderAuth(<AccountScreen />, {
      ...signedIn(
        account({
          methods: {
            password: true,
            identities: [
              { provider: 'google', linkedAt: '2026-12-01T00:00:00Z', emailHint: 'a***@gmail.com' },
            ],
          },
        }),
      ),
      providers: { apple: true, google: false, emailPassword: true },
    });
    await press('link-apple');
    await waitFor(() => expect(auth.linkProvider).toHaveBeenCalledWith('apple'));
    await press('unlink-google');
    expect(auth.unlinkProvider).not.toHaveBeenCalled();
    await press('remove-confirm');
    await waitFor(() => expect(auth.unlinkProvider).toHaveBeenCalledWith('google'));
  });

  it('si el servidor rechaza quitar el último método, se explica', async () => {
    await renderAuth(<AccountScreen />, {
      ...signedIn(
        account({
          methods: {
            password: true,
            identities: [{ provider: 'apple', linkedAt: '2026-12-01T00:00:00Z', emailHint: null }],
          },
        }),
      ),
      unlinkProvider: jest
        .fn()
        .mockRejectedValue(
          new AuthError({ kind: 'api', status: 409, code: 'last_sign_in_method' }),
        ),
    });
    await press('unlink-apple');
    await press('remove-confirm');
    expect(await screen.findByTestId('remove-error')).toHaveTextContent(/único método de acceso/);
  });

  it('cerrar sesión y navegación', async () => {
    const { auth } = await renderAuth(<AccountScreen />, signedIn());
    await press('change-password');
    expect(router.push).toHaveBeenCalledWith('/account/password');
    await press('open-sessions');
    expect(router.push).toHaveBeenCalledWith('/account/sessions');
    await press('open-privacy');
    expect(router.push).toHaveBeenCalledWith('/account/privacy');
    await press('open-delete');
    expect(router.push).toHaveBeenCalledWith('/account/delete');
    await press('sign-out');
    await waitFor(() => expect(auth.signOut).toHaveBeenCalled());
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith('/'));
  });
});

describe('ChangePasswordScreen', () => {
  it('valida y cambia la contraseña', async () => {
    const { auth } = await renderAuth(<ChangePasswordScreen />, signedIn());
    await press('password-submit');
    expect(await screen.findByTestId('current-password-error')).toBeTruthy();
    expect(screen.getByTestId('new-password-error')).toBeTruthy();
    expect(auth.changePassword).not.toHaveBeenCalled();
    await type('current-password', 'la-actual-123');
    await type('new-password', 'una-contraseña-nueva');
    await press('password-submit');
    await waitFor(() =>
      expect(auth.changePassword).toHaveBeenCalledWith('la-actual-123', 'una-contraseña-nueva'),
    );
    expect(await screen.findByText(/hemos cerrado tus demás sesiones/)).toBeTruthy();
  });

  it('contraseña actual incorrecta', async () => {
    await renderAuth(<ChangePasswordScreen />, {
      ...signedIn(),
      changePassword: jest
        .fn()
        .mockRejectedValue(
          new AuthError({ kind: 'api', status: 401, code: 'invalid_credentials' }),
        ),
    });
    await type('current-password', 'mal');
    await type('new-password', 'una-contraseña-nueva');
    await press('password-submit');
    expect(await screen.findByText(/no son correctos/)).toBeTruthy();
  });
});

describe('SessionsScreen', () => {
  const sessions = [
    {
      id: 's1',
      clientType: 'native' as const,
      createdAt: '2026-12-01T10:00:00Z',
      current: true,
      deviceLabel: 'iPhone',
      lastSeenAt: '2026-12-08T10:00:00Z',
    },
    {
      id: 's2',
      clientType: 'web' as const,
      createdAt: '2026-12-02T10:00:00Z',
      current: false,
      deviceLabel: null,
      lastSeenAt: '2026-12-07T10:00:00Z',
    },
  ];

  it('lista, revoca una y las demás', async () => {
    const listSessions = jest.fn(() => Promise.resolve(sessions));
    const { auth } = await renderAuth(<SessionsScreen />, { ...signedIn(), listSessions });
    expect(await screen.findByText('Este dispositivo')).toBeTruthy();
    expect(screen.queryByTestId('revoke-s1')).toBeNull();
    await press('revoke-s2');
    await waitFor(() => expect(auth.revokeSession).toHaveBeenCalledWith('s2'));
    await waitFor(() => expect(listSessions).toHaveBeenCalledTimes(2));
    await press('revoke-others');
    await waitFor(() => expect(auth.revokeOtherSessions).toHaveBeenCalled());
  });

  it('sin otras sesiones no ofrece cerrar las demás', async () => {
    await renderAuth(<SessionsScreen />, {
      ...signedIn(),
      listSessions: () => Promise.resolve(sessions.slice(0, 1)),
    });
    expect(await screen.findByTestId('no-others')).toBeTruthy();
    expect(screen.queryByTestId('revoke-others')).toBeNull();
  });

  it('error de servidor con reintento', async () => {
    await renderAuth(<SessionsScreen />, {
      ...signedIn(),
      listSessions: jest.fn().mockRejectedValue(new AuthError({ kind: 'unavailable' })),
    });
    expect(await screen.findByText(/no está disponible/)).toBeTruthy();
  });
});

describe('PrivacyScreen', () => {
  const accepted = (kind: 'terms_of_use' | 'marketing_emails', required: boolean) => ({
    kind,
    version: '2026-12-dev',
    current: true,
    required,
    status: 'accepted' as const,
    recordedAt: '2026-12-01T00:00:00Z',
  });

  it('muestra el estado y permite retirar un opcional, no un obligatorio', async () => {
    const { auth } = await renderAuth(<PrivacyScreen />, {
      ...signedIn(
        account({
          consents: [accepted('terms_of_use', true), accepted('marketing_emails', false)],
        }),
      ),
    });
    expect(await screen.findByTestId('consent-terms_of_use')).toHaveTextContent(
      /Aceptado, versión 2026-12-dev/,
    );
    expect(screen.queryByTestId('toggle-terms_of_use')).toBeNull();
    const toggle = screen.getByTestId('toggle-marketing_emails');
    expect(toggle).toBeChecked();
    await fireEvent.press(toggle);
    await waitFor(() =>
      expect(auth.updateConsents).toHaveBeenCalledWith([
        { kind: 'marketing_emails', version: '2026-12-dev', granted: false },
      ]),
    );
  });
});

describe('DeleteAccountScreen', () => {
  it('explica qué se borra y qué se conserva', async () => {
    await renderAuth(<DeleteAccountScreen />, signedIn());
    const info = await screen.findByTestId('delete-info');
    expect(info).toHaveTextContent(/Qué se borra/);
    expect(info).toHaveTextContent(/Qué se conserva/);
  });

  it('exige la contraseña y elimina', async () => {
    const { auth } = await renderAuth(<DeleteAccountScreen />, signedIn());
    await press('delete-submit');
    expect(await screen.findByTestId('delete-password-error')).toBeTruthy();
    expect(auth.deleteAccount).not.toHaveBeenCalled();
    await type('delete-password', 'mi-contraseña');
    await press('delete-submit');
    await waitFor(() => expect(auth.deleteAccount).toHaveBeenCalledWith('mi-contraseña'));
    expect(router.replace).toHaveBeenCalledWith('/');
  });

  it('cuenta social sin contraseña: no la pide y pasa null', async () => {
    const { auth } = await renderAuth(
      <DeleteAccountScreen />,
      signedIn(account({ methods: { password: false, identities: [] } })),
    );
    expect(screen.queryByTestId('delete-password')).toBeNull();
    await press('delete-submit');
    await waitFor(() => expect(auth.deleteAccount).toHaveBeenCalledWith(null));
  });

  it('reautenticación requerida se explica', async () => {
    await renderAuth(<DeleteAccountScreen />, {
      ...signedIn(account({ methods: { password: false, identities: [] } })),
      deleteAccount: jest
        .fn()
        .mockRejectedValue(
          new AuthError({ kind: 'api', status: 403, code: 'reauthentication_required' }),
        ),
    });
    await press('delete-submit');
    expect(await screen.findByText(/cierra sesión, vuelve a entrar/)).toBeTruthy();
    expect(router.replace).not.toHaveBeenCalled();
  });
});
