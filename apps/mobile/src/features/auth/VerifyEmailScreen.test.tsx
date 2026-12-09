/* eslint-disable @typescript-eslint/no-require-imports */
import { act, fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError } from '@/domain/auth';

import { getPendingPassword, setPendingCredentials, setPendingEmail } from './pendingEmail';
import { renderAuth, router, account } from './testSupport';
import { VerifyEmailScreen } from './VerifyEmailScreen';

jest.mock('expo-router', () => require('./testSupport').routerMock);

beforeEach(() => {
  jest.clearAllMocks();
  setPendingCredentials('ana@example.com', 'una-frase-larga-1');
});
afterEach(() => jest.useRealTimers());

const press = async (id: string) => fireEvent.press(await screen.findByTestId(id));
const type = async (id: string, text: string) =>
  fireEvent.changeText(await screen.findByTestId(id), text);

describe('VerifyEmailScreen', () => {
  it('sin correo pendiente vuelve al registro', async () => {
    setPendingEmail(null);
    await renderAuth(<VerifyEmailScreen />);
    expect(await screen.findByTestId('redirect')).toHaveTextContent('/auth/register');
  });

  it('el campo es de código de un solo uso y solo admite 6 dígitos', async () => {
    await renderAuth(<VerifyEmailScreen />);
    const field = await screen.findByTestId('verify-code');
    expect(field.props.autoComplete).toBe('one-time-code');
    await type('verify-code', '12a34-5678');
    expect(screen.getByTestId('verify-code').props.value).toBe('123456');
  });

  it('exige los 6 dígitos', async () => {
    const { auth } = await renderAuth(<VerifyEmailScreen />);
    await type('verify-code', '123');
    await press('verify-submit');
    expect(await screen.findByTestId('verify-code-error')).toBeTruthy();
    expect(auth.verifyEmail).not.toHaveBeenCalled();
  });

  it('verifica y entra', async () => {
    const { auth } = await renderAuth(<VerifyEmailScreen />);
    await type('verify-code', '123456');
    await press('verify-submit');
    await waitFor(() =>
      expect(auth.verifyEmail).toHaveBeenCalledWith(
        'ana@example.com',
        '123456',
        'una-frase-larga-1',
      ),
    );
    expect(router.replace).toHaveBeenCalledWith('/');
  });

  it('código incorrecto: mensaje genérico en español', async () => {
    await renderAuth(<VerifyEmailScreen />, {
      verifyEmail: jest
        .fn()
        .mockRejectedValue(
          new AuthError({ kind: 'api', status: 400, code: 'invalid_or_expired_code' }),
        ),
    });
    await type('verify-code', '123456');
    await press('verify-submit');
    expect(await screen.findByText(/no es válido o ha caducado/)).toBeTruthy();
  });

  it('reenvío con cuenta atrás de 60 s', async () => {
    jest.useFakeTimers();
    const { auth } = await renderAuth(<VerifyEmailScreen />);
    const resend = await screen.findByTestId('resend-code');
    expect(resend).toBeDisabled();
    expect(screen.getByText('Reenviar código en 60 s')).toBeTruthy();
    for (let i = 0; i < 60; i++) {
      await act(async () => {
        jest.advanceTimersByTime(1000);
      });
    }
    expect(screen.getByText('Reenviar código')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('resend-code'));
    await waitFor(() => expect(auth.resendVerification).toHaveBeenCalledWith('ana@example.com'));
    expect(await screen.findByText('Reenviar código en 60 s')).toBeTruthy();
  });

  it('con la contraseña en memoria no la vuelve a pedir; al verificar se borra', async () => {
    await renderAuth(<VerifyEmailScreen />);
    expect(screen.queryByTestId('verify-password')).toBeNull();
    await type('verify-code', '123456');
    await press('verify-submit');
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith('/'));
    expect(getPendingPassword()).toBeNull();
  });

  it('tras recargar (sin contraseña en memoria) la pide y la envía', async () => {
    // Simula la recarga: solo queda el correo, sin contraseña.
    setPendingEmail(null);
    setPendingEmail('ana@example.com');
    const { auth } = await renderAuth(<VerifyEmailScreen />);
    const field = await screen.findByTestId('verify-password');
    expect(field.props.autoComplete).toBe('current-password');
    await type('verify-code', '123456');
    await press('verify-submit');
    expect(await screen.findByTestId('verify-password-error')).toBeTruthy();
    expect(auth.verifyEmail).not.toHaveBeenCalled();
    await type('verify-password', 'mi-contraseña-1');
    await press('verify-submit');
    await waitFor(() =>
      expect(auth.verifyEmail).toHaveBeenCalledWith('ana@example.com', '123456', 'mi-contraseña-1'),
    );
  });

  it('muestra el aviso de correo sin verificar que deja el inicio de sesión', async () => {
    setPendingCredentials(
      'ana@example.com',
      'x-contraseña-larga',
      'Tu correo aún no está verificado. Te hemos enviado un código nuevo.',
    );
    await renderAuth(<VerifyEmailScreen />);
    expect(await screen.findByTestId('resend-notice')).toHaveTextContent(/aún no está verificado/);
  });

  it('cambiar correo vuelve al registro', async () => {
    await renderAuth(<VerifyEmailScreen />);
    await press('change-email');
    expect(router.replace).toHaveBeenCalledWith('/auth/register');
  });

  it('con sesión usa el correo de la cuenta y pide el código por la API autenticada', async () => {
    setPendingEmail(null);
    const { auth } = await renderAuth(<VerifyEmailScreen />, {
      status: 'signedIn',
      account: account({ emailVerified: false, requirements: ['verify_email'] }),
    });
    expect(await screen.findByText(/ana@example.com/)).toBeTruthy();
    await press('resend-code');
    await waitFor(() => expect(auth.requestVerificationEmail).toHaveBeenCalled());
    expect(screen.queryByTestId('change-email')).toBeNull();
  });
});
