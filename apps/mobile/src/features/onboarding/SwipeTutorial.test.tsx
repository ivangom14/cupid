import AsyncStorage from '@react-native-async-storage/async-storage';
import { demoKey } from '@/data/storageScope';
import { fireEvent, screen, waitFor, within } from '@testing-library/react-native';

import { createMockRepositories } from '@/data/mock';
import { ACTIVITY_STORAGE_KEY } from '@/session/SessionProvider';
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

  it('is one short screen with exactly the two real buttons and no Undo', async () => {
    await renderWithProviders(<SwipeTutorial />, { roles: ['cupid', 'candidate'] });
    const bar = within(await screen.findByTestId('action-bar'));
    expect(bar.getAllByRole('button').map((b) => b.props.accessibilityLabel)).toEqual([
      'No encajan',
      '¡Flechazo!',
    ]);
    expect(screen.queryByText(/Deshacer|deshaz/i)).toBeNull();
    expect(screen.queryByLabelText(/Deshacer|deshaz/i)).toBeNull();
    expect(screen.queryByRole('button', { name: 'Siguiente' })).toBeNull();
    expect(
      screen.getAllByTestId('flechazo-mark', { includeHiddenElements: true }).length,
    ).toBeGreaterThan(0);
    await fireEvent.press(screen.getByRole('button', { name: 'Empezar' }));
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/cupid'));
  });

  it('only explains right/left: no doubts, skips or undo anywhere', async () => {
    await renderWithProviders(<SwipeTutorial />, { roles: ['cupid'] });
    await screen.findByTestId('swipe-demo-card');
    expect(screen.queryByText(/dudas|Saltar|saltar|Deshacer/)).toBeNull();
    expect(screen.queryByLabelText(/dudas|Saltar|saltar|Deshacer/)).toBeNull();
    expect(screen.getByRole('button', { name: 'Omitir' })).toBeTruthy();
  });

  it('practising gives feedback but registers no real votes', async () => {
    const repositories = createMockRepositories({ latencyMs: 0 });
    const submit = jest.spyOn(repositories.cupid, 'submitEvaluation');
    await renderWithProviders(<SwipeTutorial />, { roles: ['cupid'], repositories });
    await fireEvent.press(await screen.findByRole('button', { name: '¡Flechazo!' }));
    expect(await screen.findByText(/Así dices «creo que encajan»/)).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'No encajan' }));
    expect(await screen.findByText(/Así dices «no veo la chispa»/)).toBeTruthy();
    expect(submit).not.toHaveBeenCalled();
    const stored = JSON.parse((await AsyncStorage.getItem(demoKey(ACTIVITY_STORAGE_KEY))) ?? '{}');
    expect(Object.keys(stored.verdicts ?? {})).toHaveLength(0);
  });
});
