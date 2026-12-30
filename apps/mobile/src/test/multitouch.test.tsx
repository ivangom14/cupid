/**
 * Gestos cancelados o con varios dedos en Cupido y «Para ti»: nunca votos accidentales ni
 * duplicados, ni bloqueos (un voto normal posterior sigue funcionando).
 */
import { screen, waitFor } from '@testing-library/react-native';
import { act } from 'react';
import { Image } from 'react-native';
import { State } from 'react-native-gesture-handler';
import { fireGestureHandler, getByGestureTestId } from 'react-native-gesture-handler/jest-utils';

import { createMockRepositories } from '@/data/mock';
import { createApiRepositories } from '@/data/api';
import { recommendations } from '@/data/mock/fixtures';
import { sortBySupport } from '@/features/recommendations/hooks';
import { CupidScreen } from '@/features/cupid/CupidScreen';
import { RecommendationsScreen } from '@/features/recommendations/RecommendationsScreen';
import { assignment, createFakeApi, type FakeApi } from '@/test/fakeApi';
import { renderWithProviders } from '@/test/utils';

const named = (n: string) => new RegExp(`^${n}, \\d+`);

/** Secuencia de un arrastre largo que el sistema cancela (llamada, gesto del sistema, otro dedo). */
const cancelledDrag = (translationX: number, velocityX: number) => [
  { state: State.BEGAN, translationX: 0, velocityX: 0 },
  { state: State.ACTIVE, translationX: translationX / 2, velocityX },
  { state: State.ACTIVE, translationX, velocityX },
  { state: State.CANCELLED, translationX, velocityX },
];

describe('gestos cancelados y multitáctiles en Cupido (asignaciones del servidor)', () => {
  const setupCupido = async () => {
    const api = createFakeApi();
    api.cupid = {
      ...api.cupid,
      pool: ['a1', 'a2', 'a3'].map((id) => assignment(id, [`P${id}`, `Q${id}`])),
    };
    await renderWithProviders(<CupidScreen />, {
      auth: { status: 'signedIn', scope: { kind: 'account', accountId: 'acc-a' } },
      repositories: createApiRepositories(api.transport),
    });
    await screen.findByText(named('Pa1'));
    return api;
  };
  const votes = (api: FakeApi) =>
    api.calls.filter((c) => c.method === 'POST' && c.path.endsWith('/evaluation'));
  beforeEach(() => {
    jest.spyOn(Image, 'prefetch').mockImplementation(() => Promise.resolve(true));
  });
  afterEach(() => jest.restoreAllMocks());

  it('un arrastre cancelado pasado el umbral no vota; el siguiente voto normal funciona', async () => {
    const api = await setupCupido();
    await act(async () => {
      fireGestureHandler(getByGestureTestId('cupid-swipe-pan'), cancelledDrag(320, 900));
    });
    expect(votes(api)).toHaveLength(0);
    expect(screen.getByText(named('Pa1'))).toBeTruthy();

    await act(async () => {
      fireGestureHandler(getByGestureTestId('cupid-swipe-pan'), [
        { translationX: 300, velocityX: 200 },
      ]);
    });
    expect(await screen.findByText(named('Pa2'))).toBeTruthy();
    await waitFor(() => expect(votes(api)).toHaveLength(1));
    expect(votes(api)[0]!.body).toMatchObject({ decision: 'fit' });
  });

  it('gestos repetidos y solapados sobre la misma tarjeta registran un único voto', async () => {
    const api = await setupCupido();
    await act(async () => {
      const pan = getByGestureTestId('cupid-swipe-pan');
      // Dos dedos que sueltan casi a la vez: dos activaciones consecutivas sobre la misma tarjeta.
      fireGestureHandler(pan, [{ translationX: 300, velocityX: 200 }]);
      fireGestureHandler(pan, [{ translationX: -300, velocityX: -200 }]);
    });
    expect(await screen.findByText(named('Pa2'))).toBeTruthy();
    await waitFor(() => expect(votes(api)).toHaveLength(1));
    expect(votes(api)[0]!.body).toMatchObject({ decision: 'fit' });
  });

  it('un gesto que falla (segundo dedo antes de activar) no vota y no bloquea', async () => {
    const api = await setupCupido();
    await act(async () => {
      fireGestureHandler(getByGestureTestId('cupid-swipe-pan'), [
        { state: State.BEGAN, translationX: 0, velocityX: 0 },
        { state: State.FAILED, translationX: 0, velocityX: 0 },
      ]);
    });
    expect(votes(api)).toHaveLength(0);

    await act(async () => {
      fireGestureHandler(getByGestureTestId('cupid-swipe-pan'), [
        { translationX: -300, velocityX: -200 },
      ]);
    });
    expect(await screen.findByText(named('Pa2'))).toBeTruthy();
    await waitFor(() => expect(votes(api)).toHaveLength(1));
    expect(votes(api)[0]!.body).toMatchObject({ decision: 'no_fit' });
  });
});

describe('gestos cancelados y multitáctiles en «Para ti»', () => {
  const sorted = sortBySupport(recommendations);
  const first = sorted[0]!;
  const second = sorted[1]!;

  it('un arrastre cancelado pasado el umbral no responde; el siguiente gesto normal funciona', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const respond = jest.spyOn(repositories.recommendations, 'respond');
    await renderWithProviders(<RecommendationsScreen />, { repositories });
    await screen.findByTestId(`rec-${first.id}`);

    await act(async () => {
      fireGestureHandler(getByGestureTestId('recommendation-swipe-pan'), cancelledDrag(-320, -900));
    });
    expect(respond).not.toHaveBeenCalled();
    expect(screen.getByTestId(`rec-${first.id}`)).toBeTruthy();

    await act(async () => {
      fireGestureHandler(getByGestureTestId('recommendation-swipe-pan'), [
        { translationX: 300, velocityX: 200 },
      ]);
    });
    expect(await screen.findByTestId(`rec-${second.id}`)).toBeTruthy();
    expect(respond).toHaveBeenCalledTimes(1);
    expect(respond).toHaveBeenCalledWith(first.id, 'accepted');
  });

  it('gestos solapados registran una única respuesta', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const respond = jest.spyOn(repositories.recommendations, 'respond');
    await renderWithProviders(<RecommendationsScreen />, { repositories });
    await screen.findByTestId(`rec-${first.id}`);

    await act(async () => {
      const pan = getByGestureTestId('recommendation-swipe-pan');
      fireGestureHandler(pan, [{ translationX: 300, velocityX: 200 }]);
      fireGestureHandler(pan, [{ translationX: -300, velocityX: -200 }]);
    });
    expect(await screen.findByTestId(`rec-${second.id}`)).toBeTruthy();
    expect(respond).toHaveBeenCalledTimes(1);
    expect(respond).toHaveBeenCalledWith(first.id, 'accepted');
  });
});
