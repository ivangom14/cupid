// Fase 8: Centro de seguridad, bloqueados, guía, denuncias, medidas, apelaciones, suspensión,
// errores, cambio de cuenta y regresión de la demo.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react-native';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { Text } from 'react-native';

import { createApiRepositories, createApiTransport } from '@/data/api';
import { createMockRepositories } from '@/data/mock';
import { AuthError } from '@/domain/auth/types';
import { translateError } from '@/data/api/errors';
import { ScopedProviders } from '@/features/auth/ScopedProviders';
import { authValue } from '@/features/auth/testSupport';
import { errorMessage } from '@/features/profile-editor/messages';
import { ProfileValidationError, ScopeDisposedError } from '@/domain/profile';
import { RecommendationsScreen } from '@/features/recommendations/RecommendationsScreen';
import { CupidScreen } from '@/features/cupid/CupidScreen';
import { AuthContext } from '@/session/authContext';
import { apiError, createFakeApi } from '@/test/fakeApi';
import { installFakeSafety, measure } from '@/test/fakeSafety';
import { renderWithProviders } from '@/test/utils';

import { BlockedPeopleScreen } from './BlockedPeopleScreen';
import { CommunityGuideScreen } from './CommunityGuideScreen';
import { MeasuresScreen } from './MeasuresScreen';
import { MyReportsScreen } from './MyReportsScreen';
import { SafetyCenterScreen } from './SafetyCenterScreen';
import { SuspendedScreen, SuspensionGuard } from './SuspendedScreen';
import { BLOCKS_KEY, SAFETY_STATUS_KEY, useSafetySignals } from './hooks';

const mockPush = jest.fn();
const mockReplace = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({
    replace: mockReplace,
    push: mockPush,
    back: jest.fn(),
    canGoBack: () => true,
  }),
  router: { push: (p: string) => mockPush(p), replace: (p: string) => mockReplace(p) },
}));

const ACCOUNT = { kind: 'account', accountId: 'acc-a' } as const;
const signedIn = { status: 'signedIn', scope: ACCOUNT } as const;
const block = (id: string, name: string | null) => ({
  id,
  createdAt: '2026-12-10T10:00:00Z',
  person: { firstName: name },
  source: 'recommendation' as const,
});

function setup(init: Parameters<typeof installFakeSafety>[1] = {}) {
  const api = createFakeApi();
  const safety = installFakeSafety(api, init);
  return { api, safety, repositories: createApiRepositories(api.transport) };
}
const show = (ui: React.ReactElement, repositories: ReturnType<typeof setup>['repositories']) =>
  renderWithProviders(ui, { auth: signedIn, repositories });

beforeEach(() => {
  mockPush.mockClear();
  mockReplace.mockClear();
});

describe('Centro de seguridad', () => {
  it('shows the entries, the 112 notice and never promises safety', async () => {
    const { repositories } = setup({ restricted: ['contact'] });
    await show(<SafetyCenterScreen />, repositories);
    expect(screen.getByText(/llama al 112/)).toBeTruthy();
    expect(screen.getByText(/no puede garantizar tu seguridad/)).toBeTruthy();
    expect(await screen.findByTestId('safety-limited')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('open-blocked'));
    expect(mockPush).toHaveBeenCalledWith('/safety/blocked');
    await fireEvent.press(screen.getByTestId('open-guide'));
    await fireEvent.press(screen.getByTestId('open-reports'));
    await fireEvent.press(screen.getByTestId('open-measures'));
    expect(mockPush).toHaveBeenCalledWith('/safety/measures');
  });

  it('guide: norms, tips and help lines from the server, with the draft notice', async () => {
    const { repositories } = setup();
    await show(<CommunityGuideScreen />, repositories);
    expect(await screen.findByText('Respeto ante todo')).toBeTruthy();
    expect(screen.getByText('Antes de quedar')).toBeTruthy();
    expect(screen.getByText(/Borrador/)).toBeTruthy();
    expect(
      screen.getByText('Si tú o alguien está en peligro inmediato, llama al 112.'),
    ).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Llamar al 016' })).toBeTruthy();
  });
});

