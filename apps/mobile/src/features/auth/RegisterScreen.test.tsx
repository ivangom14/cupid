/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError } from '@/domain/auth';

import { getPendingEmail, getPendingPassword, setPendingEmail } from './pendingEmail';
import { RegisterScreen } from './RegisterScreen';
import { renderAuth, router } from './testSupport';

jest.mock('expo-router', () => require('./testSupport').routerMock);

beforeEach(() => {
  jest.clearAllMocks();
  setPendingEmail(null);
});

const press = async (id: string) => fireEvent.press(await screen.findByTestId(id));
const type = async (id: string, text: string) =>
  fireEvent.changeText(await screen.findByTestId(id), text);

async function fill(email = 'ana@example.com', password = 'una-frase-larga-1') {
  await type('register-email', email);
  await type('register-password', password);
}

describe('RegisterScreen', () => {
  it('valida correo, contraseña y documentos sin llamar a la API', async () => {
    const { auth } = await renderAuth(<RegisterScreen />);
    await press('register-submit');
    expect(await screen.findByTestId('register-email-error')).toBeTruthy();
    expect(screen.getByTestId('register-password-error')).toBeTruthy();
    expect(screen.getByTestId('docs-error')).toBeTruthy();
    expect(auth.register).not.toHaveBeenCalled();
  });

  it('contraseña corta (<10) se rechaza en el cliente', async () => {
    const { auth } = await renderAuth(<RegisterScreen />);
    await fill('ana@example.com', 'corta');
    await press('check-terms_of_use');
    await press('check-privacy_notice');
    await press('register-submit');
    expect(await screen.findByTestId('register-password-error')).toHaveTextContent(/10/);
    expect(auth.register).not.toHaveBeenCalled();
  });

  it('casillas separadas: obligatorias y una opcional desmarcada', async () => {
    await renderAuth(<RegisterScreen />);
    const terms = await screen.findByTestId('check-terms_of_use');
    expect(terms).not.toBeChecked();
    expect(screen.getByTestId('check-privacy_notice')).not.toBeChecked();
    expect(screen.getByTestId('check-marketing_emails')).not.toBeChecked();
    expect(screen.queryByTestId('check-sensitive_profile_data')).toBeNull();
    await press('check-terms_of_use');
    expect(screen.getByTestId('check-terms_of_use')).toBeChecked();
    expect(screen.getByTestId('check-privacy_notice')).not.toBeChecked();
    // La versión y la marca de borrador se ven en «Leer los documentos», no en las casillas.
    expect(screen.queryByText(/Versión|borrador/)).toBeNull();
  });

  it('registra con los documentos aceptados (sin opcionales) y pasa a verificar', async () => {
    const { auth } = await renderAuth(<RegisterScreen />);
    await fill();
    await press('check-terms_of_use');
    await press('check-privacy_notice');
    await press('register-submit');
    await waitFor(() =>
      expect(auth.register).toHaveBeenCalledWith({
        email: 'ana@example.com',
        password: 'una-frase-larga-1',
        acceptedDocuments: [
          { kind: 'terms_of_use', version: '2026-12-dev' },
          { kind: 'privacy_notice', version: '2026-12-dev' },
        ],
      }),
    );
    expect(router.replace).toHaveBeenCalledWith('/auth/verify');
    expect(getPendingEmail()).toBe('ana@example.com');
    expect(getPendingPassword()).toBe('una-frase-larga-1');
  });

  it('incluye el opcional solo si se marca', async () => {
    const { auth } = await renderAuth(<RegisterScreen />);
    await fill();
    await press('check-terms_of_use');
    await press('check-privacy_notice');
    await press('check-marketing_emails');
    await press('register-submit');
    await waitFor(() => expect(auth.register).toHaveBeenCalled());
    const call = (auth.register as jest.Mock).mock.calls[0][0];
    expect(call.acceptedDocuments).toHaveLength(3);
  });

  it('error del servidor traducido y sin navegar', async () => {
    await renderAuth(<RegisterScreen />, {
      register: jest
        .fn()
        .mockRejectedValue(
          new AuthError({ kind: 'api', status: 422, code: 'password_too_common' }),
        ),
    });
    await fill();
    await press('check-terms_of_use');
    await press('check-privacy_notice');
    await press('register-submit');
    expect(await screen.findByText(/demasiado común/)).toBeTruthy();
    expect(router.replace).not.toHaveBeenCalled();
  });

  it('evita el doble envío', async () => {
    let finish: () => void = () => undefined;
    const register = jest.fn(() => new Promise<void>((r) => (finish = r)));
    await renderAuth(<RegisterScreen />, { register });
    await fill();
    await press('check-terms_of_use');
    await press('check-privacy_notice');
    await press('register-submit');
    await press('register-submit');
    expect(register).toHaveBeenCalledTimes(1);
    finish();
    await waitFor(() => expect(router.replace).toHaveBeenCalled());
  });

  it('muestra el error de red al cargar los documentos y permite reintentar', async () => {
    const getLegalDocuments = jest.fn().mockRejectedValueOnce(new AuthError({ kind: 'network' }));
    await renderAuth(<RegisterScreen />, { getLegalDocuments });
    expect(await screen.findByText(/No hay conexión/)).toBeTruthy();
    getLegalDocuments.mockResolvedValue([]);
    fireEvent.press(screen.getByText('Reintentar'));
    await waitFor(() => expect(getLegalDocuments).toHaveBeenCalledTimes(2));
  });
});
