/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError } from '@/domain/auth';

import { ForgotPasswordScreen } from './ForgotPasswordScreen';
import { renderAuth, router } from './testSupport';

jest.mock('expo-router', () => require('./testSupport').routerMock);

beforeEach(() => jest.clearAllMocks());

const press = async (id: string) => fireEvent.press(await screen.findByTestId(id));
const type = async (id: string, text: string) =>
  fireEvent.changeText(await screen.findByTestId(id), text);

describe('ForgotPasswordScreen', () => {
  it('valida el correo', async () => {
    const { auth } = await renderAuth(<ForgotPasswordScreen />);
    await press('forgot-submit');
    expect(await screen.findByTestId('forgot-email-error')).toBeTruthy();
    expect(auth.forgotPassword).not.toHaveBeenCalled();
  });

  it('correo → código y contraseña nueva → confirmación', async () => {
    const { auth } = await renderAuth(<ForgotPasswordScreen />);
    await type('forgot-email', 'ana@example.com');
    await press('forgot-submit');
    await waitFor(() => expect(auth.forgotPassword).toHaveBeenCalledWith('ana@example.com'));
    const pass = await screen.findByTestId('reset-password');
    expect(pass.props.autoComplete).toBe('new-password');
    await type('reset-code', '123456');
    await type('reset-password', 'una-contraseña-nueva');
    await press('reset-submit');
    await waitFor(() =>
      expect(auth.resetPassword).toHaveBeenCalledWith(
        'ana@example.com',
        '123456',
        'una-contraseña-nueva',
      ),
    );
    expect(await screen.findByText('Contraseña actualizada')).toBeTruthy();
    await press('done-login');
    expect(router.replace).toHaveBeenCalledWith('/auth/login');
  });

  it('valida código y contraseña en el segundo paso', async () => {
    const { auth } = await renderAuth(<ForgotPasswordScreen />);
    await type('forgot-email', 'ana@example.com');
    await press('forgot-submit');
    await press('reset-submit');
    expect(await screen.findByTestId('reset-code-error')).toBeTruthy();
    expect(screen.getByTestId('reset-password-error')).toBeTruthy();
    expect(auth.resetPassword).not.toHaveBeenCalled();
  });

  it('código caducado: mensaje y se queda en el paso', async () => {
    await renderAuth(<ForgotPasswordScreen />, {
      resetPassword: jest
        .fn()
        .mockRejectedValue(
          new AuthError({ kind: 'api', status: 400, code: 'invalid_or_expired_code' }),
        ),
    });
    await type('forgot-email', 'ana@example.com');
    await press('forgot-submit');
    await type('reset-code', '123456');
    await type('reset-password', 'una-contraseña-nueva');
    await press('reset-submit');
    expect(await screen.findByText(/no es válido o ha caducado/)).toBeTruthy();
  });

  it('429 con tiempo de espera', async () => {
    await renderAuth(<ForgotPasswordScreen />, {
      forgotPassword: jest
        .fn()
        .mockRejectedValue(
          new AuthError({ kind: 'api', status: 429, code: 'rate_limited', retryAfterSeconds: 120 }),
        ),
    });
    await type('forgot-email', 'ana@example.com');
    await press('forgot-submit');
    expect(await screen.findByText(/2 minutos/)).toBeTruthy();
  });
});
