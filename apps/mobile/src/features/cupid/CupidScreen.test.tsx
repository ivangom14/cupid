import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import { act } from 'react';
import { fireGestureHandler, getByGestureTestId } from 'react-native-gesture-handler/jest-utils';

import { createMockRepositories } from '@/data/mock';
import { pairs as fixturePairs } from '@/data/mock/fixtures';
import { applicableReasons, REASON_LABELS, type AffinityReason } from '@/domain';
import { renderWithProviders } from '@/test/utils';

import { CupidScreen } from './CupidScreen';

const ALL_REASONS = Object.keys(REASON_LABELS) as AffinityReason[];
const press = (name: string) => fireEvent.press(screen.getByRole('button', { name }));
const counter = () => within(screen.getByTestId('session-counter'));

describe('CupidScreen', () => {
  it('shows the first pair, common sparks and demo labelling', async () => {
    await renderWithProviders(<CupidScreen />);
    expect(await screen.findByText(/^Lucía Ferrán, \d+/)).toBeTruthy();
    expect(screen.getByText(/^Hugo Salinas, \d+/)).toBeTruthy();
    expect(screen.getByText('Chispas en común')).toBeTruthy();
    expect(screen.getByText('Demo')).toBeTruthy();
    expect(counter().getByText('0 evaluadas · 0 flechazos')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Deshacer' }).props.accessibilityState.disabled).toBe(
      true,
    );
  });

  it('¡Flechazo! counts the evaluation, shows the moment and the next pair', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText(/^Lucía Ferrán/);
    await press('¡Flechazo!');
    expect(await screen.findByText(/^Mateo Arriaga/)).toBeTruthy();
    expect(screen.queryByText(/^Lucía Ferrán/)).toBeNull();
    expect(counter().getByText('1 evaluada · 1 flechazo')).toBeTruthy();
    expect(screen.getByText('Tu recomendación cuenta')).toBeTruthy();
  });

  it('keeps the next pair rendered underneath, hidden from assistive tech', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText(/^Lucía Ferrán/);
    const preview = screen.getByTestId('next-pair-preview', { includeHiddenElements: true });
    expect(preview.props.pointerEvents).toBe('none');
    expect(within(preview).queryAllByRole('button', { includeHiddenElements: true })).toHaveLength(
      0,
    );
    expect(
      within(preview).getByText(/^Mateo Arriaga/, { includeHiddenElements: true }),
    ).toBeTruthy();
    // Para lectores de pantalla solo existe la pareja actual.
    expect(screen.queryByText(/^Mateo Arriaga/)).toBeNull();
  });

  it('No encajan and Tengo dudas are recorded with the right verdict', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(/^Lucía Ferrán/);
    await press('No encajan');
    await screen.findByText(/^Mateo Arriaga/);
    await press('Tengo dudas');
    await screen.findByText(/^Carmen Olmedo/);
    expect(submit).toHaveBeenNthCalledWith(1, { pairId: 'pair-1', verdict: 'no_fit', reasons: [] });
    expect(submit).toHaveBeenNthCalledWith(2, { pairId: 'pair-2', verdict: 'unsure', reasons: [] });
    expect(counter().getByText('2 evaluadas · 0 flechazos')).toBeTruthy();
  });

  it('Saltar moves on without evaluating or submitting', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(/^Lucía Ferrán/);
    await press('Saltar');
    expect(await screen.findByText(/^Mateo Arriaga/)).toBeTruthy();
    expect(counter().getByText('0 evaluadas · 0 flechazos')).toBeTruthy();
    expect(submit).not.toHaveBeenCalled();
  });

  it('undo after ¡Flechazo! restores the pair, the counters and retracts the evaluation', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const retract = jest.spyOn(repositories.cupid, 'retractEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(/^Lucía Ferrán/);
    await press('¡Flechazo!');
    await screen.findByText(/^Mateo Arriaga/);
    await press('Deshacer');
    expect(await screen.findByText(/^Lucía Ferrán/)).toBeTruthy();
    expect(retract).toHaveBeenCalledWith('pair-1');
    expect(counter().getByText('0 evaluadas · 0 flechazos')).toBeTruthy();
    // Volver a decidir sustituye, no duplica.
    await press('¡Flechazo!');
    await screen.findByText(/^Mateo Arriaga/);
    expect(counter().getByText('1 evaluada · 1 flechazo')).toBeTruthy();
  });

  it('undo after Saltar restores the pair and the skipped counter', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText(/^Lucía Ferrán/);
    await press('Saltar');
    await screen.findByText(/^Mateo Arriaga/);
    await press('Deshacer');
    expect(await screen.findByText(/^Lucía Ferrán/)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Deshacer' }).props.accessibilityState.disabled).toBe(
      true,
    );
  });

  it('a rapid double press evaluates only once', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    let release: () => void = () => undefined;
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation').mockImplementation(
      () =>
        new Promise((resolve) => {
          release = () => resolve({ accepted: true });
        }),
    );
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(/^Lucía Ferrán/);
    await press('¡Flechazo!');
    await press('¡Flechazo!');
    await press('No encajan');
    expect(submit).toHaveBeenCalledTimes(1);
    release();
    expect(await screen.findByText(/^Mateo Arriaga/)).toBeTruthy();
    expect(counter().getByText('1 evaluada · 1 flechazo')).toBeTruthy();
    expect(submit).toHaveBeenCalledTimes(1);
  });

  it('a failed submission returns the card, shows an error and does not count', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    jest.spyOn(repositories.cupid, 'submitEvaluation').mockRejectedValueOnce(new Error('boom'));
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(/^Lucía Ferrán/);
    await press('¡Flechazo!');
    expect(
      await screen.findByText('No se pudo guardar tu evaluación. Inténtalo de nuevo.'),
    ).toBeTruthy();
    expect(screen.getByText(/^Lucía Ferrán/)).toBeTruthy();
    expect(counter().getByText('0 evaluadas · 0 flechazos')).toBeTruthy();
    await press('¡Flechazo!');
    expect(await screen.findByText(/^Mateo Arriaga/)).toBeTruthy();
    expect(counter().getByText('1 evaluada · 1 flechazo')).toBeTruthy();
  });

  it('reasons are collapsed, only applicable ones are offered, and they reset on the next pair', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(/^Lucía Ferrán/);
    expect(screen.queryByRole('button', { name: 'Valores' })).toBeNull();
    await press('¿Por qué? (opcional)');
    const applicable = applicableReasons(fixturePairs[0]!);
    for (const r of ALL_REASONS) {
      const chip = screen.queryByRole('button', { name: REASON_LABELS[r] });
      expect(!!chip).toBe(applicable.includes(r));
    }
    await press('Valores');
    expect(screen.getByRole('button', { name: 'Valores' }).props.accessibilityState.selected).toBe(
      true,
    );
    await press('¡Flechazo!');
    await screen.findByText(/^Mateo Arriaga/);
    expect(submit).toHaveBeenCalledWith({ pairId: 'pair-1', verdict: 'fit', reasons: ['values'] });
    await press('¿Por qué? (opcional)');
    expect(screen.getByRole('button', { name: 'Valores' }).props.accessibilityState.selected).toBe(
      false,
    );
  });

  it('undo restores the reasons selected for that pair', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText(/^Lucía Ferrán/);
    await press('¿Por qué? (opcional)');
    await press('Humor');
    await press('Tengo dudas');
    await screen.findByText(/^Mateo Arriaga/);
    await press('Deshacer');
    await screen.findByText(/^Lucía Ferrán/);
    await press('¿Por qué? (opcional)');
    expect(screen.getByRole('button', { name: 'Humor' }).props.accessibilityState.selected).toBe(
      true,
    );
  });

  it('tapping a portrait opens the profile detail without deciding', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText(/^Lucía Ferrán/);
    await press('Ver perfil de Lucía Ferrán');
    expect(await screen.findByText('Sobre mí')).toBeTruthy();
    expect(screen.getByText(/Mercado, vermut sin prisa/)).toBeTruthy();
    expect(
      within(screen.getByTestId('session-counter', { includeHiddenElements: true })).getByText(
        '0 evaluadas · 0 flechazos',
        { includeHiddenElements: true },
      ),
    ).toBeTruthy();
  });

  it('a swipe gesture past the threshold decides like the button; a short drag does not', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<CupidScreen />, { repositories });
    await screen.findByText(/^Lucía Ferrán/);
    const pan = getByGestureTestId('cupid-swipe-pan');
    await act(async () => {
      fireGestureHandler(pan, [{ translationX: 20, velocityX: 100 }]);
    });
    expect(submit).not.toHaveBeenCalled();
    await act(async () => {
      fireGestureHandler(pan, [{ translationX: -300, velocityX: -200 }]);
    });
    expect(await screen.findByText(/^Mateo Arriaga/)).toBeTruthy();
    expect(submit).toHaveBeenCalledWith({ pairId: 'pair-1', verdict: 'no_fit', reasons: [] });
  });

  it('shows an error state with retry', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const getPairs = jest
      .spyOn(repositories.cupid, 'getPairs')
      .mockRejectedValueOnce(new Error('boom'));
    await renderWithProviders(<CupidScreen />, { repositories });
    expect(await screen.findByText('No hemos podido cargar los datos')).toBeTruthy();
    await press('Reintentar');
    expect(await screen.findByText(/^Lucía Ferrán/)).toBeTruthy();
    expect(getPairs).toHaveBeenCalledTimes(2);
  });

  it('paginates to the end summary and restarts the tour keeping the activity', async () => {
    await renderWithProviders(<CupidScreen />, {
      repositories: createMockRepositories({ latencyMs: 0, pageSize: 4 }),
    });
    for (let i = 0; i < fixturePairs.length; i++) {
      await screen.findByRole('button', { name: 'Tengo dudas' });
      await press('Tengo dudas');
      await waitFor(() =>
        expect(counter().getByText(new RegExp(`^${i + 1} evaluada`))).toBeTruthy(),
      );
    }
    expect(await screen.findByText('¡Gracias por ser Cupido!')).toBeTruthy();
    expect(screen.getByTestId('summary-Evaluadas')).toHaveTextContent(String(fixturePairs.length));
    expect(screen.getByTestId('summary-Con dudas')).toHaveTextContent(String(fixturePairs.length));
    await press('Volver a empezar la demo');
    expect(await screen.findByText(/^Lucía Ferrán/)).toBeTruthy();
    expect(counter().getByText(new RegExp(`^${fixturePairs.length} evaluadas`))).toBeTruthy();
  });
});
