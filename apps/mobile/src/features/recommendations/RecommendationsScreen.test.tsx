import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import { renderWithProviders } from '@/test/utils';

import { RecommendationsScreen } from './RecommendationsScreen';

describe('RecommendationsScreen', () => {
  it('shows one large card with support text, never a percentage', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    expect(await screen.findByText('14 Cupidos creen que encajáis')).toBeTruthy();
    expect(screen.getAllByText('Simulado').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByTestId('rec-rec-1')).toBeTruthy();
    expect(screen.queryByTestId('rec-rec-2')).toBeNull();
    expect(screen.queryByText(/%/)).toBeNull();
  });

  it('explains community support on demand', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    await screen.findByTestId('rec-rec-1');
    expect(screen.queryByText(/No es una predicción/)).toBeNull();
    await fireEvent.press(
      screen.getByRole('button', { name: 'Qué significa el apoyo de la comunidad' }),
    );
    expect(screen.getByText(/No es una predicción ni una probabilidad/)).toBeTruthy();
  });

  it('moves through proposals with previous/next buttons', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    await screen.findByTestId('rec-rec-1');
    expect(screen.getByRole('button', { name: 'Propuesta anterior' })).toBeDisabled();
    await fireEvent.press(screen.getByRole('button', { name: 'Propuesta siguiente' }));
    expect(screen.getByTestId('rec-rec-2')).toBeTruthy();
    expect(screen.getByText('Propuesta 2 de 6')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Propuesta anterior' }));
    expect(screen.getByTestId('rec-rec-1')).toBeTruthy();
  });

  it('accepting shows a local «Te interesa» state, never a match', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    await screen.findByTestId('rec-rec-1');
    await fireEvent.press(
      within(screen.getByTestId('rec-actions')).getByRole('button', { name: 'Me interesa' }),
    );
    expect(await screen.findByText(/Te interesa .* Esperando su respuesta/)).toBeTruthy();
    expect(screen.getByText(/no hay respuesta de la otra persona/)).toBeTruthy();
    await fireEvent.press(screen.getByRole('tab', { name: /Revisadas/ }));
    const row = await screen.findByTestId('reviewed-rec-1');
    expect(within(row).getByText('Te interesa · Esperando su respuesta')).toBeTruthy();
    expect(screen.queryByText(/match/i)).toBeNull();
  });

  it('dismissing moves the proposal to Revisadas as «Descartada»', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    await screen.findByTestId('rec-rec-1');
    await fireEvent.press(
      within(screen.getByTestId('rec-actions')).getByRole('button', { name: 'Descartar' }),
    );
    await waitFor(() => expect(screen.queryByTestId('rec-rec-1')).toBeNull());
    expect(screen.getByTestId('rec-rec-2')).toBeTruthy();
    await fireEvent.press(screen.getByRole('tab', { name: /Revisadas/ }));
    const row = await screen.findByTestId('reviewed-rec-1');
    expect(within(row).getByText('Descartada')).toBeTruthy();
  });

  it('opens the profile sheet with the same actions', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    const card = await screen.findByTestId('rec-rec-1');
    await fireEvent.press(within(card).getByRole('button', { name: 'Ver perfil' }));
    const sheet = await screen.findByTestId('profile-detail-sheet');
    await fireEvent.press(within(sheet).getByRole('button', { name: 'Descartar' }));
    await waitFor(() => expect(screen.queryByTestId('rec-rec-1')).toBeNull());
  });

  it('shows a friendly empty state with a link to Revisadas once all are reviewed', async () => {
    await renderWithProviders(<RecommendationsScreen />);
    for (let i = 1; i <= 6; i++) {
      await screen.findByTestId(`rec-rec-${i}`);
      await fireEvent.press(
        within(screen.getByTestId('rec-actions')).getByRole('button', { name: 'Descartar' }),
      );
      await waitFor(() => expect(screen.queryByTestId(`rec-rec-${i}`)).toBeNull());
    }
    expect(await screen.findByText('Estás al día')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Ver revisadas' }));
    expect(await screen.findByTestId('reviewed-rec-6')).toBeTruthy();
  });
});
