/* eslint-disable @typescript-eslint/no-require-imports */
import AsyncStorage from '@react-native-async-storage/async-storage';
import { act, fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError, type AuthErrorCode } from '@/domain/auth';

import { PhoneScreen } from './PhoneScreen';
import { CODE_SENT, renderAuth, router } from './testSupport';

jest.mock('expo-router', () => require('./testSupport').routerMock);

beforeEach(() => jest.clearAllMocks());
afterEach(() => jest.useRealTimers());

const press = async (id: string) => fireEvent.press(await screen.findByTestId(id));
const type = async (id: string, text: string) =>
  fireEvent.changeText(await screen.findByTestId(id), text);

const apiError = (status: number, code: AuthErrorCode, retryAfterSeconds?: number) =>
  new AuthError({ kind: 'api', status, code, retryAfterSeconds });

const providers = {
  apple: false,
  google: false,
  emailPassword: true,
  phone: true,
  phoneRegions: ['ES', 'FR', 'PT', 'IT', 'DE', 'GB', 'US', 'MX', 'AR', 'CO'],
};

const toCodeStep = async () => {
  await type('phone-input', '612 345 678');
  await press('phone-send');
  await screen.findByTestId('phone-code');
};

const advance = async (seconds: number) => {
  for (let i = 0; i < seconds; i += 1) {
    await act(() => jest.advanceTimersByTimeAsync(1000));
  }
};

