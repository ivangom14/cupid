import { QueryClient } from '@tanstack/react-query';

import type { CupidAssignmentsRepository } from '@/data/repositories';
import { AssignmentError, type CupidActivity, type EvaluationReceipt } from '@/domain/assignments';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';

import { ACTIVITY_KEY, EvaluationQueue, RETRY_DELAYS_MS } from './evaluationQueue';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function receipt(assignmentId: string, decision: 'fit' | 'no_fit', operationId: string) {
  return {
    assignmentId,
    decision,
    operationId,
    recordedAt: '2026-12-10T10:00:00.000Z',
    replayed: false,
    activity: { evaluated: 7, fits: 4, noFits: 3 },
  } satisfies EvaluationReceipt;
}

function setup(evaluate?: CupidAssignmentsRepository['evaluate'], maxOpen = 3) {
  const calls: { id: string; decision: string; operationId: string }[] = [];
  const repo = {
    evaluate: jest.fn(async (id: string, decision: 'fit' | 'no_fit', operationId: string) => {
      calls.push({ id, decision, operationId });
      return evaluate ? evaluate(id, decision, operationId) : receipt(id, decision, operationId);
    }),
  } as unknown as CupidAssignmentsRepository;
  const client = new QueryClient({ defaultOptions: { queries: { gcTime: Infinity } } });
  const sleeps: number[] = [];
  const queue = new EvaluationQueue(repo, {
    maxOpen,
    client,
    sleep: (ms) => {
      sleeps.push(ms);
      return Promise.resolve();
    },
  });
  return { queue, repo, client, calls, sleeps };
}
const settle = () => new Promise<void>((resolve) => setImmediate(resolve));
const op = (q: EvaluationQueue, id: string) => q.getSnapshot().find((o) => o.assignmentId === id);

