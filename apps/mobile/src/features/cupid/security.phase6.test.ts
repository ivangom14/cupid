// Revisión de seguridad de la Fase 6 (móvil): en producción lo que se desecha al cambiar de ámbito
// es el REPOSITORIO (`DataSourceProvider` llama a `dispose()`), no la cola. Estas pruebas usan el
// repositorio real con un transporte simulado y comprueban que, tras desecharlo, la cola de la
// cuenta anterior no emite peticiones ni toca la caché compartida.
import { QueryClient } from '@tanstack/react-query';

import { createApiCupidRepository } from '@/data/api/apiCupidRepository';
import type { ApiTransport } from '@/data/api/transport';
import type { CupidActivity } from '@/domain/assignments';
import { ConnectionError } from '@/domain/profile';

import { ACTIVITY_KEY, EvaluationQueue } from './evaluationQueue';

const settle = () => new Promise<void>((resolve) => setImmediate(resolve));

const RECEIPT = {
  operationId: 'op',
  assignmentId: 'a1',
  decision: 'fit',
  recordedAt: '2026-12-10T10:00:00.000Z',
  replayed: false,
  activity: { evaluated: 99, fits: 99, noFits: 0 },
};

const ACTIVITY_OF_NEW_ACCOUNT = {
  totals: { evaluated: 1, fits: 1, noFits: 0 },
} as unknown as CupidActivity;

function setup(request: (spec: { body?: unknown }) => Promise<unknown>) {
  const transport = {
    request: jest.fn((spec: { body?: unknown }) => request(spec)),
    upload: jest.fn(),
    loadBlob: jest.fn(),
    absoluteUrl: (p: string) => `http://api.test${p}`,
  } as unknown as ApiTransport;
  const repo = createApiCupidRepository(transport);
  const client = new QueryClient({ defaultOptions: { queries: { gcTime: Infinity } } });
  const sleeps: (() => void)[] = [];
  const queue = new EvaluationQueue(repo, {
    maxOpen: 3,
    client,
    sleep: () => new Promise<void>((resolve) => sleeps.push(resolve)),
  });
  return { transport, repo, client, queue, sleeps };
}

describe('phase 6 security: scope change with a pending evaluation', () => {
  it('disposing the REPOSITORY during a retry wait sends nothing more and never touches the cache', async () => {
    const { transport, repo, client, queue, sleeps } = setup(async () => {
      throw new ConnectionError('network');
    });
    queue.submit('a1', 'fit');
    await settle();
    expect(transport.request).toHaveBeenCalledTimes(1);
    expect(sleeps).toHaveLength(1); // waiting before the first retry
    // Account switch: the cache is cleared and the repository disposed (the queue is NOT).
    client.clear();
    repo.dispose();
    client.setQueryData(ACTIVITY_KEY, ACTIVITY_OF_NEW_ACCOUNT);
    sleeps[0]!();
    await settle();
    expect(transport.request).toHaveBeenCalledTimes(1); // no request of the previous account
    expect(client.getQueryData(ACTIVITY_KEY)).toBe(ACTIVITY_OF_NEW_ACCOUNT);
  });

  it('a response that arrives after the repository was disposed is dropped (no counters of the old account)', async () => {
    let answer!: (r: unknown) => void;
    const { transport, repo, client, queue } = setup(
      () => new Promise((resolve) => (answer = resolve)),
    );
    queue.submit('a1', 'fit');
    await settle();
    expect(transport.request).toHaveBeenCalledTimes(1);
    client.clear();
    repo.dispose();
    client.setQueryData(ACTIVITY_KEY, ACTIVITY_OF_NEW_ACCOUNT);
    answer(RECEIPT);
    await settle();
    expect(client.getQueryData(ACTIVITY_KEY)).toBe(ACTIVITY_OF_NEW_ACCOUNT);
    expect(client.isFetching()).toBe(0);
    expect(queue.getSnapshot().every((o) => o.status !== 'confirmed')).toBe(true);
  });

  it('a stale queue of a disposed repository cannot send even if the UI still holds it', async () => {
    const { transport, repo, queue } = setup(async () => RECEIPT);
    repo.dispose();
    queue.submit('a1', 'no_fit');
    await settle();
    expect(transport.request).not.toHaveBeenCalled();
  });

  it('every automatic resend carries the SAME operationId', async () => {
    const ids: string[] = [];
    const { queue, sleeps } = setup(async (spec) => {
      ids.push((spec.body as { operationId: string }).operationId);
      throw new ConnectionError('network');
    });
    queue.submit('a1', 'fit');
    for (let i = 0; i < 4; i += 1) {
      await settle();
      sleeps.shift()?.();
    }
    await settle();
    expect(ids.length).toBeGreaterThan(1);
    expect(new Set(ids).size).toBe(1);
  });
});
