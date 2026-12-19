import { fireEvent, screen, waitFor } from '@testing-library/react-native';
import { useState } from 'react';
import { Pressable } from 'react-native';

import { createApiRepositories } from '@/data/api';
import { createFakeApi } from '@/test/fakeApi';
import { fakeRec, installFakeConnections } from '@/test/fakeConnections';
import { renderWithProviders } from '@/test/utils';

import { MatchMoment } from './MatchMoment';

let mockReduced = false;
jest.mock('@/lib/motion', () => ({
  useReducedMotion: () => mockReduced,
  useDuration: (ms: number) => (mockReduced ? 0 : ms),
  PRESS_SCALE: 0.96,
}));

const ACCOUNT = { kind: 'account', accountId: 'acc-a' } as const;

function setup() {
  const api = createFakeApi();
  const server = installFakeConnections(api, {
    recs: [fakeRec('r1', 'Lucía')],
    matches: [{ id: 'm1', name: 'Lucía', status: 'active', celebrate: true }],
  });
  return { api, server, repositories: createApiRepositories(api.transport) };
}
const show = (
  repositories: ReturnType<typeof setup>['repositories'],
  handlers: Partial<React.ComponentProps<typeof MatchMoment>> = {},
  matchId: string | null = 'm1',
) =>
  renderWithProviders(
    <MatchMoment
      matchId={matchId}
      onClose={() => undefined}
      onViewConnection={() => undefined}
      {...handlers}
    />,
    { auth: { status: 'signedIn', scope: ACCOUNT }, repositories },
  );
const flat = (style: unknown): Record<string, unknown> =>
  Object.assign({}, ...[style].flat(5).filter(Boolean)) as Record<string, unknown>;

describe('MatchMoment', () => {
  afterEach(() => {
    mockReduced = false;
  });

  it('shows both photos, the title and the community reference, without any message action', async () => {
    const { repositories } = setup();
    await show(repositories);
    expect(await screen.findByText('¡Habéis conectado!')).toBeTruthy();
    expect(await screen.findByTestId('match-photo-other')).toBeTruthy();
    expect(screen.getByTestId('match-photo-mine')).toBeTruthy();
    expect(screen.getByText('La comunidad os vio encajar.')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Ver conexión' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Seguir descubriendo' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: /mensaje|chat|escribir/i })).toBeNull();
    expect(screen.queryByText(/%|\d+ Cupidos|Flechazos/)).toBeNull();
  });

  it('records the celebration exactly once even if re-rendered', async () => {
    const { repositories, server } = setup();
    const onCelebrated = jest.fn();
    function Host() {
      const [n, setN] = useState(0);
      return (
        <>
          <Pressable accessibilityRole="button" testID="rerender" onPress={() => setN(n + 1)} />
          <MatchMoment
            matchId="m1"
            onClose={() => undefined}
            onViewConnection={() => undefined}
            onCelebrated={() => onCelebrated()}
          />
        </>
      );
    }
    await renderWithProviders(<Host />, {
      auth: { status: 'signedIn', scope: ACCOUNT },
      repositories,
    });
    await waitFor(() => expect(server.celebratedCalls).toEqual(['m1']));
    await waitFor(() => expect(onCelebrated).toHaveBeenCalledTimes(1));
    await fireEvent.press(screen.getByTestId('rerender', { includeHiddenElements: true }));
    await fireEvent.press(screen.getByTestId('rerender', { includeHiddenElements: true }));
    expect(server.celebratedCalls).toEqual(['m1']);
    expect(onCelebrated).toHaveBeenCalledTimes(1);
  });

  it('is not shown, and records nothing, without a real match id', async () => {
    const { repositories, api, server } = setup();
    await show(repositories, {}, null);
    expect(screen.queryByText('¡Habéis conectado!')).toBeNull();
    expect(api.calls.filter((c) => c.path.startsWith('/matches'))).toHaveLength(0);
    expect(server.celebratedCalls).toEqual([]);
  });

  it('opens the connection or keeps discovering', async () => {
    const { repositories } = setup();
    const onView = jest.fn();
    const onClose = jest.fn();
    await show(repositories, { onViewConnection: onView, onClose });
    await waitFor(() => expect(screen.getByRole('button', { name: 'Ver conexión' })).toBeTruthy());
    await waitFor(() => {
      fireEvent.press(screen.getByRole('button', { name: 'Ver conexión' }));
      expect(onView).toHaveBeenCalledWith('m1');
    });
    await fireEvent.press(screen.getByRole('button', { name: 'Seguir descubriendo' }));
    expect(onClose).toHaveBeenCalled();
  });

  it('says so when the connection is no longer available', async () => {
    const { repositories, server } = setup();
    server.matches[0]!.status = 'ended';
    await show(repositories);
    expect(await screen.findByText('Esta conexión ya no está disponible.')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Ver conexión' })).toBeNull();
  });

  it('with reduced motion the photos are already in place (no entrance travel)', async () => {
    mockReduced = true;
    const { repositories } = setup();
    await show(repositories);
    const other = await screen.findByTestId('match-photo-other');
    const style = flat(other.props.style);
    expect(style.opacity).toBe(1);
    expect(JSON.stringify(style.transform ?? [])).not.toMatch(/[1-9]/);
  });

  it('with motion the entrance starts hidden and displaced', async () => {
    const { repositories } = setup();
    await show(repositories);
    const other = await screen.findByTestId('match-photo-other');
    expect(flat(other.props.style).opacity).toBe(0);
  });
});
