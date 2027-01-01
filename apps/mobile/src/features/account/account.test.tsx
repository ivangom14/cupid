/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { Platform } from 'react-native';

import { AuthError } from '@/domain/auth';
import { account, renderAuth, router } from '@/features/auth/testSupport';

import { AccountScreen } from './AccountScreen';
import { ConsentHistoryScreen } from './ConsentHistoryScreen';
import { DataExportScreen } from './DataExportScreen';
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

describe('PrivacyScreen: historial y descarga', () => {
  it('enlaza al historial y a la descarga', async () => {
    await renderAuth(<PrivacyScreen />, signedIn());
    await press('open-consent-history');
    expect(router.push).toHaveBeenCalledWith('/account/consents');
    await press('open-export');
    expect(router.push).toHaveBeenCalledWith('/account/export');
  });
});

describe('ConsentHistoryScreen', () => {
  const item = (version: string, status: 'accepted' | 'withdrawn') => ({
    kind: 'terms_of_use' as const,
    version,
    status,
    recordedAt: '2026-12-01T10:00:00Z',
    context: 'sign_up' as const,
  });

  it('lista y carga más con el cursor', async () => {
    const getConsentHistory = jest.fn((cursor?: string | null) =>
      Promise.resolve(
        cursor
          ? { items: [item('v1', 'accepted')], nextCursor: null }
          : { items: [item('v2', 'withdrawn')], nextCursor: 'c2' },
      ),
    );
    await renderAuth(<ConsentHistoryScreen />, { ...signedIn(), getConsentHistory });
    expect(await screen.findByText(/Retirado el 1 de diciembre de 2026/)).toBeTruthy();
    await press('consent-history-more');
    expect(await screen.findByText(/versión v1/)).toBeTruthy();
    expect(getConsentHistory).toHaveBeenLastCalledWith('c2');
    expect(screen.queryByTestId('consent-history-more')).toBeNull();
  });

  it('vacío y error', async () => {
    await renderAuth(<ConsentHistoryScreen />, signedIn());
    expect(await screen.findByTestId('consent-history-empty')).toBeTruthy();
    await renderAuth(<ConsentHistoryScreen />, {
      ...signedIn(),
      getConsentHistory: jest.fn(() => Promise.reject(new AuthError({ kind: 'network' }))),
    });
    expect(await screen.findByText(/conexión/)).toBeTruthy();
  });
});

describe('DataExportScreen', () => {
  const originalOS = Platform.OS;
  const web = () => {
    Object.defineProperty(Platform, 'OS', { configurable: true, value: 'web' });
    const link = { click: jest.fn(), remove: jest.fn(), href: '', download: '' };
    const g = globalThis as unknown as Record<string, unknown>;
    g.document = { createElement: () => link, body: { appendChild: jest.fn() } };
    URL.createObjectURL = jest.fn(() => 'blob:x');
    URL.revokeObjectURL = jest.fn();
    return link;
  };
  afterEach(() => {
    jest.useRealTimers();
    Object.defineProperty(Platform, 'OS', { configurable: true, value: originalOS });
    delete (globalThis as unknown as Record<string, unknown>).document;
  });

  it('en nativo lo explica y no pide datos', async () => {
    const { auth } = await renderAuth(<DataExportScreen />, signedIn());
    expect(await screen.findByTestId('export-web-only')).toBeTruthy();
    expect(screen.queryByTestId('export-submit')).toBeNull();
    expect(auth.exportData).not.toHaveBeenCalled();
  });

  it('en web exige contraseña y descarga con el nombre fechado', async () => {
    // La URL del Blob se libera con un temporizador: falso para no dejarlo colgando.
    jest.useFakeTimers();
    const link = web();
    const { auth } = await renderAuth(<DataExportScreen />, signedIn());
    await press('export-submit');
    expect(await screen.findByTestId('export-password-error')).toBeTruthy();
    expect(auth.exportData).not.toHaveBeenCalled();
    await type('export-password', 'mi-contraseña');
    await press('export-submit');
    expect(await screen.findByTestId('export-done')).toHaveTextContent(
      /cupii-datos-2026-12-31\.json/,
    );
    expect(auth.exportData).toHaveBeenCalledWith('mi-contraseña');
    expect(link.click).toHaveBeenCalled();
    expect(link.download).toBe('cupii-datos-2026-12-31.json');
  });

  it('cuenta sin contraseña y reautenticación requerida', async () => {
    web();
    await renderAuth(<DataExportScreen />, {
      ...signedIn(account({ methods: { password: false, identities: [] } })),
      exportData: jest.fn(() =>
        Promise.reject(
          new AuthError({ kind: 'api', status: 403, code: 'reauthentication_required' }),
        ),
      ),
    });
    expect(screen.queryByTestId('export-password')).toBeNull();
    await press('export-submit');
    expect(await screen.findByText(/cierra sesión, vuelve a entrar/)).toBeTruthy();
    expect(screen.queryByTestId('export-done')).toBeNull();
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
  });

  it('describe honestamente conversaciones, votos, denuncias, evasión y la web', async () => {
    await renderAuth(<DeleteAccountScreen />, signedIn());
    const info = await screen.findByTestId('delete-info');
    expect(info).toHaveTextContent(/conversaciones, también para la otra persona/);
    expect(info).toHaveTextContent(/votos como Cupido quedan anonimizados/);
    expect(info).toHaveTextContent(/denuncias que hayas hecho se conservan sin tu identidad/);
    expect(info).toHaveTextContent(/suspensión en vigor/);
    expect(info).toHaveTextContent(/No se puede deshacer/);
    expect(screen.getByText(/\/cuenta\/eliminar\//)).toBeTruthy();
    expect(screen.queryByText(/desactivar/i)).toBeNull();
  });

  it('tras eliminar muestra el comprobante y el estado, aunque ya no haya sesión', async () => {
    const getDeletionStatus = jest.fn(() => Promise.resolve('completed' as const));
    const clearDeletion = jest.fn();
    await renderAuth(<DeleteAccountScreen />, {
      status: 'signedOut',
      deletion: { receiptToken: 'recibo-abcdefghijklmnopqrstuv', storageCleanupPending: true },
      getDeletionStatus,
      clearDeletion,
    });
    expect(screen.queryByTestId('redirect')).toBeNull();
    expect(await screen.findByTestId('delete-done-message')).toHaveTextContent(/se están borrando/);
    expect(screen.getByTestId('delete-receipt')).toHaveTextContent(/recibo-abc/);
    await press('delete-check');
    await waitFor(() =>
      expect(screen.getByTestId('delete-done-message')).toHaveTextContent(/por completo/),
    );
    expect(getDeletionStatus).toHaveBeenCalledWith('recibo-abcdefghijklmnopqrstuv');
    await press('delete-done');
    expect(clearDeletion).toHaveBeenCalled();
    expect(router.replace).toHaveBeenCalledWith('/');
  });

  it('sin sesión ni eliminación reciente redirige', async () => {
    await renderAuth(<DeleteAccountScreen />, { status: 'signedOut' });
    expect(screen.getByTestId('redirect')).toHaveTextContent('/');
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
