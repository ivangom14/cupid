/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError, type Account, type AuthErrorCode } from '@/domain/auth';
import { account, renderAuth, router } from '@/features/auth/testSupport';

import { AccountScreen } from './AccountScreen';
import { AddEmailScreen } from './AddEmailScreen';
import { CreatePasswordScreen } from './CreatePasswordScreen';
import { PhoneMethodScreen } from './PhoneMethodScreen';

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
const signedIn = (a: Account = account()) => ({ status: 'signedIn' as const, account: a });
const apiError = (status: number, code: AuthErrorCode) =>
  new AuthError({ kind: 'api', status, code });

const providers = {
  apple: true,
  google: true,
  emailPassword: true,
  phone: true,
  phoneRegions: ['ES'],
};
const GOOGLE = { provider: 'google' as const, emailHint: null, linkedAt: '2026-12-01T00:00:00Z' };
const PHONE = { hint: '+34 ••• ••• 678', linkedAt: '2026-12-01T00:00:00Z' };
const phoneOnly = account({
  email: null,
  emailVerified: false,
  methods: { password: false, identities: [], phone: PHONE },
});

describe('Métodos de acceso', () => {
  it('una fila por método; el único no se puede quitar', async () => {
    await renderAuth(<AccountScreen />, { ...signedIn(phoneOnly), providers });
    for (const id of ['method-password', 'method-phone', 'method-apple', 'method-google']) {
      expect(await screen.findByTestId(id)).toBeTruthy();
    }
    expect(screen.getByTestId('phone-status')).toHaveTextContent('Vinculado (+34 ••• ••• 678)');
    expect(screen.queryByTestId('remove-phone')).toBeNull();
    expect(screen.getByTestId('only-method-phone')).toHaveTextContent(/único método de acceso/);
    expect(screen.queryByTestId('verify-email')).toBeNull();
    await press('add-email-method');
    expect(router.push).toHaveBeenCalledWith('/account/email');
    await press('edit-phone');
    expect(router.push).toHaveBeenCalledWith('/account/phone');
  });

  it('con Apple/Google ocultos solo se ve una identidad ya vinculada (para poder quitarla)', async () => {
    mockSocial.visible = false;
    const a = account();
    await renderAuth(<AccountScreen />, {
      ...signedIn(account({ methods: { ...a.methods, identities: [GOOGLE] } })),
      providers,
    });
    expect(await screen.findByTestId('method-google')).toBeTruthy();
    expect(screen.queryByTestId('method-apple')).toBeNull();
    expect(screen.queryByTestId('link-apple')).toBeNull();
  });

  it('quitar el número pide confirmación', async () => {
    const { auth } = await renderAuth(<AccountScreen />, {
      ...signedIn(account({ methods: { password: true, identities: [], phone: PHONE } })),
      providers,
    });
    await press('remove-phone');
    expect(auth.unlinkPhone).not.toHaveBeenCalled();
    await press('remove-cancel');
    expect(screen.queryByTestId('remove-confirm')).toBeNull();
    await press('remove-phone');
    await press('remove-confirm');
    await waitFor(() => expect(auth.unlinkPhone).toHaveBeenCalled());
    await waitFor(() => expect(screen.queryByTestId('remove-confirm')).toBeNull());
  });

  it('quitar la contraseña pide la actual y explica el error', async () => {
    const removePassword = jest
      .fn()
      .mockRejectedValueOnce(apiError(401, 'invalid_credentials'))
      .mockResolvedValue(undefined);
    await renderAuth(<AccountScreen />, {
      ...signedIn(account({ methods: { password: true, identities: [], phone: PHONE } })),
      providers,
      removePassword,
    });
    await press('remove-password');
    await press('remove-confirm');
    expect(await screen.findByTestId('remove-password-input-error')).toBeTruthy();
    expect(removePassword).not.toHaveBeenCalled();
    await type('remove-password-input', 'mala');
    await press('remove-confirm');
    expect(await screen.findByText('La contraseña no es correcta.')).toBeTruthy();
    await type('remove-password-input', 'la-buena-123');
    await press('remove-confirm');
    await waitFor(() => expect(removePassword).toHaveBeenLastCalledWith('la-buena-123'));
  });

  it('identidad de otra cuenta: explica que no se unen cuentas', async () => {
    await renderAuth(<AccountScreen />, {
      ...signedIn(),
      providers,
      linkProvider: jest.fn().mockRejectedValue(apiError(409, 'identity_in_use')),
    });
    await press('link-google');
    expect(await screen.findByText(/no unimos cuentas automáticamente/)).toBeTruthy();
  });

  it('proveedores y teléfono no operativos quedan desactivados', async () => {
    await renderAuth(<AccountScreen />, signedIn());
    expect(await screen.findByTestId('link-apple')).toBeDisabled();
    expect(screen.getByTestId('link-google')).toBeDisabled();
    expect(screen.getByTestId('edit-phone')).toBeDisabled();
  });
});

describe('PhoneMethodScreen', () => {
  const toCodeStep = async () => {
    await type('phone-input', '612345678');
    await press('phone-send');
    await screen.findByTestId('phone-code');
  };

  it('vincula el número con el código', async () => {
    const { auth } = await renderAuth(<PhoneMethodScreen />, { ...signedIn(), providers });
    expect(await screen.findByText('Añadir número')).toBeTruthy();
    await toCodeStep();
    expect(auth.requestLinkPhoneCode).toHaveBeenCalledWith('612345678', 'ES');
    await type('phone-code', '123456');
    await press('phone-continue');
    await waitFor(() => expect(auth.linkPhone).toHaveBeenCalledWith('612345678', 'ES', '123456'));
    await press('phone-done');
    expect(router.replace).toHaveBeenCalledWith('/account');
  });

  it('número de otra cuenta: mensaje claro, sin unir cuentas', async () => {
    await renderAuth(<PhoneMethodScreen />, {
      ...signedIn(),
      providers,
      linkPhone: jest.fn().mockRejectedValue(apiError(409, 'phone_in_use')),
    });
    await toCodeStep();
    await type('phone-code', '123456');
    await press('phone-continue');
    expect(
      await screen.findByText(
        /Ese número ya está asociado a otra cuenta de cupii.*no unimos cuentas automáticamente/,
      ),
    ).toBeTruthy();
    expect(screen.queryByTestId('phone-done')).toBeNull();
  });
});

