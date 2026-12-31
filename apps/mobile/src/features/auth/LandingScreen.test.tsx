/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError } from '@/domain/auth';

import { LandingScreen } from './LandingScreen';
import { renderAuth, router } from './testSupport';

jest.mock('expo-router', () => require('./testSupport').routerMock);

// Interruptor de Apple/Google (config/authMethods): oculto por decisión del propietario; las pruebas
// de los proveedores lo encienden para seguir cubriendo ese código.
const mockSocial = { visible: false };
jest.mock('@/config/authMethods', () => ({
  get SOCIAL_SIGN_IN_VISIBLE() {
    return mockSocial.visible;
  },
}));

beforeEach(() => {
  jest.clearAllMocks();
  mockSocial.visible = false;
});

/** Simula el hueco libre que mide la pantalla (la escena recibe ese hueco menos el separador de 16). */
const layoutHeroSlot = (height: number) =>
  fireEvent(screen.getByTestId('hero-slot'), 'layout', {
    nativeEvent: { layout: { x: 0, y: 0, width: 360, height } },
  });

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

  it('solo correo y teléfono: Apple y Google no se muestran (decisión de cierre de la Fase 14)', async () => {
    await renderAuth(<LandingScreen />, {
      providers: { apple: true, google: true, emailPassword: true, phone: true },
    });
    expect(await screen.findByTestId('continue-phone')).not.toBeDisabled();
    expect(screen.getByTestId('continue-email')).toBeTruthy();
    expect(screen.queryByTestId('social-apple')).toBeNull();
    expect(screen.queryByTestId('social-google')).toBeNull();
    expect(screen.queryByText(/Apple|Google/)).toBeNull();
    expect(screen.queryByTestId('social-coming-soon')).toBeNull();
  });

  it('teléfono y correo están en el pie fijo, con el separador entre ambos', async () => {
    await renderAuth(<LandingScreen />, {
      providers: { apple: false, google: false, emailPassword: true, phone: true },
    });
    expect(await screen.findByTestId('or-divider')).toBeTruthy();
    await press('continue-phone');
    expect(router.push).toHaveBeenCalledWith('/auth/phone');
  });

  it('sin SMS configurado: teléfono desactivado y el aviso solo lo cita a él', async () => {
    const { auth } = await renderAuth(<LandingScreen />);
    const phone = await screen.findByTestId('continue-phone');
    expect(phone).toBeDisabled();
    expect(screen.getByTestId('social-coming-soon')).toHaveTextContent(
      'Muy pronto podrás entrar con teléfono. De momento, usa tu correo.',
    );
    fireEvent.press(phone);
    expect(auth.signInWithProvider).not.toHaveBeenCalled();
    expect(router.push).not.toHaveBeenCalled();
  });

  it('la escena se ajusta al hueco libre y se omite si no cabe (sin scroll)', async () => {
    await renderAuth(<LandingScreen />);
    await screen.findByTestId('continue-email');
    expect(screen.queryByTestId('landing-hero')).toBeNull(); // aún sin medir
    layoutHeroSlot(256);
    expect(await screen.findByTestId('landing-hero')).toHaveStyle({ height: 240 });
    layoutHeroSlot(900);
    expect(await screen.findByTestId('landing-hero')).toHaveStyle({ height: 300 }); // máximo
    layoutHeroSlot(120);
    await waitFor(() => expect(screen.queryByTestId('landing-hero')).toBeNull()); // no cabe ni al mínimo
  });

  it('portada animada ilustrada: accesible como imagen, sin fotos ni perfiles reales', async () => {
    await renderAuth(<LandingScreen />);
    await screen.findByTestId('continue-email');
    layoutHeroSlot(316);
    const hero = await screen.findByTestId('landing-hero');
    expect(hero.props.accessibilityLabel).toMatch(/la comunidad dice ¡Flechazo! y tú decides/);
    // Los personajes son ilustraciones (Portrait), nunca ProfilePhoto.
    expect(screen.queryByTestId('profile-photo')).toBeNull();
  });

  it('navega a registro y a iniciar sesión', async () => {
    await renderAuth(<LandingScreen />);
    await press('continue-email');
    expect(router.push).toHaveBeenCalledWith('/auth/register');
    await press('have-account');
    expect(router.push).toHaveBeenCalledWith('/auth/login');
  });

  it('no ofrece demo ni perfiles ficticios (Fase 14)', async () => {
    await renderAuth(<LandingScreen />);
    await screen.findByTestId('continue-email');
    expect(screen.queryByTestId('enter-demo')).toBeNull();
    expect(screen.queryByText(/demo|ficticio|sin cuenta/i)).toBeNull();
  });
});

describe('LandingScreen con Apple/Google reactivados (config/authMethods)', () => {
  beforeEach(() => {
    mockSocial.visible = true;
  });

  it('sin credenciales muestra Apple y Google desactivados, con aviso, y no llama a nada', async () => {
    const { auth } = await renderAuth(<LandingScreen />);
    const google = await screen.findByTestId('social-google');
    expect(screen.getByTestId('social-apple')).toBeDisabled();
    expect(google).toBeDisabled();
    expect(screen.getByTestId('social-coming-soon')).toHaveTextContent(
      'Muy pronto podrás entrar con Apple, Google y teléfono. De momento, usa tu correo.',
    );
    fireEvent.press(google);
    expect(auth.signInWithProvider).not.toHaveBeenCalled();
  });

  it('solo activa los proveedores configurados', async () => {
    await renderAuth(<LandingScreen />, {
      providers: { apple: true, google: false, emailPassword: true, phone: true },
    });
    expect(await screen.findByTestId('social-apple')).not.toBeDisabled();
    expect(screen.getByTestId('social-google')).toBeDisabled();
    expect(screen.getByTestId('social-coming-soon')).toHaveTextContent(
      'Muy pronto podrás entrar con Google. De momento, usa tu correo o tu teléfono.',
    );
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
