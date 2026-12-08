/**
 * Gestos cancelados o con varios dedos en Cupido y «Para ti»: nunca votos accidentales ni
 * duplicados, ni bloqueos (un voto normal posterior sigue funcionando).
 */
import { screen } from '@testing-library/react-native';
import { act } from 'react';
import { State } from 'react-native-gesture-handler';
import { fireGestureHandler, getByGestureTestId } from 'react-native-gesture-handler/jest-utils';

import { createMockRepositories } from '@/data/mock';
import { pairs, recommendations } from '@/data/mock/fixtures';
import { sortBySupport } from '@/features/recommendations/hooks';
import { CupidScreen } from '@/features/cupid/CupidScreen';
import { RecommendationsScreen } from '@/features/recommendations/RecommendationsScreen';
import { renderWithProviders } from '@/test/utils';

const [p1, p2] = [pairs[0]!, pairs[1]!];
const heading = (p: typeof p1) => new RegExp(`^${p.first.displayName}, \\d+`);

/** Secuencia de un arrastre largo que el sistema cancela (llamada, gesto del sistema, otro dedo). */
const cancelledDrag = (translationX: number, velocityX: number) => [
  { state: State.BEGAN, translationX: 0, velocityX: 0 },
  { state: State.ACTIVE, translationX: translationX / 2, velocityX },
  { state: State.ACTIVE, translationX, velocityX },
  { state: State.CANCELLED, translationX, velocityX },
];

describe('gestos cancelados y multitáctiles en Cupido', () => {
  it('un arrastre cancelado pasado el umbral no vota; el siguiente voto normal funciona', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));

    await act(async () => {
      fireGestureHandler(getByGestureTestId('cupid-swipe-pan'), cancelledDrag(320, 900));
    });
    expect(submit).not.toHaveBeenCalled();
    expect(screen.getByText(heading(p1))).toBeTruthy();

    await act(async () => {
      fireGestureHandler(getByGestureTestId('cupid-swipe-pan'), [
        { translationX: 300, velocityX: 200 },
      ]);
    });
    expect(await screen.findByText(heading(p2))).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith({ pairId: p1.id, verdict: 'fit' });
  });

  it('gestos repetidos y solapados sobre la misma tarjeta registran un único voto', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));

    await act(async () => {
      const pan = getByGestureTestId('cupid-swipe-pan');
      // Dos dedos que sueltan casi a la vez: dos activaciones consecutivas sobre la misma tarjeta.
      fireGestureHandler(pan, [{ translationX: 300, velocityX: 200 }]);
      fireGestureHandler(pan, [{ translationX: -300, velocityX: -200 }]);
    });
    expect(await screen.findByText(heading(p2))).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
    expect(submit).toHaveBeenCalledWith({ pairId: p1.id, verdict: 'fit' });
  });

  it('un gesto que falla (segundo dedo antes de activar) no vota y no bloquea', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(heading(p1));

    await act(async () => {
      fireGestureHandler(getByGestureTestId('cupid-swipe-pan'), [
        { state: State.BEGAN, translationX: 0, velocityX: 0 },
        { state: State.FAILED, translationX: 0, velocityX: 0 },
      ]);
    });
    expect(submit).not.toHaveBeenCalled();

    await act(async () => {
      fireGestureHandler(getByGestureTestId('cupid-swipe-pan'), [
        { translationX: -300, velocityX: -200 },
      ]);
    });
    expect(await screen.findByText(heading(p2))).toBeTruthy();
    expect(submit).toHaveBeenCalledWith({ pairId: p1.id, verdict: 'no_fit' });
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
