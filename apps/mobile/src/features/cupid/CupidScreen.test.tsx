import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { createMockRepositories } from '@/data/mock';
import { renderWithProviders } from '@/test/utils';

import { CupidScreen } from './CupidScreen';

describe('CupidScreen', () => {
  it('shows the first pair with demo labelling', async () => {
    await renderWithProviders(<CupidScreen />);
    expect(await screen.findByText('¿Crees que encajan?')).toBeTruthy();
    expect(screen.getByText('Datos de demostración')).toBeTruthy();
    expect(screen.getByText('Lo que tienen en común')).toBeTruthy();
    expect(screen.getByText('Evaluaciones en esta sesión: 0')).toBeTruthy();
  });

  it('evaluating increments the counter and shows the next pair', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText('Lucía Ferrán, 29');
    await fireEvent.press(screen.getByRole('button', { name: 'Intereses compartidos' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Creo que encajan' }));
    await waitFor(() => expect(screen.getByText('Evaluaciones en esta sesión: 1')).toBeTruthy());
    expect(await screen.findByText('Irene Soto, 27')).toBeTruthy();
    expect(screen.queryByText('Lucía Ferrán, 29')).toBeNull();
  });

  it('skip moves on without counting', async () => {
    await renderWithProviders(<CupidScreen />);
    await screen.findByText('Lucía Ferrán, 29');
    await fireEvent.press(screen.getByRole('button', { name: 'Saltar' }));
    expect(await screen.findByText('Irene Soto, 27')).toBeTruthy();
    expect(screen.getByText('Evaluaciones en esta sesión: 0')).toBeTruthy();
  });

  it('paginates and finally shows the empty state with restart', async () => {
    await renderWithProviders(<CupidScreen />, {
      repositories: createMockRepositories({ latencyMs: 0, pageSize: 4 }),
    });
    for (let i = 0; i < 10; i++) {
      const btn = await screen.findByRole('button', { name: 'Tengo dudas' });
      await fireEvent.press(btn);
      await waitFor(() =>
        expect(screen.getByText(`Evaluaciones en esta sesión: ${i + 1}`)).toBeTruthy(),
      );
    }
    expect(await screen.findByText('Has evaluado todas las parejas de demostración')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Reiniciar demo' }));
    expect(await screen.findByText('Lucía Ferrán, 29')).toBeTruthy();
  });

  it('shows an error state with retry', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const getPairs = jest
      .spyOn(repositories.cupid, 'getPairs')
      .mockRejectedValueOnce(new Error('boom'));
    await renderWithProviders(<CupidScreen />, { repositories });
    expect(await screen.findByText('No hemos podido cargar los datos')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByText('¿Crees que encajan?')).toBeTruthy();
    expect(getPairs).toHaveBeenCalledTimes(2);
  });
});
