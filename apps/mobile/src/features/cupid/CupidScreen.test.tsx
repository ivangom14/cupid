import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import { act } from 'react';
import { Platform } from 'react-native';
import { fireGestureHandler, getByGestureTestId } from 'react-native-gesture-handler/jest-utils';

import { createMockRepositories } from '@/data/mock';
import { pairs } from '@/data/mock/fixtures';
import { highlightsFor } from '@/domain';
import { renderWithProviders } from '@/test/utils';

import { CupidScreen } from './CupidScreen';

const [p1, p2, p3] = [pairs[0]!, pairs[1]!, pairs[2]!];
/** «Nombre, edad» de la primera persona de un par (derivado de los fixtures, nunca a mano). */
const heading = (p: typeof p1) => new RegExp(`^${p.first.displayName}, \\d+`);
const press = (name: string) => fireEvent.press(screen.getByRole('button', { name }));
const counter = () => within(screen.getByTestId('session-counter'));

describe('CupidScreen', () => {
  it('shows the first pair with names and ages, sparks and demo labelling', async () => {
    await renderWithProviders(<CupidScreen />);
    expect(await screen.findByText(heading(p1))).toBeTruthy();
    expect(screen.getByText(new RegExp(`^${p1.second.displayName}, \\d+`))).toBeTruthy();
    expect(screen.getByText('Chispas en común')).toBeTruthy();
    expect(screen.getByText('Demo')).toBeTruthy();
    expect(counter().getByText('0 evaluadas · 0 flechazos')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Deshacer' }).props.accessibilityState.disabled).toBe(
      true,
    );
    const own = highlightsFor(p1.first, p1.second)[0];
    if (own) expect(screen.getByText(own)).toBeTruthy();
  });

  it('is binary: no doubts, skip or reasons anywhere', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText(heading(p1));
    expect(screen.queryByText(/Tengo dudas/)).toBeNull();
    expect(screen.queryByText(/Saltar/)).toBeNull();
    expect(screen.queryByText(/¿Por qué\?/)).toBeNull();
    expect(screen.queryByText(/Pareja \d/)).toBeNull();
    expect(screen.queryByRole('button', { name: /dudas|Saltar|Por qué/ })).toBeNull();
    const names = screen.getAllByRole('button').map((b) => b.props.accessibilityLabel);
    expect(names).toEqual(expect.arrayContaining(['Deshacer', 'No encajan', '¡Flechazo!']));
  });

  it('opens a profile from either photo with an accessible button', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText(heading(p1));
    expect(
      screen.getByRole('button', { name: `Ver perfil de ${p1.second.displayName}` }),
    ).toBeTruthy();
    await press(`Ver perfil de ${p1.first.displayName}`);
    expect(await screen.findByText(p1.first.bio)).toBeTruthy();
    expect(
      within(screen.getByTestId('session-counter', { includeHiddenElements: true })).getByText(
        '0 evaluadas · 0 flechazos',
        { includeHiddenElements: true },
      ),
    ).toBeTruthy();
  });

  it('¡Flechazo! counts the evaluation, shows the moment and the next pair at once', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText(heading(p1));
    await press('¡Flechazo!');
    expect(await screen.findByText(heading(p2))).toBeTruthy();
    expect(screen.queryByText(heading(p1))).toBeNull();
    expect(counter().getByText('1 evaluada · 1 flechazo')).toBeTruthy();
    const moment = screen.getByTestId('flechazo-moment', { includeHiddenElements: true });
    expect(moment.props.pointerEvents).toBe('none');
    expect(
      within(moment).getByText(/Tu recomendación ha llegado a los dos/, {
        includeHiddenElements: true,
      }),
    ).toBeTruthy();
  });

  it('the celebration does not block the next decision', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));
    await press('¡Flechazo!');
    await screen.findByText(heading(p2));
    expect(screen.getByTestId('flechazo-moment', { includeHiddenElements: true })).toBeTruthy();
    await press('No encajan');
    expect(await screen.findByText(heading(p3))).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(2);
  });

  it('keeps the next pair rendered underneath, hidden from assistive tech', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText(heading(p1));
    const preview = screen.getByTestId('next-pair-preview', { includeHiddenElements: true });
    expect(preview.props.pointerEvents).toBe('none');
    expect(within(preview).queryAllByRole('button', { includeHiddenElements: true })).toHaveLength(
      0,
    );
    expect(within(preview).getByText(heading(p2), { includeHiddenElements: true })).toBeTruthy();
    expect(screen.queryByText(heading(p2))).toBeNull();
  });

  it('records exactly the binary verdicts', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));
    await press('No encajan');
    await screen.findByText(heading(p2));
    await press('¡Flechazo!');
    await screen.findByText(heading(p3));
    expect(submit).toHaveBeenNthCalledWith(1, { pairId: p1.id, verdict: 'no_fit' });
    expect(submit).toHaveBeenNthCalledWith(2, { pairId: p2.id, verdict: 'fit' });
    expect(counter().getByText('2 evaluadas · 1 flechazo')).toBeTruthy();
  });

  it('undo restores the pair and the counters and retracts the evaluation', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const retract = jest.spyOn(repositories.cupid, 'retractEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));
    await press('¡Flechazo!');
    await screen.findByText(heading(p2));
    await press('Deshacer');
    expect(await screen.findByText(heading(p1))).toBeTruthy();
    expect(retract).toHaveBeenCalledWith(p1.id);
    expect(counter().getByText('0 evaluadas · 0 flechazos')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Deshacer' }).props.accessibilityState.disabled).toBe(
      true,
    );
    // Volver a decidir sustituye, no duplica.
    await press('No encajan');
    await screen.findByText(heading(p2));
    expect(counter().getByText('1 evaluada · 0 flechazos')).toBeTruthy();
  });

  it('rapid double/triple presses and button+key evaluate only once', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    let release: () => void = () => undefined;
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation').mockImplementation(
      () =>
        new Promise((resolve) => {
          release = () => resolve({ accepted: true });
        }),
    );
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));
    await press('¡Flechazo!');
    await press('¡Flechazo!');
    await press('No encajan');
    expect(submit).toHaveBeenCalledTimes(1);
    release();
    expect(await screen.findByText(heading(p2))).toBeTruthy();
    expect(counter().getByText('1 evaluada · 1 flechazo')).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
  });

  it('a failed submission returns the card, shows an error and does not count', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    jest.spyOn(repositories.cupid, 'submitEvaluation').mockRejectedValueOnce(new Error('boom'));
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));
    await press('¡Flechazo!');
    expect(
      await screen.findByText('No se pudo guardar tu evaluación. Inténtalo de nuevo.'),
    ).toBeTruthy();
    expect(screen.getByText(heading(p1))).toBeTruthy();
    expect(counter().getByText('0 evaluadas · 0 flechazos')).toBeTruthy();
    await press('¡Flechazo!');
    expect(await screen.findByText(heading(p2))).toBeTruthy();
    expect(counter().getByText('1 evaluada · 1 flechazo')).toBeTruthy();
  });

  it('a swipe past the threshold decides like the button (right = fit, left = no_fit)', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));
    const pan = getByGestureTestId('cupid-swipe-pan');
    await act(async () => {
      fireGestureHandler(pan, [{ translationX: 20, velocityX: 100 }]);
    });
    expect(submit).not.toHaveBeenCalled();
    await act(async () => {
      fireGestureHandler(pan, [{ translationX: -300, velocityX: -200 }]);
    });
    expect(await screen.findByText(heading(p2))).toBeTruthy();
    expect(submit).toHaveBeenLastCalledWith({ pairId: p1.id, verdict: 'no_fit' });
    await act(async () => {
      fireGestureHandler(getByGestureTestId('cupid-swipe-pan'), [
        { translationX: 300, velocityX: 200 },
      ]);
    });
    expect(await screen.findByText(heading(p3))).toBeTruthy();
    expect(submit).toHaveBeenLastCalledWith({ pairId: p2.id, verdict: 'fit' });
  });

  it('does not show again pairs already evaluated (persisted), and counts them', async () => {
    await renderWithProviders(<CupidScreen />, { activity: { verdicts: { [p1.id]: 'fit' } } });
    expect(await screen.findByText(heading(p2))).toBeTruthy();
    expect(screen.queryByText(heading(p1))).toBeNull();
    expect(counter().getByText('1 evaluada · 1 flechazo')).toBeTruthy();
    // Lo evaluado en esta sesión sigue el flujo normal (con deshacer).
    await press('No encajan');
    await screen.findByText(heading(p3));
    await press('Deshacer');
    expect(await screen.findByText(heading(p2))).toBeTruthy();
  });

  it('legacy "unsure" data neither breaks the screen nor counts', async () => {
    await renderWithProviders(<CupidScreen />, {
      activity: { verdicts: { [p1.id]: 'unsure' as never } },
    });
    expect(await screen.findByText(heading(p1))).toBeTruthy();
    expect(counter().getByText('0 evaluadas · 0 flechazos')).toBeTruthy();
  });

  it('shows an error state with retry', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const getPairs = jest
      .spyOn(repositories.cupid, 'getPairs')
      .mockRejectedValueOnce(new Error('boom'));
    await renderWithProviders(<CupidScreen />, { repositories });
    expect(await screen.findByText('No hemos podido cargar los datos')).toBeTruthy();
    await press('Reintentar');
    expect(await screen.findByText(heading(p1))).toBeTruthy();
    expect(getPairs).toHaveBeenCalledTimes(2);
  });

  it('paginates to the end summary and restarts the tour keeping the activity', async () => {
    await renderWithProviders(<CupidScreen />, {
      repositories: createMockRepositories({ latencyMs: 0, pageSize: 4 }),
    });
    for (let i = 0; i < pairs.length; i++) {
      await screen.findByRole('button', { name: 'No encajan' });
      await press('No encajan');
      await waitFor(() =>
        expect(counter().getByText(new RegExp(`^${i + 1} evaluada`))).toBeTruthy(),
      );
    }
    expect(await screen.findByText('¡Gracias por ser Cupido!')).toBeTruthy();
    expect(screen.getByTestId('summary-Evaluadas')).toHaveTextContent(String(pairs.length));
    expect(screen.getByTestId('summary-No encajan')).toHaveTextContent(String(pairs.length));
    expect(screen.queryByText(/dudas|Saltadas/)).toBeNull();
    await press('Volver a empezar la demo');
    expect(await screen.findByText(heading(p1))).toBeTruthy();
    expect(counter().getByText(new RegExp(`^${pairs.length} evaluadas`))).toBeTruthy();
  });
});

