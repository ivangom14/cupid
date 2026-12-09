/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError } from '@/domain/auth';

import { LandingScreen } from './LandingScreen';
import { renderAuth, router } from './testSupport';

jest.mock('expo-router', () => require('./testSupport').routerMock);

beforeEach(() => jest.clearAllMocks());

const press = async (id: string) => fireEvent.press(await screen.findByTestId(id));

describe('LandingScreen', () => {
  it('muestra correo, ya tengo cuenta, aviso 18+ y enlace legal; sin sociales ni demo si no hay', async () => {
    await renderAuth(<LandingScreen />);
    expect(await screen.findByTestId('continue-email')).toBeTruthy();
    expect(screen.getByTestId('have-account')).toBeTruthy();
    expect(screen.getByTestId('adult-notice')).toHaveTextContent(/18/);
    expect(screen.queryByTestId('social-apple')).toBeNull();
    expect(screen.queryByTestId('social-google')).toBeNull();
    expect(screen.queryByTestId('enter-demo')).toBeNull();
    await press('legal-link');
    expect(router.push).toHaveBeenCalledWith('/auth/legal');
  });

  it('navega a registro y a iniciar sesión', async () => {
    await renderAuth(<LandingScreen />);
    await press('continue-email');
    expect(router.push).toHaveBeenCalledWith('/auth/register');
    await press('have-account');
    expect(router.push).toHaveBeenCalledWith('/auth/login');
  });

  it('solo muestra los proveedores configurados', async () => {
    await renderAuth(<LandingScreen />, {
      providers: { apple: true, google: false, emailPassword: true },
    });
    expect(await screen.findByTestId('social-apple')).toBeTruthy();
    expect(screen.queryByTestId('social-google')).toBeNull();
  });

  it('demo solo si está disponible, etiquetada como Demo', async () => {
    const { auth } = await renderAuth(<LandingScreen />, { demoAvailable: true });
    expect(await screen.findByText('Demo')).toBeTruthy();
    await press('enter-demo');
    await waitFor(() => expect(auth.enterDemo).toHaveBeenCalled());
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith('/'));
  });

  it('cuenta nueva con Apple: pide aceptar documentos y reintenta con ellos', async () => {
    const signInWithProvider = jest
      .fn()
      .mockRejectedValueOnce(
        new AuthError({ kind: 'api', status: 422, code: 'documents_required' }),
      )
      .mockResolvedValueOnce(undefined);
    await renderAuth(<LandingScreen />, {
      providers: { apple: true, google: false, emailPassword: true },
      signInWithProvider,
    });
    await press('social-apple');
    expect(await screen.findByTestId('check-terms_of_use')).toBeTruthy();
    expect(screen.queryByTestId('check-adult_declaration')).toBeNull();
    await press('check-terms_of_use');
    await press('check-privacy_notice');
    await press('social-confirm');
    await waitFor(() =>
      expect(signInWithProvider).toHaveBeenLastCalledWith('apple', [
        { kind: 'terms_of_use', version: '2026-12-dev' },
        { kind: 'privacy_notice', version: '2026-12-dev' },
      ]),
    );
    expect(router.replace).toHaveBeenCalledWith('/');
  });

  it('un error del proveedor se muestra en español y sin detalles técnicos', async () => {
    await renderAuth(<LandingScreen />, {
      providers: { apple: true, google: false, emailPassword: true },
      signInWithProvider: jest.fn().mockRejectedValue(new AuthError({ kind: 'network' })),
    });
    await press('social-apple');
    expect(await screen.findByText(/No hay conexión/)).toBeTruthy();
  });
});