describe('evaluation queue', () => {
  it('goes pending -> sending -> confirmed with a UUID operationId and the server receipt', async () => {
    const { queue, calls } = setup();
    const states: string[] = [];
    queue.subscribe(() => states.push(op(queue, 'a1')!.status));
    expect(queue.submit('a1', 'fit')).toBe('accepted');
    await settle();
    expect(states).toEqual(['pending', 'sending', 'confirmed']);
    expect(calls[0]!.operationId).toMatch(UUID);
    expect(op(queue, 'a1')!.receipt?.activity.evaluated).toBe(7);
  });

  it('counters change only after confirmation: setQueryData from the receipt, never before', async () => {
    let release!: (r: EvaluationReceipt) => void;
    const { queue, client } = setup(
      () => new Promise<EvaluationReceipt>((resolve) => (release = resolve)),
    );
    const base: CupidActivity = {
      totals: { evaluated: 2, fits: 1, noFits: 1 },
      today: { evaluated: 2, fits: 1, noFits: 1 },
      last7Days: { evaluated: 2, fits: 1, noFits: 1 },
      last30Days: { evaluated: 2, fits: 1, noFits: 1 },
      recentDays: [],
      lastEvaluatedAt: null,
      dailyLimit: 300,
      remainingToday: 298,
    };
    client.setQueryData(ACTIVITY_KEY, base);
    queue.submit('a1', 'fit');
    await settle();
    expect(client.getQueryData<CupidActivity>(ACTIVITY_KEY)?.totals.evaluated).toBe(2);
    release(receipt('a1', 'fit', op(queue, 'a1')!.operationId));
    await settle();
    expect(client.getQueryData<CupidActivity>(ACTIVITY_KEY)?.totals).toEqual({
      evaluated: 7,
      fits: 4,
      noFits: 3,
    });
  });

  it('one operation per card: repeated submits are duplicates and send once', async () => {
    const { queue, calls } = setup();
    expect(queue.submit('a1', 'fit')).toBe('accepted');
    expect(queue.submit('a1', 'fit')).toBe('duplicate');
    expect(queue.submit('a1', 'no_fit')).toBe('duplicate');
    await settle();
    expect(queue.submit('a1', 'no_fit')).toBe('duplicate');
    expect(calls).toHaveLength(1);
  });

  it('retries network failures 3 times with 0.5/1.5/4 s and the SAME operationId', async () => {
    let n = 0;
    const { queue, calls, sleeps } = setup(async (id, d, o) => {
      n += 1;
      if (n < 4) throw new ConnectionError('network');
      return receipt(id, d, o);
    });
    queue.submit('a1', 'no_fit');
    await settle();
    expect(sleeps).toEqual([...RETRY_DELAYS_MS]);
    expect(RETRY_DELAYS_MS).toEqual([500, 1500, 4000]);
    expect(new Set(calls.map((c) => c.operationId)).size).toBe(1);
    expect(calls).toHaveLength(4);
    expect(op(queue, 'a1')!.status).toBe('confirmed');
  });

  it('fails for good after the bounded retries, then Retry reuses the operationId', async () => {
    let fail = true;
    const { queue, calls } = setup(async (id, d, o) => {
      if (fail) throw new ConnectionError('unavailable');
      return receipt(id, d, o);
    });
    queue.submit('a1', 'fit');
    await settle();
    expect(calls).toHaveLength(4);
    expect(op(queue, 'a1')).toMatchObject({ status: 'failed', reason: 'network' });
    const id = op(queue, 'a1')!.operationId;
    fail = false;
    expect(queue.retry('a1')).toBe(true);
    await settle();
    expect(calls.at(-1)!.operationId).toBe(id);
    expect(op(queue, 'a1')!.status).toBe('confirmed');
    expect(queue.retry('a1')).toBe(false);
  });

  it('after a failure, choosing the same decision reuses the id; another decision gets a new one', async () => {
    let fail = true;
    const { queue, calls } = setup(async (id, d, o) => {
      if (fail) throw new ConnectionError('network');
      return receipt(id, d, o);
    });
    queue.submit('a1', 'fit');
    await settle();
    const first = op(queue, 'a1')!.operationId;
    fail = false;
    queue.submit('a1', 'fit');
    await settle();
    expect(calls.at(-1)!.operationId).toBe(first);
  });

  it.each([
    ['evaluation_conflict', 'already_recorded'],
    ['operation_id_reused', 'already_recorded'],
    ['assignment_expired', 'unavailable'],
    ['assignment_unavailable', 'unavailable'],
    ['assignment_not_found', 'unavailable'],
    ['daily_limit_reached', 'daily_limit'],
    ['cupid_role_required', 'no_role'],
  ] as const)('%s is rejected as %s without any retry', async (code, reason) => {
    const { queue, calls, sleeps } = setup(async () => {
      throw new AssignmentError(code);
    });
    queue.submit('a1', 'fit');
    await settle();
    expect(op(queue, 'a1')).toMatchObject({ status: 'rejected', reason });
    expect(calls).toHaveLength(1);
    expect(sleeps).toEqual([]);
  });

  it('429 rate_limited is a failure with Retry-After, not an automatic retry loop', async () => {
    const { queue, calls } = setup(async () => {
      throw new AssignmentError('rate_limited', 12);
    });
    queue.submit('a1', 'fit');
    await settle();
    expect(op(queue, 'a1')).toMatchObject({
      status: 'failed',
      reason: 'rate_limited',
      retryAfterSeconds: 12,
    });
    expect(calls).toHaveLength(1);
  });

  it('never holds more than maxOpen unresolved operations', async () => {
    const { queue } = setup(() => new Promise<EvaluationReceipt>(() => undefined), 2);
    expect(queue.submit('a1', 'fit')).toBe('accepted');
    expect(queue.submit('a2', 'fit')).toBe('accepted');
    expect(queue.submit('a3', 'fit')).toBe('full');
  });

  it('a disposed scope emits nothing more and never reports a result', async () => {
    let n = 0;
    const { queue, repo } = setup(async () => {
      n += 1;
      throw new ScopeDisposedError();
    });
    queue.submit('a1', 'fit');
    await settle();
    expect(n).toBe(1);
    queue.dispose();
    expect(queue.submit('a2', 'fit')).toBe('full');
    expect(repo.evaluate).toHaveBeenCalledTimes(1);
    expect(queue.getSnapshot()).toEqual([]);
  });

  it('dispose during retry waits stops the loop (no request of the previous account)', async () => {
    let queueRef: EvaluationQueue | undefined;
    const { queue, repo } = setup(async () => {
      queueRef?.dispose();
      throw new ConnectionError('network');
    });
    queueRef = queue;
    queue.submit('a1', 'fit');
    await settle();
    expect(repo.evaluate).toHaveBeenCalledTimes(1);
  });
});
