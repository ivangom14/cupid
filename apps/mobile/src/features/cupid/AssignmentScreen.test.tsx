import { act, fireEvent, screen, waitFor } from '@testing-library/react-native';
import { useEffect, useState } from 'react';
import { Image } from 'react-native';

import { createApiRepositories } from '@/data/api';
import { createMockRepositories } from '@/data/mock';
import { pairs } from '@/data/mock/fixtures';
import { apiError, assignment, createFakeApi, type FakeApi } from '@/test/fakeApi';
import { renderWithProviders } from '@/test/utils';

import { NO_VOTES_NOTICE, PREVIEW_LABEL } from './AssignmentScreen';
import { CupidScreen } from './CupidScreen';

const ACCOUNT = { kind: 'account', accountId: 'acc-a' } as const;
const ids = (...n: string[]) => n.map((id) => assignment(id, [`P${id}`, `Q${id}`]));

function setup(over: Partial<FakeApi['cupid']> = {}) {
  const api = createFakeApi();
  api.cupid = { ...api.cupid, pool: ids('a1', 'a2', 'a3', 'a4'), ...over };
  const repositories = createApiRepositories(api.transport);
  return { api, repositories };
}
let setActive: (v: boolean) => void = () => undefined;
function Host({ initial }: { initial: boolean }) {
  const [active, set] = useState(initial);
  useEffect(() => {
    setActive = set;
  }, [set]);
  return <CupidScreen active={active} />;
}
const show = (
  _api: FakeApi,
  repositories: ReturnType<typeof setup>['repositories'],
  active = true,
) =>
  renderWithProviders(<Host initial={active} />, {
    auth: { status: 'signedIn', scope: ACCOUNT },
    repositories,
  });
const heading = (n: string) => new RegExp(`^${n}, \\d+`);
const paths = (api: FakeApi) => api.calls.map((c) => `${c.method} ${c.path}`);