describe('CupidScreen keyboard (web)', () => {
  type Handler = (e: unknown) => void;
  let handlers: Handler[] = [];
  const key = (k: string, extra: Record<string, unknown> = {}) =>
    act(async () => {
      for (const h of handlers) {
        h({
          key: k,
          ctrlKey: false,
          metaKey: false,
          altKey: false,
          repeat: false,
          target: null,
          preventDefault: () => undefined,
          ...extra,
        });
      }
    });

  beforeEach(() => {
    handlers = [];
    jest.replaceProperty(Platform, 'OS', 'web');
    Object.defineProperty(globalThis, 'document', {
      configurable: true,
      value: {
        addEventListener: (_: string, h: Handler) => handlers.push(h),
        removeEventListener: (_: string, h: Handler) => {
          handlers = handlers.filter((x) => x !== h);
        },
      },
    });
  });
  afterEach(() => {
    jest.restoreAllMocks();
  });

  it('→ is ¡Flechazo!, ← is No encajan, U and Ctrl/Cmd+Z undo', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));
    await key('ArrowRight');
    await screen.findByText(heading(p2));
    await key('ArrowLeft');
    await screen.findByText(heading(p3));
    expect(submit).toHaveBeenNthCalledWith(1, { pairId: p1.id, verdict: 'fit' });
    expect(submit).toHaveBeenNthCalledWith(2, { pairId: p2.id, verdict: 'no_fit' });
    await key('u');
    await screen.findByText(heading(p2));
    await key('z', { ctrlKey: true });
    await screen.findByText(heading(p1));
    expect(counter().getByText('0 evaluadas · 0 flechazos')).toBeTruthy();
  });

  it('a key press and a button press together evaluate only once', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));
    fireEvent.press(screen.getByRole('button', { name: '¡Flechazo!' }));
    await key('ArrowRight');
    await key('ArrowLeft');
    await screen.findByText(heading(p2));
    expect(submit).toHaveBeenCalledTimes(1);
  });
});
