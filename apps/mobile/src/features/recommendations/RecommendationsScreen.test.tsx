import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import { renderWithProviders } from '@/test/utils';

import { RecommendationsScreen } from './RecommendationsScreen';

describe('RecommendationsScreen', () => {
  it('lists simulated recommendations with disclaimer', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    expect(await screen.findByText('12 de 15 Cupidos creen que encajáis')).toBeTruthy();
    expect(screen.getAllByText('Simulado').length).toBeGreaterThanOrEqual(5);
    expect(
      screen.getAllByText(/no una predicción de compatibilidad/).length,
    ).toBeGreaterThanOrEqual(5);
  });

  it('accepting changes the status label, never a match', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    const card = await screen.findByTestId('rec-rec1');
    await fireEvent.press(within(card).getByRole('button', { name: 'Me interesa' }));
    await waitFor(() =>
      expect(
        within(screen.getByTestId('rec-rec1')).getByText(
          'Aceptada — esperando respuesta de la otra persona (simulado)',
        ),
      ).toBeTruthy(),
    );
    expect(screen.queryByText(/match/i)).toBeNull();
  });

  it('dismissing removes the card', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    const card = await screen.findByTestId('rec-rec2');
    await fireEvent.press(within(card).getByRole('button', { name: 'Descartar' }));
    await waitFor(() => expect(screen.queryByTestId('rec-rec2')).toBeNull());
    expect(screen.getByTestId('rec-rec1')).toBeTruthy();
  });
});
