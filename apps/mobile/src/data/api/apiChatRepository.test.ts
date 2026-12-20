import { AuthError } from '@/domain/auth/types';
import { ChatError } from '@/domain/chat';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { apiError, createFakeApi } from '@/test/fakeApi';
import { fakeConv, installFakeChat, msg } from '@/test/fakeChat';

import { createApiChatRepository } from './apiChatRepository';

function make() {
  const api = createFakeApi();
  const server = installFakeChat(api, {
    convs: [
      fakeConv('c1', 'Lucía', {
        messages: [msg(1, false, 'Hola'), msg(2, true, 'Hola, Lucía', undefined, 'cid-2')],
      }),
    ],
  });
  const repo = createApiChatRepository(api.transport);
  return { api, server, repo };
}

describe('apiChatRepository', () => {
  it('maps the list to domain: first name, age, photo, preview and unread', async () => {
    const { repo } = make();
    const page = await repo.listConversations();
    expect(page.nextCursor).toBeNull();
    expect(page.items[0]).toMatchObject({
      id: 'c1',
      profile: { displayName: 'Lucía', age: 31 },
      lastMessage: { preview: 'Hola, Lucía', sentByMe: true, seq: 2 },
      unreadCount: 1,
    });
    expect(page.items[0]!.profile.photos).toHaveLength(1);
    // Nada de ids de cuenta ni del origen del match.
    expect(JSON.stringify(page)).not.toMatch(/accountId|cupid|vote|evaluation/i);
  });

  it('asks for messages with before / after / limit', async () => {
    const { repo, api } = make();
    await repo.listMessages('c1');
    await repo.listMessages('c1', { before: 2, limit: 30 });
    await repo.listMessages('c1', { after: 1 });
    expect(api.calls.map((c) => c.path)).toEqual([
      '/conversations/c1/messages',
      '/conversations/c1/messages?before=2&limit=30',
      '/conversations/c1/messages?after=1',
    ]);
  });

  it('sends the same clientMessageId on retries and the server replays it', async () => {
    const { repo, server } = make();
    const first = await repo.sendMessage('c1', 'cid-new', 'Hola otra vez');
    const again = await repo.sendMessage('c1', 'cid-new', 'Hola otra vez');
    expect(first.replayed).toBe(false);
    expect(again.replayed).toBe(true);
    expect(again.message.id).toBe(first.message.id);
    expect(server.convs[0]!.messages).toHaveLength(3);
  });

  it('marks read and returns the server state', async () => {
    const { repo } = make();
    expect(await repo.markRead('c1', 2)).toEqual({ myReadSeq: 2, unreadCount: 0 });
  });

  it('translates 404 / 410 / 429 / 422 / 5xx / network without server text', async () => {
    const { repo, api } = make();
    api.failNext('GET /conversations/x', apiError(404, 'conversation_not_found'));
    await expect(repo.getConversation('x')).rejects.toMatchObject({
      code: 'conversation_not_found',
    });
    api.failNext('GET /conversations/x', apiError(410, 'conversation_unavailable'));
    await expect(repo.getConversation('x')).rejects.toBeInstanceOf(ChatError);
    api.failNext(
      'POST /conversations/c1/messages',
      apiError(429, 'rate_limited', { retryAfterSeconds: 4 }),
    );
    await expect(repo.sendMessage('c1', 'a', 'b')).rejects.toMatchObject({
      code: 'rate_limited',
      retryAfterSeconds: 4,
    });
    api.failNext('POST /conversations/c1/messages', apiError(422, 'validation_failed'));
    await expect(repo.sendMessage('c1', 'a', 'b')).rejects.toMatchObject({
      code: 'validation_failed',
    });
    api.failNext('GET /conversations/summary', apiError(503, 'unavailable'));
    await expect(repo.getSummary()).rejects.toBeInstanceOf(ConnectionError);
    api.failNext('GET /conversations/summary', new AuthError({ kind: 'network' }));
    await expect(repo.getSummary()).rejects.toBeInstanceOf(ConnectionError);
  });

  it('after dispose nothing leaves and the socket is shut down', async () => {
    const { repo, api } = make();
    repo.dispose();
    await expect(repo.listConversations()).rejects.toBeInstanceOf(ScopeDisposedError);
    expect(api.calls).toHaveLength(0);
    expect(repo.realtime.getState()).toBe('stopped');
    expect(repo.realtime.acquire()()).toBeUndefined();
  });
});
