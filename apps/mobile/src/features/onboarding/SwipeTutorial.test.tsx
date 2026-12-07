import { fireEvent, screen, waitFor } from '@testing-library/react-native';

import { renderWithProviders } from '@/test/utils';

import { SwipeTutorial } from './SwipeTutorial';

const mockReplace = jest.fn();
jest.mock('expo-router', () => ({
  useRouter: () => ({ replace: mockReplace }),
  Redirect: () => null,
}));

describe('SwipeTutorial', () => {
  beforeEach(() => mockReplace.mockClear());

  it('omit marks onboarding as seen and goes to tabs', async () => {
    await renderWithProviders(<SwipeTutorial />, { roles: ['cupid'] });
    await fireEvent.press(await screen.findByRole('button', { name: 'Omitir' }));
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/cupid'));
  });

  it('has accessible decision buttons and advances through the steps', async () => {
    await renderWithProviders(<SwipeTutorial />, { roles: ['cupid', 'candidate'] });
    expect(await screen.findByRole('button', { name: '¡Flechazo!' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'No encajan' })).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Siguiente' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Siguiente' }));
    expect(screen.getByText('Tú llevas el control')).toBeTruthy();
    expect(screen.getByLabelText(/Deshacer/)).toBeTruthy();
    expect(screen.getByLabelText(/^¡Flechazo!: .*no un match/)).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Empezar' }));
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/cupid'));
  });

  it('only explains right/left and undo: no doubts or skips anywhere', async () => {
    await renderWithProviders(<SwipeTutorial />, { roles: ['cupid'] });
    await screen.findByTestId('swipe-demo-card');
    for (let i = 0; i < 2; i++) {
      expect(screen.queryByText(/dudas|Saltar|saltar/)).toBeNull();
      expect(screen.queryByLabelText(/dudas|Saltar|saltar/)).toBeNull();
      await fireEvent.press(screen.getByRole('button', { name: 'Siguiente' }));
    }
    expect(screen.queryByText(/dudas|Saltar|saltar/)).toBeNull();
    expect(screen.queryByLabelText(/dudas|Saltar|saltar/)).toBeNull();
    expect(screen.getByRole('button', { name: 'Omitir' })).toBeTruthy();
  });

  it('demo buttons give feedback', async () => {
    await renderWithProviders(<SwipeTutorial />, { roles: ['cupid'] });
    await fireEvent.press(await screen.findByTestId('demo-fit'));
    expect(await screen.findByText(/Así dices «creo que encajan»/)).toBeTruthy();
  });
});