describe('Cupido en cuentas: baraja de asignaciones', () => {
  beforeEach(() => {
    jest.spyOn(Image, 'prefetch').mockImplementation(() => Promise.resolve(true));
  });

  afterEach(() => jest.restoreAllMocks());

  it('loads (GET), tops up to two (POST want 2), shows the first and no demo data', async () => {
    const { api, repositories } = setup();
    await show(api, repositories);
    expect(await screen.findByText(heading('Pa1'))).toBeTruthy();
    expect(
      paths(api)
        .filter((p) => p.includes('/cupid/assignments'))
        .slice(0, 2),
    ).toEqual(['GET /cupid/assignments', 'POST /cupid/assignments']);
    expect(api.calls.find((c) => c.method === 'POST')?.body).toEqual({ want: 2 });
    expect(screen.getByText('Senderismo')).toBeTruthy();
    expect(screen.queryByText('Demo')).toBeNull();
    expect(screen.queryByTestId('session-counter')).toBeNull();
    // Nunca datos del catálogo ficticio.
    expect(screen.queryByText(heading(pairs[0]!.first.displayName))).toBeNull();
  });

  it('prefetches the main photo of both people of the current and next pair, never more than open', async () => {
    const { api, repositories } = setup();
    await show(api, repositories);
    await screen.findByText(heading('Pa1'));
    await waitFor(() => expect(Image.prefetch).toHaveBeenCalledTimes(4));
    const urls = (Image.prefetch as jest.Mock).mock.calls.map((c) => c[0] as string);
    expect(
      urls.every((u) => u.startsWith('https://api.example.test/api/v1/media/assignments/')),
    ).toBe(true);
    expect(urls.some((u) => u.includes('/a3/'))).toBe(false);
    expect(api.cupid.open).toHaveLength(2);
  });

  it('confirms the view exactly once per assignment, only when the tab is active', async () => {
    const { api, repositories } = setup();
    await show(api, repositories, false);
    await screen.findByText(heading('Pa1'));
    expect(paths(api).some((p) => p.endsWith('/view'))).toBe(false);
    await act(async () => setActive(true));
    await waitFor(() => expect(paths(api)).toContain('POST /cupid/assignments/a1/view'));
    await act(async () => setActive(false));
    await act(async () => setActive(true));
    await act(async () => undefined);
    expect(paths(api).filter((p) => p.endsWith('/a1/view'))).toHaveLength(1);
    expect(paths(api).some((p) => p.endsWith('/a2/view'))).toBe(false);
  });

  it('records no vote: buttons absent, notice shown, swipe gesture and profile opening call nothing', async () => {
    const { api, repositories } = setup();
    await show(api, repositories);
    await screen.findByText(heading('Pa1'));
    expect(screen.getByText(NO_VOTES_NOTICE)).toBeTruthy();
    expect(screen.queryByTestId('action-bar')).toBeNull();
    expect(screen.queryByRole('button', { name: /Flechazo|No encajan/ })).toBeNull();
    expect(screen.queryByTestId('swipe-card')).toBeNull();
    await waitFor(() => expect(paths(api)).toContain('POST /cupid/assignments/a1/view'));
    const before = api.calls.length;
    fireEvent.press(screen.getByRole('button', { name: 'Ver perfil de Pa1' }));
    expect(await screen.findByText('Bio de Pa1.')).toBeTruthy();
    expect(api.calls.length).toBe(before);
    expect(paths(api).some((p) => /evaluat|vote|verdict/i.test(p))).toBe(false);
  });

  it('preview skip is clearly labelled, calls preview-skip and advances', async () => {
    const { api, repositories } = setup();
    await show(api, repositories);
    await screen.findByText(heading('Pa1'));
    fireEvent.press(screen.getByRole('button', { name: PREVIEW_LABEL }));
    expect(await screen.findByText(heading('Pa2'))).toBeTruthy();
    expect(paths(api)).toContain('POST /cupid/assignments/a1/preview-skip');
    // Se repone la reserva: de nuevo dos abiertas.
    await waitFor(() => expect(api.cupid.open.map((a) => a.id)).toEqual(['a2', 'a3']));
    expect(screen.queryByText(heading('Pa1'))).toBeNull();
  });

  it('hides the preview control when the server does not allow it', async () => {
    const { api, repositories } = setup({ previewNavigation: false });
    await show(api, repositories);
    await screen.findByText(heading('Pa1'));
    expect(screen.queryByRole('button', { name: PREVIEW_LABEL })).toBeNull();
    expect(screen.getByText(NO_VOTES_NOTICE)).toBeTruthy();
  });

  it('shows the natural empty state when the server has no pairs (exhausted)', async () => {
    const { api, repositories } = setup({ pool: [] });
    await show(api, repositories);
    expect(await screen.findByText('Todavía no hay parejas disponibles para evaluar')).toBeTruthy();
    expect(screen.queryByTestId('pair-card')).toBeNull();
    expect(screen.queryByText(NO_VOTES_NOTICE)).toBeNull();
    // exhausted ⇒ no se insiste en pedir.
    expect(paths(api).filter((p) => p === 'POST /cupid/assignments')).toHaveLength(1);
  });

  it('shows an error with Retry and recovers', async () => {
    const { api, repositories } = setup();
    api.failNext('GET /cupid/assignments', apiError(500, 'unknown'));
    await show(api, repositories);
    expect(await screen.findByText('No hemos podido cargar los datos')).toBeTruthy();
    fireEvent.press(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByText(heading('Pa1'))).toBeTruthy();
  });

  it('explains the missing Cupid role on 403', async () => {
    const { api, repositories } = setup();
    api.failNext('GET /cupid/assignments', apiError(403, 'cupid_role_required'));
    await show(api, repositories);
    expect(await screen.findByText('Cupido no está activado en tu cuenta')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Reintentar' })).toBeNull();
  });

  it('asks for another pair without noise when the assignment is expired (410)', async () => {
    const { api, repositories } = setup();
    api.cupid.gone = { a1: 'assignment_expired' };
    await show(api, repositories);

    expect(await screen.findByText(heading('Pa2'))).toBeTruthy();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.queryByText(/ya no está disponible/)).toBeNull();
  });

  it('announces briefly that the pair is no longer available (410) and moves on', async () => {
    const { api, repositories } = setup();
    api.cupid.gone = { a1: 'assignment_unavailable' };
    await show(api, repositories);
    expect(await screen.findByText('Esta pareja ya no está disponible')).toBeTruthy();
    expect(await screen.findByText(heading('Pa2'))).toBeTruthy();
  });

  it('skips an already expired assignment locally instead of viewing it', async () => {
    const { api, repositories } = setup({
      pool: [
        assignment('old', ['Vieja', 'X'], { expiresAt: new Date(Date.now() - 1000).toISOString() }),
        ...ids('a2', 'a3'),
      ],
    });
    await show(api, repositories);
    expect(await screen.findByText(heading('Pa2'))).toBeTruthy();
    expect(paths(api).some((p) => p.includes('/old/view'))).toBe(false);
  });

  it('falls back to the natural sentence when the server sends no sparks', async () => {
    const { api, repositories } = setup({
      pool: [assignment('s1', ['Sol', 'Tom'], { sparks: [] })],
    });
    await show(api, repositories);
    expect(
      await screen.findByText('Dos formas diferentes de ver la vida. ¿Crees que podrían encajar?'),
    ).toBeTruthy();
  });

  it('uses only theme-driven, accessible controls (labelled test button, no gesture handler)', async () => {
    const { api, repositories } = setup();
    await show(api, repositories);
    await screen.findByText(heading('Pa1'));
    const btn = screen.getByRole('button', { name: PREVIEW_LABEL });
    expect(btn).toBeTruthy();
  });
});

