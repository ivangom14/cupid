/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError } from '@/domain/auth';
import { pickBirthDate } from '@/features/profile-editor/testSupport';

import { RequirementsScreen } from './RequirementsScreen';
import { account, renderAuth, router } from './testSupport';

jest.mock('expo-router', () => require('./testSupport').routerMock);

beforeEach(() => jest.clearAllMocks());

const press = async (id: string) => fireEvent.press(await screen.findByTestId(id));
const year = new Date().getFullYear();

const withAge = () =>
  renderAuth(<RequirementsScreen />, {
    status: 'signedIn',
    account: account({ ageStatus: 'undeclared', birthDate: null, requirements: ['declare_age'] }),
  });

describe('RequirementsScreen', () => {
  it('edad: avisa de que es declarada y no verificada', async () => {
    await withAge();
    expect(await screen.findByTestId('age-notice')).toHaveTextContent(/no la verifica/);
    expect(screen.queryByTestId('pending-documents')).toBeNull();
  });

  it('exige fecha y confirmación de mayoría de edad', async () => {
    const { auth } = await withAge();
    await press('requirements-submit');
    expect(await screen.findByText('Confirma que eres mayor de 18 años.')).toBeTruthy();
    expect(auth.declareAge).not.toHaveBeenCalled();
  });

  // Mañana hace 18 años: siempre menor de edad. El reloj se fija a mediados del año en curso para
  // que esa fecha caiga siempre en un año que el selector ofrece (también el 31 de diciembre).
  it('menor de 18: se envía y queda bloqueado', async () => {
    jest.useFakeTimers({ now: new Date(year, 5, 15, 12), advanceTimers: true });
    const tomorrow = new Date(year, 5, 16, 12);
    const declareAge = jest.fn(() =>
      Promise.reject(new AuthError({ kind: 'api', status: 422, code: 'underage' })),
    );
    await renderAuth(<RequirementsScreen />, {
      status: 'signedIn',
      account: account({ ageStatus: 'undeclared', birthDate: null, requirements: ['declare_age'] }),
      declareAge,
    });
    await pickBirthDate(
      String(tomorrow.getDate()),
      String(tomorrow.getMonth() + 1),
      String(year - 18),
    );
    await press('confirm-adult');
    await press('requirements-submit');
    expect(await screen.findByTestId('age-locked-screen')).toBeTruthy();
    expect(declareAge).toHaveBeenCalled();
    expect(screen.queryByTestId('requirements-submit')).toBeNull();
    jest.useRealTimers();
  });

  it('403 age_declaration_locked: pantalla de bloqueo sin reintento', async () => {
    const { auth } = await renderAuth(<RequirementsScreen />, {
      status: 'signedIn',
      account: account({ ageStatus: 'undeclared', birthDate: null, requirements: ['declare_age'] }),
      declareAge: jest.fn(() =>
        Promise.reject(new AuthError({ kind: 'api', status: 403, code: 'age_declaration_locked' })),
      ),
    });
    await pickBirthDate('15', '6', '1995');
    await press('confirm-adult');
    await press('requirements-submit');
    expect(await screen.findByTestId('age-locked-screen')).toBeTruthy();
    expect(screen.queryByTestId('confirm-adult')).toBeNull();
    expect(auth.refreshAccount).toHaveBeenCalled();
  });

  it('cuenta ya bloqueada: eliminar o cerrar sesión, con contactos pendientes', async () => {
    const { auth } = await renderAuth(<RequirementsScreen />, {
      status: 'signedIn',
      account: account({
        ageStatus: 'undeclared',
        birthDate: null,
        requirements: ['declare_age'],
        ageDeclarationLocked: true,
      }),
    });
    expect(await screen.findByText(/solo para mayores de 18 años/)).toBeTruthy();
    expect(await screen.findByTestId('contact-safetyEmail-pending')).toHaveTextContent(
      /Canal pendiente de configurar/,
    );
    await press('age-locked-delete');
    expect(router.push).toHaveBeenCalledWith('/account/delete');
    await press('age-locked-signout');
    await waitFor(() => expect(auth.signOut).toHaveBeenCalled());
  });

  it('declara la edad y continúa', async () => {
    const { auth } = await withAge();
    await pickBirthDate('15', '6', '1995');
    await press('confirm-adult');
    await press('requirements-submit');
    await waitFor(() => expect(auth.declareAge).toHaveBeenCalledWith('1995-06-15', true));
    expect(router.replace).toHaveBeenCalledWith('/');
  });

  it('errores de la API traducidos (fecha ya declarada)', async () => {
    const { AuthError } = jest.requireActual('@/domain/auth');
    await renderAuth(<RequirementsScreen />, {
      status: 'signedIn',
      account: account({ ageStatus: 'undeclared', birthDate: null, requirements: ['declare_age'] }),
      declareAge: jest
        .fn()
        .mockRejectedValue(new AuthError({ kind: 'api', status: 409, code: 'birth_date_locked' })),
    });
    await pickBirthDate('15', '6', '1995');
    await press('confirm-adult');
    await press('requirements-submit');
    expect(await screen.findByText(/ya está declarada/)).toBeTruthy();
  });

  it('documentos pendientes: acepta cada uno y luego declara la edad', async () => {
    const { auth } = await renderAuth(<RequirementsScreen />, {
      status: 'signedIn',
      account: account({
        ageStatus: 'undeclared',
        birthDate: null,
        requirements: ['accept_documents', 'declare_age'],
        consents: [
          {
            kind: 'terms_of_use',
            version: '2026-12-dev',
            current: true,
            required: true,
            status: 'accepted',
            recordedAt: '2026-12-01T00:00:00Z',
          },
        ],
      }),
    });
    expect(await screen.findByTestId('check-privacy_notice')).toBeTruthy();
    expect(screen.queryByTestId('check-terms_of_use')).toBeNull();
    await pickBirthDate('15', '6', '1995');
    await press('confirm-adult');
    await press('requirements-submit');
    expect(await screen.findByText('Acepta los documentos para continuar.')).toBeTruthy();
    await press('check-privacy_notice');
    await press('requirements-submit');
    await waitFor(() =>
      expect(auth.updateConsents).toHaveBeenCalledWith([
        { kind: 'privacy_notice', version: '2026-12-dev', granted: true },
      ]),
    );
    expect(auth.declareAge).toHaveBeenCalledWith('1995-06-15', true);
  });

  it('precarga la fecha de la cuenta si existe', async () => {
    await renderAuth(<RequirementsScreen />, {
      status: 'signedIn',
      account: account({
        ageStatus: 'undeclared',
        birthDate: '1990-03-04',
        requirements: ['declare_age'],
      }),
    });
    expect(await screen.findByTestId('field-birthDate-year')).toHaveAccessibilityValue({
      text: '1990',
    });
  });
});