describe('PhoneScreen', () => {
  it('España +34 por defecto, campos con autocompletado de teléfono y de código SMS', async () => {
    await renderAuth(<PhoneScreen />, { providers });
    expect(await screen.findByText(/España \(\+34\)/)).toBeTruthy();
    const input = screen.getByTestId('phone-input');
    expect(input.props.autoComplete).toBe('tel');
    expect(input.props.textContentType).toBe('telephoneNumber');
    expect(input.props.keyboardType).toBe('phone-pad');
    await toCodeStep();
    const code = screen.getByTestId('phone-code');
    expect(code.props.textContentType).toBe('oneTimeCode');
    expect(code.props.autoComplete).toBe('sms-otp');
  });

  it('elige otro país con el buscador y lo envía al servidor', async () => {
    const { auth } = await renderAuth(<PhoneScreen />, { providers });
    await press('country-picker');
    await type('country-search', 'mexico');
    expect(screen.queryByTestId('country-option-ES')).toBeNull();
    await press('country-option-MX');
    await type('phone-input', '55 1234 5678');
    await press('phone-send');
    await waitFor(() => expect(auth.requestPhoneCode).toHaveBeenCalledWith('55 1234 5678', 'MX'));
  });

  it('un número no plausible no se envía; el error del servidor se explica', async () => {
    const requestPhoneCode = jest
      .fn()
      .mockRejectedValueOnce(apiError(422, 'phone_invalid'))
      .mockRejectedValueOnce(apiError(422, 'phone_not_supported'));
    await renderAuth(<PhoneScreen />, { providers, requestPhoneCode });
    await type('phone-input', '12');
    await press('phone-send');
    expect(await screen.findByTestId('phone-input-error')).toBeTruthy();
    expect(requestPhoneCode).not.toHaveBeenCalled();
    await type('phone-input', '912345678');
    await press('phone-send');
    expect(await screen.findByText(/no parece un móvil válido/)).toBeTruthy();
    await press('phone-send');
    expect(await screen.findByText(/números de ese país/)).toBeTruthy();
    expect(screen.queryByTestId('phone-code')).toBeNull();
  });

  it('muestra el número enmascarado y entra con el código, sin guardar nada', async () => {
    const setItem = jest.spyOn(AsyncStorage, 'setItem');
    const { auth } = await renderAuth(<PhoneScreen />, { providers });
    await toCodeStep();
    expect(screen.getByTestId('phone-sent-to')).toHaveTextContent(/\+34 ••• ••• 678/);
    await press('phone-continue');
    expect(await screen.findByTestId('phone-code-error')).toBeTruthy();
    await type('phone-code', '123456');
    await press('phone-continue');
    await waitFor(() =>
      expect(auth.verifyPhone).toHaveBeenCalledWith({
        phone: '612 345 678',
        region: 'ES',
        code: '123456',
        acceptedDocuments: undefined,
      }),
    );
    expect(router.replace).toHaveBeenCalledWith('/');
    expect(setItem).not.toHaveBeenCalled();
    expect(router.push).not.toHaveBeenCalled();
  });

  it('código incorrecto: mensaje, se puede reenviar tras la cuenta atrás', async () => {
    jest.useFakeTimers();
    const { auth } = await renderAuth(<PhoneScreen />, {
      providers,
      verifyPhone: jest.fn().mockRejectedValue(apiError(400, 'invalid_or_expired_code')),
    });
    await toCodeStep();
    await type('phone-code', '000000');
    await press('phone-continue');
    expect(await screen.findByText(/no es válido o ha caducado/)).toBeTruthy();
    expect(screen.getByTestId('phone-resend')).toBeDisabled();
    expect(screen.getByText(`Reenviar código en ${CODE_SENT.resendAfterSeconds} s`)).toBeTruthy();
    await advance(CODE_SENT.resendAfterSeconds);
    await press('phone-resend');
    await waitFor(() => expect(auth.requestPhoneCode).toHaveBeenCalledTimes(2));
    expect(await screen.findByTestId('phone-notice')).toBeTruthy();
    expect(screen.queryByText(/no es válido o ha caducado/)).toBeNull();
  });

  it('429 al pedir el código: respeta Retry-After y bloquea el botón', async () => {
    jest.useFakeTimers();
    const requestPhoneCode = jest
      .fn()
      .mockRejectedValueOnce(apiError(429, 'rate_limited', 45))
      .mockResolvedValue(CODE_SENT);
    await renderAuth(<PhoneScreen />, { providers, requestPhoneCode });
    await type('phone-input', '612345678');
    await press('phone-send');
    expect(await screen.findByText(/Vuelve a probar en 45 segundos/)).toBeTruthy();
    expect(screen.getByTestId('phone-send')).toBeDisabled();
    await press('phone-send');
    expect(requestPhoneCode).toHaveBeenCalledTimes(1);
    await advance(45);
    await press('phone-send');
    expect(await screen.findByTestId('phone-code')).toBeTruthy();
  });

  it('cuenta nueva: pide los documentos y reintenta con el mismo código', async () => {
    const verifyPhone = jest
      .fn()
      .mockRejectedValueOnce(apiError(422, 'documents_required'))
      .mockResolvedValue(undefined);
    await renderAuth(<PhoneScreen />, { providers, verifyPhone });
    await toCodeStep();
    await type('phone-code', '123456');
    await press('phone-continue');
    expect(await screen.findByTestId('check-terms_of_use')).toBeTruthy();
    expect(screen.queryByTestId('check-adult_declaration')).toBeNull();
    expect(screen.getByTestId('phone-continue')).toBeDisabled();
    await press('check-terms_of_use');
    await press('check-privacy_notice');
    await press('phone-continue');
    await waitFor(() =>
      expect(verifyPhone).toHaveBeenLastCalledWith({
        phone: '612 345 678',
        region: 'ES',
        code: '123456',
        acceptedDocuments: [
          { kind: 'terms_of_use', version: '2026-12-dev' },
          { kind: 'privacy_notice', version: '2026-12-dev' },
        ],
      }),
    );
    expect(router.replace).toHaveBeenCalledWith('/');
  });

  it('cambiar número vuelve al primer paso', async () => {
    await renderAuth(<PhoneScreen />, { providers });
    await toCodeStep();
    await press('phone-change');
    expect(await screen.findByTestId('phone-input')).toBeTruthy();
  });

  it('409 por carrera y servicio caído se explican en español', async () => {
    const verifyPhone = jest
      .fn()
      .mockRejectedValueOnce(apiError(409, 'invalid_request'))
      .mockRejectedValueOnce(new AuthError({ kind: 'unavailable' }));
    await renderAuth(<PhoneScreen />, { providers, verifyPhone });
    await toCodeStep();
    await type('phone-code', '123456');
    await press('phone-continue');
    expect(await screen.findByText(/Inténtalo de nuevo\./)).toBeTruthy();
    await press('phone-continue');
    expect(await screen.findByText(/no está disponible/)).toBeTruthy();
  });

  it('sin teléfono activo no ofrece el formulario', async () => {
    await renderAuth(<PhoneScreen />);
    expect(await screen.findByTestId('phone-unavailable')).toBeTruthy();
    expect(screen.queryByTestId('phone-input')).toBeNull();
  });
});
