/* eslint-disable @typescript-eslint/no-require-imports */
import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { AuthError } from '@/domain/auth';

import { AccountDisabledScreen } from './AccountDisabledScreen';
import { AuthGate } from './gates';
import { LegalDocumentsScreen } from './LegalDocumentsScreen';
import { SessionExpiredScreen } from './SessionExpiredScreen';
import { account, DOCS, renderAuth, router } from './testSupport';
import { Linking, Text } from 'react-native';

jest.mock('expo-router', () => require('./testSupport').routerMock);

beforeEach(() => jest.clearAllMocks());

const press = async (id: string) => fireEvent.press(await screen.findByTestId(id));

describe('SessionExpiredScreen', () => {
  it('lleva a iniciar sesión o permite salir', async () => {
    const { auth } = await renderAuth(<SessionExpiredScreen />, { status: 'expired' });
    expect(await screen.findByText('Tu sesión ha caducado')).toBeTruthy();
    await press('expired-login');
    expect(router.replace).toHaveBeenCalledWith('/auth/login');
    await press('expired-signout');
    await waitFor(() => expect(auth.signOut).toHaveBeenCalled());
  });
});

describe('AccountDisabledScreen', () => {
  it('explica y permite usar otra cuenta', async () => {
    const { auth } = await renderAuth(<AccountDisabledScreen />, { status: 'disabled' });
    expect(await screen.findByText('Cuenta deshabilitada')).toBeTruthy();
    await press('disabled-signout');
    await waitFor(() => expect(auth.signOut).toHaveBeenCalled());
  });

  it('muestra los canales configurados y la web de eliminación', async () => {
    const openURL = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined as never);
    await renderAuth(<AccountDisabledScreen />, {
      status: 'disabled',
      getContacts: jest.fn(() =>
        Promise.resolve({
          safetyEmail: 'seguridad@cupii.test',
          privacyEmail: null,
          childSafetyEmail: null,
          supportUrl: null,
        }),
      ),
    });
    await press('contact-safetyEmail');
    expect(openURL).toHaveBeenCalledWith('mailto:seguridad@cupii.test');
    expect(screen.getByTestId('contact-privacyEmail-pending')).toBeTruthy();
    await press('disabled-web-deletion');
    expect(openURL).toHaveBeenLastCalledWith(expect.stringMatching(/\/cuenta\/eliminar\/$/));
    openURL.mockRestore();
  });
});

describe('LegalDocumentsScreen', () => {
  it('marca los textos como borrador pendiente de revisión jurídica', async () => {
    await renderAuth(<LegalDocumentsScreen />);
    expect(await screen.findByTestId('doc-terms_of_use')).toBeTruthy();
    expect(screen.getByTestId('legal-draft-notice')).toHaveTextContent(
      /Borrador — pendiente de revisión jurídica/,
    );
    expect(screen.getAllByText('Versión 2026-12-dev').length).toBeGreaterThan(0);
    expect(screen.queryByTestId('read-terms_of_use')).toBeNull();
  });

  it('ofrece el texto completo cuando hay url', async () => {
    const openURL = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined as never);
    await renderAuth(<LegalDocumentsScreen />, {
      getLegalDocuments: jest.fn(() => Promise.resolve([{ ...DOCS[0]!, url: '/legal/terminos/' }])),
    });
    await press('read-terms_of_use');
    expect(openURL).toHaveBeenCalledWith(expect.stringMatching(/\/legal\/terminos\/$/));
    openURL.mockRestore();
  });

  it('error de red con reintento', async () => {
    const getLegalDocuments = jest.fn().mockRejectedValueOnce(new AuthError({ kind: 'network' }));
    await renderAuth(<LegalDocumentsScreen />, { getLegalDocuments });
    expect(await screen.findByText(/No hay conexión/)).toBeTruthy();
    getLegalDocuments.mockResolvedValue([]);
    fireEvent.press(screen.getByText('Reintentar'));
    await waitFor(() => expect(getLegalDocuments).toHaveBeenCalledTimes(2));
  });
});

describe('AuthGate', () => {
  const child = <Text>contenido</Text>;
  it('deja pasar si la ruta lógica está permitida', async () => {
    await renderAuth(<AuthGate allow={['landing']}>{child}</AuthGate>);
    expect(await screen.findByText('contenido')).toBeTruthy();
  });
  it('redirige a «/» si no', async () => {
    await renderAuth(<AuthGate allow={['landing']}>{child}</AuthGate>, {
      status: 'signedIn',
      account: account(),
    });
    expect(await screen.findByTestId('redirect')).toHaveTextContent('/');
    expect(screen.queryByText('contenido')).toBeNull();
  });
  it('en carga muestra el estado de carga, sin redirigir', async () => {
    await renderAuth(<AuthGate allow={['app']}>{child}</AuthGate>, { status: 'loading' });
    expect(await screen.findByLabelText('Cargando…')).toBeTruthy();
    expect(screen.queryByTestId('redirect')).toBeNull();
  });
});
