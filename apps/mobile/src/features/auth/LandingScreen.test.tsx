/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError } from '@/domain/auth';

import { LandingScreen } from './LandingScreen';
import { renderAuth, router } from './testSupport';

jest.mock('expo-router', () => require('./testSupport').routerMock);

beforeEach(() => jest.clearAllMocks());

const press = async (id: string) => fireEvent.press(await screen.findByTestId(id));

describe('LandingScreen', () => {
  it('muestra correo, ya tengo cuenta, aviso 18+ y enlace legal; sin demo', async () => {
    await renderAuth(<LandingScreen />);
    expect(await screen.findByTestId('continue-email')).toBeTruthy();
    expect(screen.getByTestId('have-account')).toBeTruthy();
    expect(screen.getByTestId('adult-notice')).toHaveTextContent(/18/);
    expect(screen.queryByTestId('enter-demo')).toBeNull();
    await press('legal-link');
    expect(router.push).toHaveBeenCalledWith('/auth/legal');
  });

  it('portada animada ilustrada: accesible como imagen, sin fotos ni perfiles reales', async () => {
    await renderAuth(<LandingScreen />);
    const hero = await screen.findByTestId('landing-hero');
    expect(hero.props.accessibilityLabel).toMatch(/la comunidad dice ¡Flechazo! y tú decides/);
    // Los personajes son ilustraciones (Portrait), nunca ProfilePhoto.
    expect(screen.queryByTestId('profile-photo')).toBeNull();
  });

  it('en pantallas muy bajas (320×568) omite la escena para que los métodos queden a la vista', async () => {
    const rn = require('react-native');
    const spy = jest
      .spyOn(rn, 'useWindowDimensions')
      .mockReturnValue({ width: 320, height: 568, scale: 2, fontScale: 1 });
    try {
      await renderAuth(<LandingScreen />);
      expect(await screen.findByTestId('continue-phone')).toBeTruthy();
      expect(screen.queryByTestId('landing-hero')).toBeNull();
    } finally {
      spy.mockRestore();
    }
  });

  it('sin credenciales muestra Apple y Google desactivados, con aviso, y no llama a nada', async () => {
    const { auth } = await renderAuth(<LandingScreen />);
    const apple = await screen.findByTestId('social-apple');
    const google = screen.getByTestId('social-google');
    expect(apple).toBeDisabled();
    expect(google).toBeDisabled();
    expect(screen.getByTestId('continue-phone')).toBeDisabled();
    expect(screen.getByTestId('social-coming-soon')).toHaveTextContent(
      'Muy pronto podrás entrar con Apple, Google y teléfono. De momento, usa tu correo.',
    );
    fireEvent.press(google);
    fireEvent.press(screen.getByTestId('continue-phone'));
    expect(auth.signInWithProvider).not.toHaveBeenCalled();
    expect(router.push).not.toHaveBeenCalled();
  });

  it('con teléfono activo: botón operativo y el aviso solo cita lo desactivado', async () => {
    await renderAuth(<LandingScreen />, {
      providers: { apple: false, google: false, emailPassword: true, phone: true },
    });
    expect(await screen.findByTestId('social-coming-soon')).toHaveTextContent(
      'Muy pronto podrás entrar con Apple y Google. De momento, usa tu correo o tu teléfono.',
    );
    expect(screen.getByTestId('or-divider')).toBeTruthy();
    await press('continue-phone');
    expect(router.push).toHaveBeenCalledWith('/auth/phone');
  });

  it('con todos los métodos activos no hay aviso', async () => {
    await renderAuth(<LandingScreen />, {
      providers: { apple: true, google: true, emailPassword: true, phone: true },
    });
    expect(await screen.findByText('Continuar con correo')).toBeTruthy();
    expect(screen.queryByTestId('social-coming-soon')).toBeNull();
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
    expect(await screen.findByTestId('social-apple')).not.toBeDisabled();
    expect(screen.getByTestId('social-google')).toBeDisabled();
    expect(screen.getByTestId('social-coming-soon')).toHaveTextContent(
      /entrar con Google y teléfono\./,
    );
  });

  it('no ofrece demo ni perfiles ficticios (Fase 14)', async () => {
    await renderAuth(<LandingScreen />);
    await screen.findByTestId('continue-email');
    expect(screen.queryByTestId('enter-demo')).toBeNull();
    expect(screen.queryByText(/demo|ficticio|sin cuenta/i)).toBeNull();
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
