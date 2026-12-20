// Utilidades de prueba del chat (solo tests): API falsa + chat falso + WebSocket falso + reloj manual.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, waitFor } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { createApiRepositories, createApiChatRepository } from '@/data/api';
import type { ApiChatRepository } from '@/data/api';
import { DataSourceProvider } from '@/data/DataSourceProvider';
import type { Repositories } from '@/data/repositories';
import type { StorageScope } from '@/domain/auth/types';
import { AuthContext, type AuthContextValue } from '@/session/authContext';
import { SessionProvider } from '@/session/SessionProvider';
import { createFakeApi, type FakeApi } from '@/test/fakeApi';
import {
  FakeWebSocket,
  installFakeChat,
  manualTimers,
  type FakeChat,
  type FakeConv,
} from '@/test/fakeChat';
import { installFakeSafety, type FakeSafety } from '@/test/fakeSafety';
import { fakeAuth } from '@/test/utils';

export const ACCOUNT_A: StorageScope = { kind: 'account', accountId: 'acc-a' };
export const ACCOUNT_B: StorageScope = { kind: 'account', accountId: 'acc-b' };

export interface ChatKit {
  api: FakeApi;
  chat: FakeChat;
  safety: FakeSafety;
  timers: ReturnType<typeof manualTimers>;
  repo: ApiChatRepository;
  repositories: Repositories;
  queryClient: QueryClient;
}

export function setupChat(convs: FakeConv[] = []): ChatKit {
  FakeWebSocket.reset();
  const api = createFakeApi();
  const chat = installFakeChat(api, { convs });
  const safety = installFakeSafety(api, {
    categories: {
      conversation: ['harassment', 'scam', 'other'],
      message: ['harassment', 'sexual_content', 'other'],
    },
    names: {},
  });
  const timers = manualTimers();
  const transport = { ...api.transport, freshAccessToken: () => Promise.resolve('tok-test') };
  const repo = createApiChatRepository(transport, {
    socketOptions: {
      createSocket: (url) => new FakeWebSocket(url),
      setTimer: timers.setTimer,
      clearTimer: timers.clearTimer,
      now: timers.now,
      random: () => 0.5,
    },
  });
  const repositories: Repositories = { ...createApiRepositories(transport), chat: repo };
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, retryDelay: 0, gcTime: Infinity },
      mutations: { retry: false, gcTime: Infinity },
    },
  });
  return { api, chat, safety, timers, repo, repositories, queryClient };
}

export async function renderChat(
  ui: ReactElement,
  kit: Pick<ChatKit, 'repositories' | 'queryClient'>,
  auth: Partial<AuthContextValue> = { status: 'signedIn', scope: ACCOUNT_A },
) {
  await AsyncStorage.clear();
  const value = fakeAuth(auth);
  const tree = (node: ReactElement) => (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider
        initialMetrics={{
          frame: { x: 0, y: 0, width: 390, height: 844 },
          insets: { top: 0, left: 0, right: 0, bottom: 0 },
        }}
      >
        <QueryClientProvider client={kit.queryClient}>
          <AuthContext.Provider value={value}>
            <DataSourceProvider repositories={kit.repositories} scope={value.scope}>
              <SessionProvider scope={value.scope}>{node}</SessionProvider>
            </DataSourceProvider>
          </AuthContext.Provider>
        </QueryClientProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
  const view = await render(tree(ui));
  return { ...view, rerenderUi: (node: ReactElement) => view.rerender(tree(node)) };
}

export const callsTo = (api: FakeApi, match: string) =>
  api.calls.filter((c) => `${c.method} ${c.path}`.startsWith(match));

/** Espera a que el socket falso exista (el token llega de forma asíncrona). */
export async function socketReady(): Promise<FakeWebSocket> {
  await waitFor(() => expect(FakeWebSocket.instances.length).toBeGreaterThan(0));
  return FakeWebSocket.last;
}
