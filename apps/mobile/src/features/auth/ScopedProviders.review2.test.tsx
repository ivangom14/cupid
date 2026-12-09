// Revisión de seguridad 2: ninguna cuenta ve (ni por un fotograma) datos en caché de la anterior.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, waitFor } from '@testing-library/react-native';
import { Text } from 'react-native';

import { useRepositories } from '@/data/DataSourceProvider';
import { scopedKey } from '@/data/storageScope';
import { useRecommendations } from '@/features/recommendations/hooks';
import { AuthContext } from '@/session/authContext';
import { useSession } from '@/session/SessionProvider';

import { ScopedProviders } from './ScopedProviders';
import { authValue } from './testSupport';

const A = { kind: 'account', accountId: 'acc-a' } as const;
const B = { kind: 'account', accountId: 'acc-b' } as const;

const seen: string[] = [];

function Probe() {
  const recs = useRecommendations();
  const session = useSession();
  const repos = useRepositories();
  const first = recs.data?.[0];
  seen.push(
    JSON.stringify({
      status: first?.status ?? null,
      roles: session.roles,
      evaluated: session.activity.evaluated,
    }),
  );
  return (
    <>
      <Text testID="status">{first?.status ?? 'none'}</Text>
      <Text testID="roles">{session.roles.join(',')}</Text>
      <Text
        testID="act"
        onPress={() => {
          if (first) void repos.recommendations.respond(first.id, 'dismissed');
        }}
      />
    </>
  );
}

const tree = (client: QueryClient, scope: typeof A | typeof B | null) => (
  <QueryClientProvider client={client}>
    <AuthContext.Provider value={authValue({ status: scope ? 'signedIn' : 'signedOut', scope })}>
      <ScopedProviders>
        <Probe />
      </ScopedProviders>
    </AuthContext.Provider>
  </QueryClientProvider>
);

describe('aislamiento entre cuentas en el mismo dispositivo', () => {
  beforeEach(() => {
    seen.length = 0;
    return AsyncStorage.clear();
  });

  it('un cambio directo A→B nunca renderiza decisiones, roles ni veredictos de A en B', async () => {
    await AsyncStorage.multiSet([
      [scopedKey(A, 'roles.v1'), '["cupid"]'],
      [scopedKey(A, 'activity.v1'), JSON.stringify({ verdicts: { p1: 'fit' } })],
    ]);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const view = await render(tree(client, A));
    await waitFor(() => expect(view.getByTestId('roles').props.children).toBe('cupid'), {
      timeout: 3000,
    });
    await waitFor(() => expect(view.getByTestId('status').props.children).not.toBe('none'), {
      timeout: 3000,
    });
    // Datos de A en la caché (con staleTime infinito, listos para filtrarse).
    client.setQueryData(['recommendations'], [{ id: 'x', status: 'dismissed' }]);
    seen.length = 0;
    await act(async () => {
      view.rerender(tree(client, B));
    });
    await waitFor(() => expect(view.getByTestId('roles').props.children).toBe(''));
    for (const frame of seen) {
      expect(frame).not.toContain('dismissed');
      expect(frame).not.toContain('cupid');
      expect(frame).not.toContain('"evaluated":1');
    }
  });

  it('A → sin sesión → B: la caché queda vacía y B parte de cero', async () => {
    await AsyncStorage.setItem(scopedKey(A, 'roles.v1'), '["cupid"]');
    const client = new QueryClient();
    const view = await render(tree(client, A));
    await waitFor(() => expect(view.getByTestId('roles').props.children).toBe('cupid'), {
      timeout: 3000,
    });
    client.setQueryData(['me', 'profile'], { secret: 'de A' });
    await act(async () => {
      view.rerender(tree(client, null));
    });
    expect(client.getQueryData(['me', 'profile'])).toBeUndefined();
    await act(async () => {
      view.rerender(tree(client, B));
    });
    await waitFor(() => expect(view.getByTestId('roles').props.children).toBe(''));
    expect(client.getQueryData(['me', 'profile'])).toBeUndefined();
  });
});
