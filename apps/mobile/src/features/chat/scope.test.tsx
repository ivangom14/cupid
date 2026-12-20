// Fase 9: nada del chat de una cuenta sobrevive al cambio de cuenta o al cierre de sesión, y nunca se
// guarda en el almacenamiento local. El socket y las peticiones de la cuenta anterior se cortan.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render } from '@testing-library/react-native';
import { useEffect } from 'react';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

import { createApiChatRepository } from '@/data/api';
import { useRepositories } from '@/data/DataSourceProvider';
import type { ChatRepository } from '@/data/repositories';
import { ScopeDisposedError } from '@/domain/profile';
import { ScopedProviders } from '@/features/auth/ScopedProviders';
import { authValue } from '@/features/auth/testSupport';
import { AuthContext } from '@/session/authContext';
import { createFakeApi } from '@/test/fakeApi';
import { FakeWebSocket, fakeConv, installFakeChat, msg } from '@/test/fakeChat';

import { CHAT_LIST_KEY, CHAT_SUMMARY_KEY, chatDetailKey, chatMessagesKey } from './keys';
import { getOutbox } from './outbox';

const A = { kind: 'account', accountId: 'acc-a' } as const;
const B = { kind: 'account', accountId: 'acc-b' } as const;

const seen: { repo: ChatRepository | undefined } = { repo: undefined };
function Probe() {
  const repo = useRepositories().chat;
  useEffect(() => {
    seen.repo = repo;
  }, [repo]);
  return null;
}

const tree = (
  client: QueryClient,
  scope: typeof A | typeof B | null,
  transport = createFakeApi().transport,
) => (
  <QueryClientProvider client={client}>
    <AuthContext.Provider
      value={authValue({ status: scope ? 'signedIn' : 'signedOut', scope, transport })}
    >
      <ScopedProviders>
        <Probe />
      </ScopedProviders>
    </AuthContext.Provider>
  </QueryClientProvider>
);

const fill = (client: QueryClient) => {
  client.setQueryData(CHAT_LIST_KEY, { pages: [{ items: [{ id: 'c-de-A' }] }] });
  client.setQueryData(CHAT_SUMMARY_KEY, { unreadConversations: 3, unreadMessages: 7 });
  client.setQueryData(chatDetailKey('c-de-A'), { id: 'c-de-A' });
  client.setQueryData(chatMessagesKey('c-de-A'), {
    items: [{ body: 'secreto de A' }],
    hasMore: false,
  });
};
const empty = (client: QueryClient) => {
  expect(client.getQueryData(CHAT_LIST_KEY)).toBeUndefined();
  expect(client.getQueryData(CHAT_SUMMARY_KEY)).toBeUndefined();
  expect(client.getQueryData(chatDetailKey('c-de-A'))).toBeUndefined();
  expect(client.getQueryData(chatMessagesKey('c-de-A'))).toBeUndefined();
};

describe('chat y cambio de cuenta', () => {
  beforeEach(() => {
    seen.repo = undefined;
    return AsyncStorage.clear();
  });

  it('A → B: account B sees nothing of account A (conversations, counters, messages)', async () => {
    const client = new QueryClient();
    const view = await render(tree(client, A));
    fill(client);
    await act(async () => {
      view.rerender(tree(client, B));
    });
    empty(client);
  });

  it('A → signed out empties everything', async () => {
    const client = new QueryClient();
    const view = await render(tree(client, A));
    fill(client);
    await act(async () => {
      view.rerender(tree(client, null));
    });
    empty(client);
  });

  it('the repository of the previous account is disposed: no more requests, no pending queue carried over', async () => {
    const client = new QueryClient();
    const api = createFakeApi();
    const view = await render(tree(client, A, api.transport));
    const repoA = seen.repo!;
    expect(repoA).toBeDefined();
    getOutbox(repoA).put({
      clientMessageId: 'cid-de-A',
      conversationId: 'c',
      body: 'borrador de A',
      createdAt: new Date().toISOString(),
      status: 'failed',
      failure: 'network',
    });
    await act(async () => {
      view.rerender(tree(client, B, api.transport));
    });
    expect(seen.repo).not.toBe(repoA);
    await expect(repoA.listConversations()).rejects.toBeInstanceOf(ScopeDisposedError);
    expect(api.calls).toHaveLength(0);
    expect(getOutbox(seen.repo!).list('c')).toHaveLength(0);
  });

  it('there is no chat repository in the demo', async () => {
    const client = new QueryClient();
    await render(
      <QueryClientProvider client={client}>
        <AuthContext.Provider value={authValue({ status: 'demo', scope: { kind: 'demo' } })}>
          <ScopedProviders>
            <Probe />
          </ScopedProviders>
        </AuthContext.Provider>
      </QueryClientProvider>,
    );
    expect(seen.repo).toBeUndefined();
  });
});

describe('cierre de sesión y socket', () => {
  it('dispose closes the socket for good: no reconnection afterwards, even after a late close', async () => {
    FakeWebSocket.reset();
    const api = createFakeApi();
    installFakeChat(api, {
      convs: [fakeConv('c1', 'Lucía', { messages: [msg(1, false, 'hola')] })],
    });
    const repo = createApiChatRepository(
      { ...api.transport, freshAccessToken: () => Promise.resolve('tok') },
      { socketOptions: { createSocket: (url) => new FakeWebSocket(url) } },
    );
    const release = repo.realtime.acquire();
    await new Promise((r) => setTimeout(r, 0));
    const ws = FakeWebSocket.last;
    ws.ready();
    expect(repo.realtime.getState()).toBe('open');
    repo.dispose();
    expect(ws.closedWith).toBe(1000);
    expect(repo.realtime.getState()).toBe('stopped');
    ws.serverClose(1006);
    release();
    await new Promise((r) => setTimeout(r, 20));
    expect(FakeWebSocket.instances).toHaveLength(1);
  });
});

describe('privacidad local', () => {
  it('chat code never uses AsyncStorage, localStorage or SecureStore (messages are never persisted locally)', () => {
    const dirs = [__dirname, join(__dirname, '../../data/realtime')];
    for (const dir of dirs) {
      const files = readdirSync(dir).filter(
        (f) => /\.tsx?$/.test(f) && !/\.test\.|testKit/.test(f),
      );
      expect(files.length).toBeGreaterThan(2);
      for (const file of files) {
        expect(readFileSync(join(dir, file), 'utf8')).not.toMatch(
          /AsyncStorage|localStorage|SecureStore/,
        );
      }
    }
    expect(
      readFileSync(join(__dirname, '../../data/api/apiChatRepository.ts'), 'utf8'),
    ).not.toMatch(/AsyncStorage|localStorage|SecureStore|console\./);
  });

  it('never puts message content or tokens in a URL or log call', () => {
    const src = readFileSync(join(__dirname, '../../data/realtime/chatSocket.ts'), 'utf8');
    expect(src).not.toMatch(/console\./);
    expect(src).not.toMatch(/\?token=|token=\$\{/);
  });
});