describe('Personas bloqueadas', () => {
  it('lists blocks (paginated), unblocks with confirmation and restores nothing', async () => {
    const { api, safety, repositories } = setup({
      blocks: [block('b1', 'Lucía'), block('b2', null), block('b3', 'Marta')],
      pageSize: 2,
    });
    await show(<BlockedPeopleScreen />, repositories);
    expect(await screen.findByText('Lucía')).toBeTruthy();
    expect(screen.getByText('Persona sin nombre')).toBeTruthy();
    expect(screen.queryByText('Marta')).toBeNull();
    await fireEvent.press(screen.getByRole('button', { name: 'Ver más' }));
    expect(await screen.findByText('Marta')).toBeTruthy();

    await fireEvent.press(screen.getByTestId('unblock-b1'));
    expect(screen.getByText('¿Desbloquear a Lucía?')).toBeTruthy();
    expect(screen.getByText(/No se restaura nada/)).toBeTruthy();
    expect(api.calls.some((c) => c.method === 'DELETE')).toBe(false);
    await fireEvent.press(screen.getByTestId('unblock-confirm-button'));
    await waitFor(() => expect(screen.queryByText('Lucía')).toBeNull());
    expect(safety.blocks.map((b) => b.id)).toEqual(['b2', 'b3']);
    expect(api.calls.find((c) => c.method === 'DELETE')!.path).toBe('/safety/blocks/b1');
    expect(api.calls.some((c) => c.path.startsWith('/recommendations'))).toBe(false);
  });

  it('cancel keeps the block; empty state is natural; failures show a generic text', async () => {
    const { api, safety, repositories } = setup({ blocks: [block('b1', 'Lucía')] });
    await show(<BlockedPeopleScreen />, repositories);
    await fireEvent.press(await screen.findByTestId('unblock-b1'));
    await fireEvent.press(screen.getByRole('button', { name: 'Cancelar' }));
    expect(screen.queryByTestId('unblock-confirm')).toBeNull();
    await fireEvent.press(screen.getByTestId('unblock-b1'));
    api.failNext('DELETE /safety/blocks', apiError(503, 'x'));
    await fireEvent.press(screen.getByTestId('unblock-confirm-button'));
    expect(await screen.findByTestId('unblock-error')).toBeTruthy();
    expect(safety.blocks).toHaveLength(1);
  });

  it('shows the empty state', async () => {
    const { repositories } = setup();
    await show(<BlockedPeopleScreen />, repositories);
    expect(await screen.findByText('No has bloqueado a nadie')).toBeTruthy();
  });
});

describe('Mis denuncias', () => {
  it('shows only a generic status', async () => {
    const { repositories } = setup({
      reports: [
        {
          id: 'r1',
          category: 'harassment',
          targetKind: 'recommendation',
          status: 'in_review',
          createdAt: '2026-12-10T10:00:00Z',
        },
      ],
    });
    await show(<MyReportsScreen />, repositories);
    expect(await screen.findByText('Acoso o insistencia')).toBeTruthy();
    expect(screen.getByText('En revisión')).toBeTruthy();
    expect(screen.queryByText(/sanci|infracci|culpable/i)).toBeNull();
  });
});