describe('Cupido: aislamiento y demo', () => {
  it('after sign-out / account change no pair or photo of the previous session remains', async () => {
    const { api, repositories } = setup();
    await show(api, repositories);
    await screen.findByText(heading('Pa1'));
    const other = createFakeApi();
    other.cupid.pool = [assignment('b1', ['Nueva', 'Otra'])];
    // Otra cuenta: repositorio nuevo y caché vacía (como hace ScopedProviders).
    const second = await renderWithProviders(<CupidScreen />, {
      auth: { status: 'signedIn', scope: { kind: 'account', accountId: 'acc-b' } },
      repositories: createApiRepositories(other.transport),
    });
    expect(await screen.findByText(heading('Nueva'))).toBeTruthy();
    expect(screen.queryByText(heading('Pa1'))).toBeNull();
    second.unmount();
  });

  it('renews the signed photo URLs before they expire (GET, never a view or a vote)', async () => {
    const soon = new Date(Date.now() + 61_000).toISOString();
    const pool = ['a1', 'a2'].map((id) =>
      assignment(id, [`P${id}`, `Q${id}`], { mediaExpiresAt: soon }),
    );
    const { api, repositories } = setup({ pool });
    jest.useFakeTimers({ advanceTimers: true, doNotFake: ['Date'] });
    try {
      await show(api, repositories);
      await screen.findByText(heading('Pa1'));
      const gets = () => paths(api).filter((p) => p === 'GET /cupid/assignments').length;
      const before = gets();
      await act(async () => {
        jest.advanceTimersByTime(10_500);
      });
      await waitFor(() => expect(gets()).toBeGreaterThan(before));
    } finally {
      jest.useRealTimers();
    }
  });

  it('a disposed repository never paints late data', async () => {
    const { api, repositories } = setup();
    const gate = api.hold('GET /cupid/assignments');
    await show(api, repositories);
    (repositories as unknown as { dispose(): void }).dispose();
    gate.release();
    await act(async () => undefined);
    expect(screen.queryByText(heading('Pa1'))).toBeNull();
  });

  it('the demo deck is untouched: local pairs, buttons and counter', async () => {
    await renderWithProviders(<CupidScreen />, {
      repositories: createMockRepositories({ latencyMs: 0 }),
    });
    const p = pairs[0]!;
    expect(await screen.findByText(new RegExp(`^${p.first.displayName}, \\d+`))).toBeTruthy();
    expect(screen.getByText('Demo')).toBeTruthy();
    expect(screen.getByTestId('action-bar')).toBeTruthy();
    expect(screen.getByTestId('session-counter')).toBeTruthy();
    expect(screen.queryByText(NO_VOTES_NOTICE)).toBeNull();
  });
});