describe('AddEmailScreen', () => {
  const toCodeStep = async () => {
    await type('add-email', ' nueva@example.com ');
    await press('email-send');
    await screen.findByTestId('phone-code');
  };

  it('cuenta sin contraseña: la pide, la valida y añade el correo', async () => {
    const { auth } = await renderAuth(<AddEmailScreen />, signedIn(phoneOnly));
    await press('email-send');
    expect(await screen.findByTestId('add-email-error')).toBeTruthy();
    await toCodeStep();
    expect(auth.requestAddEmailCode).toHaveBeenCalledWith('nueva@example.com');
    expect(screen.getByTestId('email-sent-notice')).toHaveTextContent(
      /Si la dirección está disponible, te llegará un código/,
    );
    await type('phone-code', '123456');
    await press('email-submit');
    expect(await screen.findByTestId('add-email-password-error')).toBeTruthy();
    expect(auth.addEmail).not.toHaveBeenCalled();
    await type('add-email-password', 'una-contraseña-larga');
    await press('email-submit');
    await waitFor(() =>
      expect(auth.addEmail).toHaveBeenCalledWith(
        'nueva@example.com',
        '123456',
        'una-contraseña-larga',
      ),
    );
    expect(await screen.findByTestId('email-done')).toBeTruthy();
  });

  it('con contraseña no la pide; correo de otra cuenta se explica', async () => {
    const addEmail = jest.fn().mockRejectedValue(apiError(409, 'email_in_use'));
    await renderAuth(<AddEmailScreen />, {
      ...signedIn(account({ email: null, emailVerified: false })),
      addEmail,
    });
    await toCodeStep();
    expect(screen.queryByTestId('add-email-password')).toBeNull();
    await type('phone-code', '123456');
    await press('email-submit');
    expect(await screen.findByText(/Ese correo ya está asociado a otra cuenta/)).toBeTruthy();
    expect(addEmail).toHaveBeenCalledWith('nueva@example.com', '123456', undefined);
  });
});

const social = account({
  methods: {
    password: false,
    identities: [{ provider: 'google', linkedAt: '2026-12-01T00:00:00Z', emailHint: null }],
  },
});

describe('Crear contraseña', () => {
  const fill = async (first: string, second = first) => {
    await type('create-password-new', first);
    await type('create-password-again', second);
    await press('create-password-submit');
  };

  it('se ofrece a una cuenta con correo verificado y sin contraseña', async () => {
    await renderAuth(<AccountScreen />, signedIn(social));
    await press('create-password');
    expect(router.push).toHaveBeenCalledWith('/account/create-password');
  });

  it('no se ofrece si ya hay contraseña', async () => {
    await renderAuth(<AccountScreen />, signedIn());
    await screen.findByTestId('change-password');
    expect(screen.queryByTestId('create-password')).toBeNull();
  });

  it('valida, exige que coincidan y crea la contraseña', async () => {
    const { auth } = await renderAuth(<CreatePasswordScreen />, signedIn(social));
    await fill('corta');
    expect(await screen.findByTestId('create-password-new-error')).toBeTruthy();
    await fill('una-contraseña-larga', 'otra-distinta-larga');
    expect(await screen.findByText('Las contraseñas no coinciden.')).toBeTruthy();
    expect(auth.setPassword).not.toHaveBeenCalled();
    await fill('una-contraseña-larga');
    await waitFor(() => expect(auth.setPassword).toHaveBeenCalledWith('una-contraseña-larga'));
    expect(
      await screen.findByText('Contraseña creada: ya puedes entrar con tu correo'),
    ).toBeTruthy();
  });

  it.each([
    [403, 'reauthentication_required', /en los 10 minutos siguientes/],
    [409, 'email_not_verified', /Primero verifica tu correo/],
    [422, 'password_too_common', /demasiado común/],
  ] as const)('%s %s se explica', async (status, code, text) => {
    await renderAuth(<CreatePasswordScreen />, {
      ...signedIn(social),
      setPassword: jest.fn().mockRejectedValue(apiError(status, code)),
    });
    await fill('una-contraseña-larga');
    expect(await screen.findByText(text)).toBeTruthy();
    expect(screen.queryByTestId('create-password-done')).toBeNull();
  });
});

describe('Correo sin verificar', () => {
  const unverified = account({ emailVerified: false });

  it('permite verificarlo o añadir otro', async () => {
    await renderAuth(<AccountScreen />, signedIn(unverified));
    expect(await screen.findByTestId('verify-email')).toBeTruthy();
    expect(screen.queryByTestId('create-password')).toBeNull();
    await press('add-email-method');
    expect(router.push).toHaveBeenCalledWith('/account/email');
  });

  it('sustituye la dirección sin pedir contraseña si ya la hay', async () => {
    const { auth } = await renderAuth(<AddEmailScreen />, signedIn(unverified));
    await type('add-email', 'otra@example.com');
    await press('email-send');
    await type('phone-code', '123456');
    await press('email-submit');
    await waitFor(() =>
      expect(auth.addEmail).toHaveBeenCalledWith('otra@example.com', '123456', undefined),
    );
  });
});
