/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError } from '@/domain/auth';

import { LoginScreen } from './LoginScreen';
import {
  getPendingEmail,
  getPendingNotice,
  getPendingPassword,
  setPendingEmail,
} from './pendingEmail';
import { renderAuth, router } from './testSupport';

jest.mock('expo-router', () => require('./testSupport').routerMock);

beforeEach(() => {
  jest.clearAllMocks();
  setPendingEmail(null);
});

const press = async (id: string) => fireEvent.press(await screen.findByTestId(id));
const type = async (id: string, text: string) =>
  fireEvent.changeText(await screen.findByTestId(id), text);

describe('LoginScreen', () => {
  it('pide correo y contraseña', async () => {
    const { auth } = await renderAuth(<LoginScreen />);
    await press('login-submit');
    expect(await screen.findByTestId('login-email-error')).toBeTruthy();
    expect(screen.getByTestId('login-password-error')).toBeTruthy();
    expect(auth.signIn).not.toHaveBeenCalled();
  });

  it('el campo usa el autocompletado de contraseña actual', async () => {
    await renderAuth(<LoginScreen />);
    const field = await screen.findByTestId('login-password');
    expect(field.props.autoComplete).toBe('current-password');
    expect(field.props.secureTextEntry).toBe(true);
  });

  it('inicia sesión con el correo recortado', async () => {
    const { auth } = await renderAuth(<LoginScreen />);
    await type('login-email', '  ana@example.com ');
    await type('login-password', 'cualquiera');
    await press('login-submit');
    await waitFor(() => expect(auth.signIn).toHaveBeenCalledWith('ana@example.com', 'cualquiera'));
    expect(router.replace).toHaveBeenCalledWith('/');
  });

  it.each([
    [{ kind: 'api', status: 401, code: 'invalid_credentials' }, /correo o la contraseña/],
    [{ kind: 'api', status: 429, code: 'rate_limited', retryAfterSeconds: 45 }, /45 segundos/],
    [{ kind: 'api', status: 403, code: 'account_disabled' }, /deshabilitada/],
    [{ kind: 'unavailable' }, /no está disponible/],
    [{ kind: 'network' }, /No hay conexión/],
  ] as const)('error %j se traduce', async (failure, text) => {
    await renderAuth(<LoginScreen />, {
      signIn: jest.fn().mockRejectedValue(new AuthError(failure)),
    });
    await type('login-email', 'ana@example.com');
    await type('login-password', 'cualquiera');
    await press('login-submit');
    expect(await screen.findByText(text)).toBeTruthy();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it('enlaces a recuperar contraseña y crear cuenta', async () => {
    await renderAuth(<LoginScreen />);
    await press('to-forgot');
    expect(router.push).toHaveBeenCalledWith('/auth/forgot');
    await press('to-register');
    expect(router.replace).toHaveBeenCalledWith('/auth/register');
  });

  it('correo sin verificar: guarda credenciales en memoria, reenvía código y va a verificar', async () => {
    const { auth } = await renderAuth(<LoginScreen />, {
      signIn: jest
        .fn()
        .mockRejectedValue(new AuthError({ kind: 'api', status: 403, code: 'email_not_verified' })),
    });
    await type('login-email', 'ana@example.com');
    await type('login-password', 'una-frase-larga-1');
    await press('login-submit');
    await waitFor(() => expect(auth.resendVerification).toHaveBeenCalledWith('ana@example.com'));
    expect(router.replace).toHaveBeenCalledWith('/auth/verify');
    expect(getPendingEmail()).toBe('ana@example.com');
    expect(getPendingPassword()).toBe('una-frase-larga-1');
    expect(getPendingNotice()).toBe(
      'Tu correo aún no está verificado. Te hemos enviado un código nuevo.',
    );
  });
});

describe('LoginScreen · teléfono', () => {
  it('ofrece entrar con el teléfono solo si está activo', async () => {
    await renderAuth(<LoginScreen />);
    await screen.findByTestId('login-submit');
    expect(screen.queryByTestId('to-phone')).toBeNull();
  });

  it('navega al flujo de teléfono', async () => {
    await renderAuth(<LoginScreen />, {
      providers: { apple: false, google: false, emailPassword: true, phone: true },
    });
    await press('to-phone');
    expect(router.push).toHaveBeenCalledWith('/auth/phone');
  });
});