describe('Medidas y apelaciones', () => {
  it('appeals with an optional statement (≤1000), once, and shows the pending state', async () => {
    const { api, safety, repositories } = setup({
      measures: {
        items: [measure('m1', { kind: 'restrict_contact', reason: 'harassment' })],
        hiddenPhotos: [{ photoId: 'p1', state: 'removed' }],
        removedFields: [{ field: 'about.bio', createdAt: '2026-12-10T10:00:00Z' }],
      },
    });
    await show(<MeasuresScreen />, repositories);
    expect(await screen.findByText('Contacto limitado')).toBeTruthy();
    expect(screen.getByText('Motivo: Acoso o insistencia')).toBeTruthy();
    expect(screen.getByText('Foto 1: retirada')).toBeTruthy();
    expect(screen.getByTestId('removed-fields')).toBeTruthy();
    expect(screen.getByText(/Apelar no pausa la medida/)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('appeal-m1-open'));
    await fireEvent.changeText(screen.getByTestId('appeal-statement'), 'Fue un malentendido');
    expect(screen.getByText('19/1000')).toBeTruthy();
    expect(api.calls.some((c) => c.method === 'POST')).toBe(false);
    await fireEvent.press(screen.getByTestId('appeal-send'));
    expect(await screen.findByTestId('appeal-sent')).toBeTruthy();
    expect(safety.appealRequests).toHaveLength(1);
    expect(safety.appealRequests[0]).toMatchObject({
      measureId: 'm1',
      statement: 'Fue un malentendido',
    });
    expect(await screen.findByText('Apelación: Recibida')).toBeTruthy();
    expect(screen.queryByTestId('appeal-m1-open')).toBeNull();
  });

  it('shows the outcome of a resolved appeal and an unappealable measure has no button', async () => {
    const { repositories } = setup({
      measures: {
        items: [
          measure('m1', {
            appeal: {
              id: 'a1',
              status: 'upheld',
              createdAt: '2026-12-11T10:00:00Z',
              outcome: 'upheld',
            },
          }),
          measure('m2', { appealable: false, kind: 'suspension_temporary' }),
        ],
        hiddenPhotos: [],
        removedFields: [],
      },
    });
    await show(<MeasuresScreen />, repositories);
    expect(await screen.findByText('Apelación: Estimada')).toBeTruthy();
    expect(screen.getByText(/la medida se ha retirado/)).toBeTruthy();
    expect(screen.queryByTestId('appeal-m2-open')).toBeNull();
  });

  it('maps errors: existing appeal, offline, and keeps the form open for a retry', async () => {
    const { api, repositories } = setup({
      measures: { items: [measure('m1')], hiddenPhotos: [], removedFields: [] },
    });
    await show(<MeasuresScreen />, repositories);
    await fireEvent.press(await screen.findByTestId('appeal-m1-open'));
    api.failNext('POST /me/measures', apiError(409, 'appeal_exists'));
    await fireEvent.press(screen.getByTestId('appeal-send'));
    expect(await screen.findByText('Ya has enviado una apelación para esta medida.')).toBeTruthy();
    api.failNext('POST /me/measures', new AuthError({ kind: 'network' }));
    await fireEvent.press(screen.getByTestId('appeal-send'));
    expect(
      await screen.findByText('Sin conexión con el servidor. Inténtalo de nuevo.'),
    ).toBeTruthy();
    await fireEvent.press(screen.getByTestId('appeal-cancel'));
    expect(screen.getByTestId('appeal-m1-open')).toBeTruthy();
  });

  it('empty state when there are no measures', async () => {
    const { repositories } = setup();
    await show(<MeasuresScreen />, repositories);
    expect(await screen.findByText('No tienes medidas activas')).toBeTruthy();
  });
});

