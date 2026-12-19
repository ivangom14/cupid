// Fase 7: nada de conexiones, recomendaciones ni impacto de una cuenta sobrevive al cambio de cuenta
// o al cierre de sesión, y nunca se guardan en el almacenamiento local.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render } from '@testing-library/react-native';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

import { ScopedProviders } from '@/features/auth/ScopedProviders';
import { authValue } from '@/features/auth/testSupport';
import { AuthContext } from '@/session/authContext';

import { CONNECTIONS_KEY, FEED_KEY, IMPACT_KEY, connectionKey } from './hooks';

const A = { kind: 'account', accountId: 'acc-a' } as const;
const B = { kind: 'account', accountId: 'acc-b' } as const;

const tree = (client: QueryClient, scope: typeof A | typeof B | null) => (
  <QueryClientProvider client={client}>
    <AuthContext.Provider value={authValue({ status: scope ? 'signedIn' : 'signedOut', scope })}>
      <ScopedProviders>{null}</ScopedProviders>
    </AuthContext.Provider>
  </QueryClientProvider>
);

const fill = (client: QueryClient) => {
  client.setQueryData(FEED_KEY, { items: [{ id: 'r-de-A' }] });
  client.setQueryData(CONNECTIONS_KEY, { pages: [{ items: [{ id: 'm-de-A' }] }] });
  client.setQueryData(connectionKey('m-de-A'), { id: 'm-de-A' });
  client.setQueryData(IMPACT_KEY, { connections: 9 });
};
const empty = (client: QueryClient) => {
  expect(client.getQueryData(FEED_KEY)).toBeUndefined();
  expect(client.getQueryData(CONNECTIONS_KEY)).toBeUndefined();
  expect(client.getQueryData(connectionKey('m-de-A'))).toBeUndefined();
  expect(client.getQueryData(IMPACT_KEY)).toBeUndefined();
};

describe('conexiones y cambio de cuenta', () => {
  beforeEach(() => AsyncStorage.clear());

  it('A → B vacía feed, lista, detalle e impacto', async () => {
    const client = new QueryClient();
    const view = await render(tree(client, A));
    fill(client);
    await act(async () => {
      view.rerender(tree(client, B));
    });
    empty(client);
  });

  it('A → sin sesión vacía todo', async () => {
    const client = new QueryClient();
    const view = await render(tree(client, A));
    fill(client);
    await act(async () => {
      view.rerender(tree(client, null));
    });
    empty(client);
  });

  it('el código de conexiones nunca usa el almacenamiento local ni localStorage', () => {
    const dir = __dirname;
    const sources = readdirSync(dir).filter((f) => /\.tsx?$/.test(f) && !/\.test\./.test(f));
    expect(sources.length).toBeGreaterThan(5);
    for (const file of sources) {
      const text = readFileSync(join(dir, file), 'utf8');
      expect(text).not.toMatch(/AsyncStorage|localStorage|SecureStore/);
    }
  });
});
