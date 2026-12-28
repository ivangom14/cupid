import { act, fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { useEffect, useState } from 'react';
import { Image } from 'react-native';

import { createApiRepositories } from '@/data/api';
import { createMockRepositories } from '@/data/mock';
import { pairs } from '@/data/mock/fixtures';
import { apiError, assignment, createFakeApi, type FakeApi } from '@/test/fakeApi';
import { renderWithProviders } from '@/test/utils';

import { fireGestureHandler, getByGestureTestId } from 'react-native-gesture-handler/jest-utils';

import { AuthError } from '@/domain/auth/types';

import {
  ALL_DONE_MESSAGE,
  ALL_DONE_TITLE,
  DAILY_LIMIT_TITLE,
  RATE_LIMITED_NOTICE,
  RECHECK_LABEL,
  SAVE_FAILED_NOTICE,
  SAVING_LABEL,
} from './AssignmentScreen';
import { CupidScreen } from './CupidScreen';
import { QUIP_UNAVAILABLE } from './hooks';
import { setRetryDelaysForTests } from './evaluationQueue';
import {
  ALREADY_RECORDED_NOTICE,
  EMPTY_RECHECK_MS,
  SAVED_FIT_NOTICE,
  SAVED_NO_FIT_NOTICE,
} from './useAssignmentDeck';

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
    // La frase de la pareja actual y la de la siguiente (vista previa bajo la tarjeta).
    expect(screen.getByText('Ocurrencia de ejemplo a1')).toBeTruthy();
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

  it('shows the natural empty state when the server has no pairs (exhausted)', async () => {
    const { api, repositories } = setup({ pool: [] });
    await show(api, repositories);
    expect(await screen.findByText(ALL_DONE_TITLE)).toBeTruthy();
    expect(screen.getByText(ALL_DONE_MESSAGE)).toBeTruthy();
    expect(screen.queryByTestId('pair-card')).toBeNull();
    expect(screen.queryByTestId('action-bar')).toBeNull();
    // exhausted ⇒ no se insiste en pedir.
    expect(paths(api).filter((p) => p === 'POST /cupid/assignments')).toHaveLength(1);
  });

  describe('sin parejas: volver a buscar', () => {
    const posts = (api: FakeApi) =>
      paths(api).filter((p) => p === 'POST /cupid/assignments').length;

    it('«Buscar parejas» asks the server again and shows the new pairs', async () => {
      const { api, repositories } = setup({ pool: [] });
      await show(api, repositories);
      await screen.findByText(ALL_DONE_TITLE);
      api.cupid.pool.push(...ids('n1', 'n2'));
      fireEvent.press(screen.getByText(RECHECK_LABEL));
      expect(await screen.findByText(heading('Pn1'))).toBeTruthy();
      expect(posts(api)).toBeGreaterThan(1);
    });

    it('pull to refresh asks the server again (only while there are no pairs)', async () => {
      const { api, repositories } = setup({ pool: [] });
      await show(api, repositories);
      await screen.findByText(ALL_DONE_TITLE);
      const control = screen.getByTestId('deck-scroll').props.refreshControl as {
        props: { onRefresh: () => void; refreshing: boolean };
      };
      expect(control.props.refreshing).toBe(false);
      api.cupid.pool.push(...ids('n1', 'n2'));
      await act(async () => control.props.onRefresh());
      expect(await screen.findByText(heading('Pn1'))).toBeTruthy();
      // Con parejas ya no hay «deslizar para actualizar» (el gesto es votar).
      expect(screen.getByTestId('deck-scroll').props.refreshControl).toBeUndefined();
    });

    it('rechecks every EMPTY_RECHECK_MS while visible, never while the tab is hidden', async () => {
      jest.useFakeTimers({ advanceTimers: true, doNotFake: ['Date'] });
      try {
        const { api, repositories } = setup({ pool: [] });
        await show(api, repositories);
        await screen.findByText(ALL_DONE_TITLE);
        // Justo tras la respuesta «agotado» no se insiste.
        expect(posts(api)).toBe(1);
        await act(async () => {
          jest.advanceTimersByTime(EMPTY_RECHECK_MS + 100);
        });
        await waitFor(() => expect(posts(api)).toBe(2));
        // Pestaña oculta: sin peticiones.
        await act(async () => setActive(false));
        await act(async () => {
          jest.advanceTimersByTime(EMPTY_RECHECK_MS * 3);
        });
        expect(posts(api)).toBe(2);
        // Al volver a la pestaña pregunta al momento y aparecen las nuevas.
        api.cupid.pool.push(...ids('n1', 'n2'));
        await act(async () => setActive(true));
        expect(await screen.findByText(heading('Pn1'))).toBeTruthy();
        expect(posts(api)).toBe(3);
        // Con parejas se deja de consultar periódicamente.
        const after = posts(api);
        await act(async () => {
          jest.advanceTimersByTime(EMPTY_RECHECK_MS * 2);
        });
        expect(posts(api)).toBe(after);
      } finally {
        jest.useRealTimers();
      }
    });
  });

  it('shows an error with Retry and recovers', async () => {
    const { api, repositories } = setup();
    api.failNext('GET /cupid/assignments', apiError(500, 'unknown'));
    await show(api, repositories);
    expect(await screen.findByText('No hemos podido cargar los datos')).toBeTruthy();
    fireEvent.press(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByText(heading('Pa1'))).toBeTruthy();
  });

  it('429 when asking for pairs: no error screen, waits retryAfter and asks again by itself', async () => {
    jest.useFakeTimers();
    try {
      const { api, repositories } = setup({ pool: [] });
      api.failNext(
        'POST /cupid/assignments',
        apiError(429, 'rate_limited', { retryAfterSeconds: 2 }),
      );
      await show(api, repositories);
      await waitFor(() => expect(paths(api)).toContain('POST /cupid/assignments'));
      await act(async () => undefined);
      expect(screen.queryByText('No hemos podido cargar los datos')).toBeNull();
      api.cupid.pool.push(...ids('b1'));
      await act(async () => {
        jest.advanceTimersByTime(2100);
      });
      expect(await screen.findByText(heading('Pb1'))).toBeTruthy();
    } finally {
      jest.useRealTimers();
    }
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
});

describe('Cupido: la frase de la pareja', () => {
  const quipCalls = (api: ReturnType<typeof setup>['api']) =>
    paths(api).filter((p) => p.endsWith('/quip'));

  it('shows the quip that comes inline without asking for it', async () => {
    const { api, repositories } = setup();
    await show(api, repositories);
    expect((await screen.findAllByText('Ocurrencia de ejemplo a1')).length).toBeGreaterThan(0);
    expect(quipCalls(api)).toEqual([]);
  });

  it('asks for a missing quip, keeps a placeholder meanwhile and never blocks the vote', async () => {
    const { api, repositories } = setup({
      pool: ids('a1', 'a2').map((a) => ({ ...a, quip: null })),
    });
    const hold = api.hold('GET /cupid/assignments/a1/quip');
    await show(api, repositories);
    await screen.findByText(heading('Pa1'));
    expect(screen.getByTestId('quip-loading')).toBeTruthy();
    expect(screen.getByRole('button', { name: '¡Flechazo!' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'No encajan' })).toBeEnabled();
    // La de la pareja siguiente se precarga.
    await waitFor(() => expect(quipCalls(api)).toContain('GET /cupid/assignments/a2/quip'));
    await act(async () => hold.release());
    expect(await screen.findByText('Frase pedida a1')).toBeTruthy();
    expect(screen.queryByText(/error|No se ha podido/i)).toBeNull();
  });

  it('asks again only once when the server says to retry', async () => {
    const { api, repositories } = setup({ pool: [{ ...assignment('r1'), quip: null }] });
    api.cupid.quips.r1 = { text: 'De momento', source: 'fallback', retryAfterSeconds: 1 };
    await show(api, repositories);
    expect(await screen.findByText('De momento')).toBeTruthy();
    api.cupid.quips.r1 = { text: 'La buena', source: 'fallback', retryAfterSeconds: 1 };
    expect(await screen.findByText('La buena', {}, { timeout: 3000 })).toBeTruthy();
    await act(() => new Promise((resolve) => setTimeout(resolve, 1400)));
    expect(quipCalls(api)).toHaveLength(2);
  }, 10_000);

  it('shows a plain local line when the quip cannot be fetched, never a technical error', async () => {
    const { api, repositories } = setup({ pool: [{ ...assignment('e1'), quip: null }] });
    api.failNext('GET /cupid/assignments/e1/quip', apiError(500, 'internal_error'));
    await show(api, repositories);
    expect(await screen.findByText(QUIP_UNAVAILABLE)).toBeTruthy();
    expect(screen.queryByText(/500|internal|error/i)).toBeNull();
    expect(screen.getByRole('button', { name: '¡Flechazo!' })).toBeEnabled();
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
    expect(screen.queryByText(SAVING_LABEL)).toBeNull();
  });
});

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const evaluations = (api: FakeApi) =>
  api.calls.filter((c) => c.method === 'POST' && c.path.endsWith('/evaluation'));
const press = (name: string) => fireEvent.press(screen.getByRole('button', { name }));
const ready = async (api: FakeApi, repositories: ReturnType<typeof setup>['repositories']) => {
  await show(api, repositories);
  await screen.findByText(heading('Pa1'));
};
const swipeBy = async (translationX: number) => {
  await act(async () => {
    fireGestureHandler(getByGestureTestId('cupid-swipe-pan'), [
      { translationX, velocityX: translationX },
    ]);
  });
};

describe('Cupido en cuentas: evaluaciones (Fase 6)', () => {
  beforeEach(() => {
    jest.spyOn(Image, 'prefetch').mockImplementation(() => Promise.resolve(true));
  });
  afterEach(() => {
    setRetryDelaysForTests(null);
    jest.restoreAllMocks();
  });

  it('shows exactly the two binary buttons, in the footer, and no undo, skip, doubt or test control', async () => {
    const { api, repositories } = setup();
    await ready(api, repositories);
    const bar = within(screen.getByTestId('action-bar'));
    expect(bar.getAllByRole('button').map((b) => b.props.accessibilityLabel)).toEqual([
      'No encajan',
      '¡Flechazo!',
    ]);
    expect(
      screen.queryByText(/Deshacer|Saltar|dudas|Ver otra pareja|prueba|llegarán pronto/),
    ).toBeNull();
    expect(screen.queryByTestId('preview-skip')).toBeNull();
    expect(screen.queryByTestId('session-counter')).toBeNull();
  });

  it('¡Flechazo! posts {decision, operationId} once, advances at once and never says match', async () => {
    const { api, repositories } = setup();
    const gate = api.hold('POST /cupid/assignments/a1/evaluation');
    await ready(api, repositories);
    press('¡Flechazo!');
    // Avance optimista: la siguiente pareja ya se ve sin esperar al servidor.
    expect(await screen.findByText(heading('Pa2'))).toBeTruthy();
    expect(screen.queryByText(heading('Pa1'))).toBeNull();
    expect(screen.getByText(SAVING_LABEL)).toBeTruthy();
    expect(screen.getByTestId('flechazo-moment', { includeHiddenElements: true })).toBeTruthy();
    expect(screen.queryByText(SAVED_FIT_NOTICE)).toBeNull();
    gate.release();
    expect(await screen.findByText(SAVED_FIT_NOTICE)).toBeTruthy();
    expect(screen.queryByText(SAVING_LABEL)).toBeNull();
    expect(screen.queryByText(/match/i)).toBeNull();
    const [post] = evaluations(api);
    expect(post?.path).toBe('/cupid/assignments/a1/evaluation');
    expect(post?.body).toMatchObject({ decision: 'fit' });
    expect((post?.body as { operationId: string }).operationId).toMatch(UUID);
    expect(evaluations(api)).toHaveLength(1);
  });

  it('No encajan posts no_fit and confirms with «Evaluación guardada»', async () => {
    const { api, repositories } = setup();
    await ready(api, repositories);
    press('No encajan');
    expect(await screen.findByText(heading('Pa2'))).toBeTruthy();
    expect(await screen.findByText(SAVED_NO_FIT_NOTICE)).toBeTruthy();
    expect(evaluations(api)[0]?.body).toMatchObject({ decision: 'no_fit' });
    expect(api.cupid.evaluations).toHaveLength(1);
  });

  it('keeps the preload: after confirming it asks for more pairs and still shows a next one', async () => {
    const { api, repositories } = setup();
    await ready(api, repositories);
    press('No encajan');
    await screen.findByText(heading('Pa2'));
    await waitFor(() => expect(api.cupid.open.map((a) => a.id)).toEqual(['a2', 'a3', 'a4']));
    expect(
      within(screen.getByTestId('next-pair-preview', { includeHiddenElements: true })).getByText(
        heading('Pa3'),
        { includeHiddenElements: true },
      ),
    ).toBeTruthy();
  });

  it('the swipe gesture decides like the buttons (right = fit, left = no_fit)', async () => {
    const { api, repositories } = setup();
    await ready(api, repositories);
    await swipeBy(20);
    expect(evaluations(api)).toHaveLength(0);
    await swipeBy(-300);
    expect(await screen.findByText(heading('Pa2'))).toBeTruthy();
    await swipeBy(300);
    expect(await screen.findByText(heading('Pa3'))).toBeTruthy();
    await waitFor(() => expect(evaluations(api)).toHaveLength(2));
    expect(evaluations(api).map((c) => (c.body as { decision: string }).decision)).toEqual([
      'no_fit',
      'fit',
    ]);
  });

  it('a double press (or gesture plus button) sends a single operation per card', async () => {
    const { api, repositories } = setup();
    await ready(api, repositories);
    const fit = screen.getByRole('button', { name: '¡Flechazo!' });
    await act(async () => {
      fireEvent.press(fit);
      fireEvent.press(fit);
    });
    await screen.findByText(heading('Pa2'));
    await act(async () => undefined);
    expect(evaluations(api).filter((c) => c.path.includes('/a1/'))).toHaveLength(1);
  });

  it('retries only network/5xx errors, 3 times, with the SAME operationId, then confirms', async () => {
    const { api, repositories } = setup();
    setRetryDelaysForTests([5, 5, 5]);
    await ready(api, repositories);
    for (let i = 0; i < 2; i += 1) {
      api.failNext('POST /cupid/assignments/a1/evaluation', new AuthError({ kind: 'network' }));
    }
    press('¡Flechazo!');
    await screen.findByText(heading('Pa2'));
    expect(await screen.findByText(SAVED_FIT_NOTICE)).toBeTruthy();
    const posts = evaluations(api);
    expect(posts).toHaveLength(3);
    expect(new Set(posts.map((c) => (c.body as { operationId: string }).operationId)).size).toBe(1);
    expect(api.cupid.evaluations).toHaveLength(1);
    expect(screen.queryByText(SAVE_FAILED_NOTICE)).toBeNull();
  });

  it('on total failure shows the notice, brings the card back and Reintentar reuses the operationId', async () => {
    const { api, repositories } = setup();
    setRetryDelaysForTests([5, 5, 5]);
    await ready(api, repositories);
    for (let i = 0; i < 4; i += 1) {
      api.failNext('POST /cupid/assignments/a1/evaluation', apiError(503, 'unknown'));
    }
    press('¡Flechazo!');
    expect(await screen.findByText(SAVE_FAILED_NOTICE)).toBeTruthy();
    expect(screen.getByText(heading('Pa1'))).toBeTruthy();
    expect(evaluations(api)).toHaveLength(4);
    const id = (evaluations(api)[0]?.body as { operationId: string }).operationId;
    expect(screen.queryByText(SAVING_LABEL)).toBeNull();
    press('Reintentar');
    expect(await screen.findByText(heading('Pa2'))).toBeTruthy();
    expect(await screen.findByText(SAVED_FIT_NOTICE)).toBeTruthy();
    expect(evaluations(api)).toHaveLength(5);
    expect((evaluations(api)[4]?.body as { operationId: string }).operationId).toBe(id);
    expect(screen.queryByText(SAVE_FAILED_NOTICE)).toBeNull();
    expect(api.cupid.evaluations).toHaveLength(1);
  });

  it('409 evaluation_conflict: «ya registrada», no retry, keeps moving on', async () => {
    const { api, repositories } = setup();
    api.failNext('POST /cupid/assignments/a1/evaluation', apiError(409, 'evaluation_conflict'));
    await ready(api, repositories);
    press('No encajan');
    expect(await screen.findByText(ALREADY_RECORDED_NOTICE)).toBeTruthy();
    expect(screen.getByText(heading('Pa2'))).toBeTruthy();
    expect(screen.queryByText(SAVE_FAILED_NOTICE)).toBeNull();
    expect(evaluations(api)).toHaveLength(1);
  });

  it('409 operation_id_reused behaves the same (no retry)', async () => {
    const { api, repositories } = setup();
    api.failNext('POST /cupid/assignments/a1/evaluation', apiError(409, 'operation_id_reused'));
    await ready(api, repositories);
    press('¡Flechazo!');
    expect(await screen.findByText(ALREADY_RECORDED_NOTICE)).toBeTruthy();
    expect(evaluations(api)).toHaveLength(1);
  });

  it('410: «Esta pareja ya no está disponible», goes to the next one, no retry', async () => {
    const { api, repositories } = setup();
    await ready(api, repositories);
    api.cupid.gone = { a1: 'assignment_unavailable' };
    press('¡Flechazo!');
    expect(await screen.findByText('Esta pareja ya no está disponible')).toBeTruthy();
    expect(screen.getByText(heading('Pa2'))).toBeTruthy();
    expect(screen.queryByText(SAVE_FAILED_NOTICE)).toBeNull();
    expect(evaluations(api)).toHaveLength(1);
  });

  it('429 daily_limit_reached: explains the limit and offers no more decisions', async () => {
    const { api, repositories } = setup();
    api.failNext(
      'POST /cupid/assignments/a1/evaluation',
      apiError(429, 'daily_limit_reached', { retryAfterSeconds: 3600 }),
    );
    await ready(api, repositories);
    press('¡Flechazo!');
    expect(await screen.findByText(DAILY_LIMIT_TITLE)).toBeTruthy();
    expect(screen.queryByTestId('action-bar')).toBeNull();
    expect(evaluations(api)).toHaveLength(1);
  });

  it('one top-up request per vote (not two): fast voting stays under the server limit', async () => {
    const { api, repositories } = setup({ pool: ids('a1', 'a2', 'a3', 'a4', 'a5', 'a6', 'a7') });
    await ready(api, repositories);
    const posts = () => paths(api).filter((p) => p === 'POST /cupid/assignments').length;
    const before = posts();
    for (const n of ['Pa2', 'Pa3', 'Pa4']) {
      press('No encajan');
      expect(await screen.findByText(heading(n))).toBeTruthy();
      await waitFor(() => expect(screen.queryByText(SAVING_LABEL)).toBeNull());
    }
    await act(async () => undefined);
    expect(evaluations(api)).toHaveLength(3);
    expect(posts() - before).toBeLessThanOrEqual(3);
  });

  it('429 rate_limited: asks to wait and offers Reintentar (no automatic loop)', async () => {
    const { api, repositories } = setup();
    api.failNext(
      'POST /cupid/assignments/a1/evaluation',
      apiError(429, 'rate_limited', { retryAfterSeconds: 5 }),
    );
    await ready(api, repositories);
    press('No encajan');
    expect(await screen.findByText(RATE_LIMITED_NOTICE)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeTruthy();
    await act(async () => undefined);
    expect(evaluations(api)).toHaveLength(1);
  });

  it('403 cupid_role_required on send: explains the missing role', async () => {
    const { api, repositories } = setup();
    api.failNext('POST /cupid/assignments/a1/evaluation', apiError(403, 'cupid_role_required'));
    await ready(api, repositories);
    press('¡Flechazo!');
    expect(await screen.findByText('Cupido no está activado en tu cuenta')).toBeTruthy();
    expect(evaluations(api)).toHaveLength(1);
  });

  it('sign-out / account change during a send: nothing more leaves for the previous account', async () => {
    const { api, repositories } = setup();
    setRetryDelaysForTests([5, 5, 5]);
    await ready(api, repositories);
    const gate = api.hold('POST /cupid/assignments/a1/evaluation');
    api.failNext('POST /cupid/assignments/a1/evaluation', new AuthError({ kind: 'network' }));
    press('¡Flechazo!');
    await waitFor(() => expect(evaluations(api)).toHaveLength(1));
    (repositories as unknown as { dispose(): void }).dispose();
    const before = api.calls.length;
    gate.release();
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 100));
    });
    // El fallo de red habría provocado reintentos: tras `dispose` no sale ninguna petición.
    expect(api.calls.length).toBe(before);
    expect(screen.queryByText(SAVED_FIT_NOTICE)).toBeNull();
    expect(api.cupid.evaluations).toHaveLength(0);
  });

  it('a new account starts with an empty queue and its own pairs', async () => {
    const { api, repositories } = setup();
    await ready(api, repositories);
    press('¡Flechazo!');
    await screen.findByText(SAVED_FIT_NOTICE);
    const other = createFakeApi();
    other.cupid.pool = [assignment('b1', ['Nueva', 'Otra'])];
    const second = await renderWithProviders(<CupidScreen />, {
      auth: { status: 'signedIn', scope: { kind: 'account', accountId: 'acc-b' } },
      repositories: createApiRepositories(other.transport),
    });
    expect(await screen.findByText(heading('Nueva'))).toBeTruthy();
    expect(screen.queryByText(SAVING_LABEL)).toBeNull();
    expect(evaluations(other)).toHaveLength(0);
    second.unmount();
  });

  it('says there is nothing left once every pair is evaluated', async () => {
    const { api, repositories } = setup({ pool: ids('a1') });
    await ready(api, repositories);
    press('¡Flechazo!');
    expect(await screen.findByText(ALL_DONE_TITLE)).toBeTruthy();
    expect(screen.getByText(ALL_DONE_MESSAGE)).toBeTruthy();
    expect(screen.queryByTestId('action-bar')).toBeNull();
  });
});