describe('Cuenta suspendida', () => {
  it('replaces the app with the suspended screen and its allowed exits', async () => {
    const { repositories } = setup({ suspended: true });
    const signOut = jest.fn(() => Promise.resolve());
    await renderWithProviders(
      <SuspensionGuard>
        <Text>app</Text>
      </SuspensionGuard>,
      { auth: { ...signedIn, signOut }, repositories },
    );
    expect(await screen.findByTestId('suspended-screen')).toBeTruthy();
    expect(screen.queryByText('app')).toBeNull();
    await fireEvent.press(screen.getByTestId('suspended-measures'));
    expect(mockPush).toHaveBeenCalledWith('/safety/measures');
    await fireEvent.press(screen.getByTestId('suspended-center'));
    expect(mockPush).toHaveBeenCalledWith('/safety');
    await fireEvent.press(screen.getByTestId('suspended-account'));
    expect(mockPush).toHaveBeenCalledWith('/account');
    await fireEvent.press(screen.getByTestId('suspended-sign-out'));
    expect(signOut).toHaveBeenCalled();
  });

  it('lets a normal account through', async () => {
    const { repositories } = setup();
    await show(
      <SuspensionGuard>
        <Text>app</Text>
      </SuspensionGuard>,
      repositories,
    );
    expect(await screen.findByText('app')).toBeTruthy();
  });

  it('a 403 account_suspended from ANY route flips the app to the suspended screen', async () => {
    const api = createFakeApi();
    installFakeSafety(api, { suspended: true });
    let emit: (s: 'suspended' | 'restricted') => void = () => undefined;
    const transport = {
      ...api.transport,
      subscribeSafety: (l: (s: 'suspended' | 'restricted') => void) => {
        emit = l;
        return () => undefined;
      },
    };
    const client = new QueryClient();
    function Probe() {
      useSafetySignals();
      return null;
    }
    const value = authValue({ status: 'signedIn', scope: ACCOUNT, transport });
    await render(
      <QueryClientProvider client={client}>
        <AuthContext.Provider value={value}>
          <Probe />
        </AuthContext.Provider>
      </QueryClientProvider>,
    );
    await act(async () => emit('suspended'));
    expect(client.getQueryData<{ suspended: boolean }>(SAFETY_STATUS_KEY)?.suspended).toBe(true);
    client.clear();
  });

  it('the transport reports 403 account_suspended / capability_restricted to listeners only', async () => {
    const seen: string[] = [];
    let next: unknown = new AuthError({
      kind: 'api',
      status: 403,
      code: 'account_suspended' as never,
    });
    const transport = createApiTransport(
      {
        authorized: () => Promise.reject(next),
        authorizedUpload: () => Promise.reject(next),
      } as never,
      { loadBlob: jest.fn(), absoluteUrl: (p: string) => p } as never,
    );
    transport.subscribeSafety!((s) => seen.push(s));
    await expect(transport.request({ method: 'GET', path: '/x' })).rejects.toBe(next);
    next = new AuthError({ kind: 'api', status: 403, code: 'capability_restricted' as never });
    await expect(transport.request({ method: 'GET', path: '/x' })).rejects.toBe(next);
    next = new AuthError({ kind: 'api', status: 403, code: 'consent_required' as never });
    await expect(transport.request({ method: 'GET', path: '/x' })).rejects.toBe(next);
    expect(seen).toEqual(['suspended', 'restricted']);
  });

  it('SuspendedScreen standalone renders the generic title', async () => {
    const { repositories } = setup();
    await show(<SuspendedScreen />, repositories);
    expect(screen.getByText('Tu cuenta está suspendida')).toBeTruthy();
  });
});

describe('Textos y errores del perfil', () => {
  it('422 profile_text_not_allowed becomes an error on the field', () => {
    const e = translateError(
      new AuthError({
        kind: 'api',
        status: 422,
        code: 'profile_text_not_allowed' as never,
        field: 'about.bio',
      }),
    );
    expect(e).toBeInstanceOf(ProfileValidationError);
    const first = (e as ProfileValidationError).errors[0]!;
    expect(first.field).toBe('about.bio');
    expect(errorMessage(first.code, first.field)).toMatch(/enlaces ni correos/);
  });
});

