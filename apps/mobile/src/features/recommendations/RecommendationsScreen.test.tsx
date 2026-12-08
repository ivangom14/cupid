import { act, fireEvent, screen, waitFor, within } from '@testing-library/react-native';
import { fireGestureHandler, getByGestureTestId } from 'react-native-gesture-handler/jest-utils';

import { createMockRepositories } from '@/data/mock';
import { recommendations } from '@/data/mock/fixtures';
import { renderWithProviders } from '@/test/utils';

import { sortBySupport } from './hooks';
import { RecommendationsScreen } from './RecommendationsScreen';

/** Orden esperado: más apoyo comunitario primero (derivado de los fixtures, sin nombres a mano). */
const sorted = sortBySupport(recommendations);
const first = sorted[0]!;
const second = sorted[1]!;
const nameOf = (r: (typeof recommendations)[number]) =>
  `${r.profile.displayName}, ${r.profile.age}`;

const press = async (name: string | RegExp) =>
  await fireEvent.press(screen.getByRole('button', { name }));
const actions = () => within(screen.getByTestId('rec-actions'));

describe('RecommendationsScreen', () => {
  it('sorts by community support (stable on ties)', () => {
    const tied = recommendations.map((r, i) => ({
      ...r,
      communitySupport: { ...r.communitySupport, supporters: i === 0 ? 1 : 5 },
    }));
    const ids = sortBySupport(tied).map((r) => r.id);
    expect(ids[ids.length - 1]).toBe(tied[0]!.id);
    expect(ids.slice(0, -1)).toEqual(tied.slice(1).map((r) => r.id));
  });

  it('shows one large proposal, the most supported first, with support text and no percentage', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    const card = await screen.findByTestId(`rec-${first.id}`);
    expect(screen.queryByTestId(`rec-${second.id}`)).toBeNull();
    expect(
      within(card).getByText(`${first.communitySupport.supporters} Cupidos creen que encajáis`),
    ).toBeTruthy();
    expect(within(card).getByText(nameOf(first))).toBeTruthy();
    // El indicador «Demo» va en la cabecera (no se repite sobre la foto).
    expect(screen.getAllByText('Demo').length).toBeGreaterThan(0);
    expect(screen.getByRole('tab', { name: `Nuevas, ${recommendations.length}` })).toBeTruthy();
    expect(screen.queryByText(/%/)).toBeNull();
    expect(screen.queryByText(/Propuesta \d+ de/)).toBeNull();
    expect(screen.queryByRole('button', { name: 'Propuesta siguiente' })).toBeNull();
  });

  it('shows no relationship-intent text in the proposal or in its profile sheet', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    await screen.findByTestId(`rec-${first.id}`);
    const intent =
      /Qué busca|Buscáis lo mismo|Relación estable|Relación seria|Sin compromiso|Formar una familia/i;
    expect(screen.queryByText(intent)).toBeNull();
    await press(/Ver perfil/);
    expect(await screen.findByTestId('profile-detail-sheet')).toBeTruthy();
    expect(screen.queryByText(intent)).toBeNull();
  });

  it('shows at most three reasons, and no block at all when there are none', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const list = recommendations.map((r) => ({ ...r, status: 'pending' as const }));
    const top = sortBySupport(list)[0]!;
    const five = ['Motivo A', 'Motivo B', 'Motivo C', 'Motivo D', 'Motivo E'];
    const list2 = jest.spyOn(repositories.recommendations, 'list');
    list2.mockResolvedValue(
      list.map((r) => (r.id === top.id ? { ...r, affinityReasons: five } : r)),
    );
    await renderWithProviders(<RecommendationsScreen />, { repositories });
    await screen.findByTestId(`rec-${top.id}`);
    expect(screen.getByText('Motivo C')).toBeTruthy();
    expect(screen.queryByText('Motivo D')).toBeNull();
  });

  it('hides the reasons block when the proposal has none', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const list = recommendations.map((r) => ({ ...r, status: 'pending' as const }));
    const top = sortBySupport(list)[0]!;
    jest
      .spyOn(repositories.recommendations, 'list')
      .mockResolvedValue(list.map((r) => (r.id === top.id ? { ...r, affinityReasons: [] } : r)));
    await renderWithProviders(<RecommendationsScreen />, { repositories });
    await screen.findByTestId(`rec-${top.id}`);
    expect(screen.queryByText('En común')).toBeNull();
  });

  it('explains community support on demand', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    await screen.findByTestId(`rec-${first.id}`);
    expect(screen.queryByText(/No es una probabilidad/)).toBeNull();
    await press('Qué significa el apoyo de la comunidad');
    expect(screen.getByText(/No es una probabilidad: es cuántos Cupidos/)).toBeTruthy();
  });

  it('«Me interesa» by button shows a notice, then Revisadas explains it is not a match', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    await screen.findByTestId(`rec-${first.id}`);
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    expect(await screen.findByText(/^Te interesa .* · Esperando su respuesta$/)).toBeTruthy();
    expect(await screen.findByTestId(`rec-${second.id}`)).toBeTruthy();
    await fireEvent.press(screen.getByRole('tab', { name: /Revisadas/ }));
    const row = await screen.findByTestId(`reviewed-${first.id}`);
    expect(within(row).getByText('Te interesa · Esperando su respuesta')).toBeTruthy();
    expect(
      within(row).getByText(/no hay respuesta de la otra persona, y esto no es un match/),
    ).toBeTruthy();
  });

  it('«Descartar» by button moves the proposal to Revisadas as «Descartada»', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    await screen.findByTestId(`rec-${first.id}`);
    await fireEvent.press(actions().getByRole('button', { name: 'Descartar' }));
    await waitFor(() => expect(screen.queryByTestId(`rec-${first.id}`)).toBeNull());
    expect(screen.getByTestId(`rec-${second.id}`)).toBeTruthy();
    expect(screen.getByText(`${first.profile.displayName} pasa a Revisadas`)).toBeTruthy();
    expect(screen.queryByText(/Descartaste a/)).toBeNull();
    expect(screen.queryByText(/La encontrarás en Revisadas/)).toBeNull();
    await fireEvent.press(screen.getByRole('tab', { name: /Revisadas/ }));
    const row = await screen.findByTestId(`reviewed-${first.id}`);
    expect(within(row).getByText('Descartada')).toBeTruthy();
  });

  it('decides by swipe: right = «Me interesa», left = «Descartar», a short drag does nothing', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const respond = jest.spyOn(repositories.recommendations, 'respond');
    await renderWithProviders(<RecommendationsScreen />, { repositories });
    await screen.findByTestId(`rec-${first.id}`);
    const pan = getByGestureTestId('recommendation-swipe-pan');
    await act(async () => {
      fireGestureHandler(pan, [{ translationX: 20, velocityX: 100 }]);
    });
    expect(respond).not.toHaveBeenCalled();
    await act(async () => {
      fireGestureHandler(pan, [{ translationX: 300, velocityX: 200 }]);
    });
    expect(await screen.findByTestId(`rec-${second.id}`)).toBeTruthy();
    expect(respond).toHaveBeenCalledWith(first.id, 'accepted');
    await act(async () => {
      fireGestureHandler(getByGestureTestId('recommendation-swipe-pan'), [
        { translationX: -300, velocityX: -200 },
      ]);
    });
    await waitFor(() => expect(respond).toHaveBeenCalledWith(second.id, 'dismissed'));
  });

  it('ignores a second decision while one is in flight', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const real = repositories.recommendations.respond.bind(repositories.recommendations);
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    const respond = jest
      .spyOn(repositories.recommendations, 'respond')
      .mockImplementation(async (id, decision) => {
        await gate;
        return real(id, decision);
      });
    await renderWithProviders(<RecommendationsScreen />, { repositories });
    await screen.findByTestId(`rec-${first.id}`);
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    await fireEvent.press(actions().getByRole('button', { name: 'Me interesa' }));
    await fireEvent.press(actions().getByRole('button', { name: 'Descartar' }));
    expect(respond).toHaveBeenCalledTimes(1);
    await act(async () => release());
    await screen.findByTestId(`rec-${second.id}`);
    expect(respond).toHaveBeenCalledTimes(1);
  });

  it('undo returns the last decision to Nuevas', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const respond = jest.spyOn(repositories.recommendations, 'respond');
    await renderWithProviders(<RecommendationsScreen />, { repositories });
    await screen.findByTestId(`rec-${first.id}`);
    await fireEvent.press(actions().getByRole('button', { name: 'Descartar' }));
    await screen.findByTestId(`rec-${second.id}`);
    await press('Deshacer');
    expect(await screen.findByTestId(`rec-${first.id}`)).toBeTruthy();
    expect(screen.queryByTestId(`rec-${second.id}`)).toBeNull();
    expect(respond).toHaveBeenLastCalledWith(first.id, 'pending');
    expect(screen.getByRole('tab', { name: `Nuevas, ${recommendations.length}` })).toBeTruthy();
  });

  it('recovers a dismissed proposal from Revisadas', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    await screen.findByTestId(`rec-${first.id}`);
    await fireEvent.press(actions().getByRole('button', { name: 'Descartar' }));
    await screen.findByTestId(`rec-${second.id}`);
    await fireEvent.press(screen.getByRole('tab', { name: /Revisadas/ }));
    await press(`Recuperar a ${first.profile.displayName} en Nuevas`);
    await waitFor(() => expect(screen.queryByTestId(`reviewed-${first.id}`)).toBeNull());
    await fireEvent.press(screen.getByRole('tab', { name: /Nuevas/ }));
    expect(await screen.findByTestId(`rec-${first.id}`)).toBeTruthy();
  });

  it('a dismissed proposal can also become «Me interesa»', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    await screen.findByTestId(`rec-${first.id}`);
    await fireEvent.press(actions().getByRole('button', { name: 'Descartar' }));
    await screen.findByTestId(`rec-${second.id}`);
    await fireEvent.press(screen.getByRole('tab', { name: /Revisadas/ }));
    await press(`Me interesa ${first.profile.displayName}`);
    const row = await screen.findByTestId(`reviewed-${first.id}`);
    expect(await within(row).findByText('Te interesa · Esperando su respuesta')).toBeTruthy();
  });

  it('opens the full profile with distance and the same decisions', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    const card = await screen.findByTestId(`rec-${first.id}`);
    await fireEvent.press(within(card).getByRole('button', { name: 'Ver perfil completo' }));
    const sheet = await screen.findByTestId('profile-detail-sheet');
    expect(first.profile.distanceKm).toBeDefined();
    expect(
      within(sheet).getByText(
        `A unos ${Math.max(1, Math.round(first.profile.distanceKm!))} km de ti`,
      ),
    ).toBeTruthy();
    await fireEvent.press(within(sheet).getByRole('button', { name: 'Descartar' }));
    await waitFor(() => expect(screen.queryByTestId(`rec-${first.id}`)).toBeNull());
  });

  it('shows «Estás al día» with a link to Revisadas once all are reviewed', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    for (const rec of sorted) {
      await screen.findByTestId(`rec-${rec.id}`);
      await fireEvent.press(actions().getByRole('button', { name: 'Descartar' }));
      await waitFor(() => expect(screen.queryByTestId(`rec-${rec.id}`)).toBeNull());
    }
    expect(await screen.findByText('Estás al día')).toBeTruthy();
    await press('Ver revisadas');
    expect(await screen.findByTestId(`reviewed-${sorted[sorted.length - 1]!.id}`)).toBeTruthy();
  });

  it('shows a retry state when loading fails', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    jest.spyOn(repositories.recommendations, 'list').mockRejectedValueOnce(new Error('boom'));
    await renderWithProviders(<RecommendationsScreen />, { repositories });
    expect(await screen.findByText('No hemos podido cargar los datos')).toBeTruthy();
    await press('Reintentar');
    expect(await screen.findByTestId(`rec-${first.id}`)).toBeTruthy();
  });
});