describe('Cambio de cuenta y aislamiento', () => {
  const A = { kind: 'account', accountId: 'acc-a' } as const;
  const B = { kind: 'account', accountId: 'acc-b' } as const;
  const tree = (client: QueryClient, scope: typeof A | typeof B | null) => (
    <QueryClientProvider client={client}>
      <AuthContext.Provider value={authValue({ status: scope ? 'signedIn' : 'signedOut', scope })}>
        <ScopedProviders>{null}</ScopedProviders>
      </AuthContext.Provider>
    </QueryClientProvider>
  );

  it('A → B empties blocks and status; a disposed repository answers nothing', async () => {
    await AsyncStorage.clear();
    const client = new QueryClient();
    const view = await render(tree(client, A));
    client.setQueryData(BLOCKS_KEY, { pages: [{ items: [block('b1', 'Lucía')] }] });
    client.setQueryData(SAFETY_STATUS_KEY, { suspended: true, restricted: [], policyVersion: '' });
    await act(async () => view.rerender(tree(client, B)));
    expect(client.getQueryData(BLOCKS_KEY)).toBeUndefined();
    expect(client.getQueryData(SAFETY_STATUS_KEY)).toBeUndefined();

    const { api, repositories } = setup();
    repositories.dispose();
    await expect(repositories.safety.listBlocks()).rejects.toBeInstanceOf(ScopeDisposedError);
    expect(api.calls).toHaveLength(0);
  });

  it('the safety code never uses local storage', () => {
    const dir = __dirname;
    const files = readdirSync(dir).filter((f) => /\.tsx?$/.test(f) && !/\.test\./.test(f));
    expect(files.length).toBeGreaterThan(8);
    for (const f of files) {
      expect(readFileSync(join(dir, f), 'utf8')).not.toMatch(
        /AsyncStorage|localStorage|SecureStore/,
      );
    }
  });
});

describe('Demo (regresión)', () => {
  it('Para ti: bloquear es local, marcado «Demo», nunca llama a la API y retira la propuesta', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    await renderWithProviders(<RecommendationsScreen />, { repositories });
    const first = (await repositories.recommendations.list())[0]!;
    await screen.findByTestId(`rec-${first.id}`);
    await fireEvent.press(screen.getByTestId('rec-safety-menu'));
    expect(screen.getByTestId('safety-demo-note')).toBeTruthy();
    expect(screen.getByTestId('safety-demo-tag')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('safety-block'));
    await fireEvent.press(screen.getByTestId('block-confirm'));
    await fireEvent.press(await screen.findByTestId('block-finish'));
    await waitFor(() => expect(screen.queryByTestId(`rec-${first.id}`)).toBeNull());
    const blocks = await repositories.safety.listBlocks();
    expect(blocks.items).toHaveLength(1);
    expect(repositories.safety.source).toBe('mock');
  });

  it('Cupido demo: denunciar saca la pareja sin voto', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    await renderWithProviders(<CupidScreen />, { repositories, onboardingSeen: true });
    const counter = await screen.findByTestId('session-counter');
    const before = within(counter).getByText(/evaluadas?/).props.children;
    const card = await screen.findByTestId('swipe-card');
    const label = card.props.accessibilityLabel as string;
    await fireEvent.press(screen.getByTestId('pair-safety-menu'));
    await fireEvent.press(screen.getByTestId('safety-report'));
    await fireEvent.press(await screen.findByTestId('safety-pick-a'));
    await fireEvent.press(await screen.findByRole('radio', { name: 'Spam o publicidad' }));
    await fireEvent.press(screen.getByTestId('report-next'));
    await fireEvent.press(screen.getByTestId('report-review'));
    await fireEvent.press(screen.getByTestId('report-send'));
    await fireEvent.press(await screen.findByTestId('report-finish'));
    await waitFor(() =>
      expect(screen.getByTestId('swipe-card').props.accessibilityLabel).not.toBe(label),
    );
    expect(
      within(screen.getByTestId('session-counter')).getByText(/evaluadas?/).props.children,
    ).toEqual(before);
    const reports = await repositories.safety.listReports();
    expect(reports.items).toHaveLength(1);
  });

  it('the demo center has no suspension, measures or appeals', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    expect((await repositories.safety.getStatus()).suspended).toBe(false);
    expect((await repositories.safety.getMeasures()).items).toEqual([]);
    await repositories.demo!.reset();
    expect((await repositories.safety.listBlocks()).items).toEqual([]);
  });
});
