import { createApiConnectionsRepository } from '@/data/api/apiConnectionsRepository';
import { AuthError } from '@/domain/auth/types';
import { ConnectionError, ScopeDisposedError } from '@/domain/profile';
import { apiError, createFakeApi } from '@/test/fakeApi';
import { fakeRec, installFakeConnections } from '@/test/fakeConnections';

import { DecisionRunner } from './decisionQueue';

const noSleep = () => Promise.resolve();
function make(delays: readonly number[] = [0, 0, 0]) {
  const api = createFakeApi();
  const server = installFakeConnections(api, {
    recs: [fakeRec('r1', 'Lucía'), fakeRec('r2', 'Marta')],
  });
  const repo = createApiConnectionsRepository(api.transport);
  const runner = new DecisionRunner(repo, { delays, sleep: noSleep });
  return { api, server, repo, runner };
}
const decisionCalls = (api: ReturnType<typeof createFakeApi>) =>
  api.calls.filter((c) => c.path === '/recommendations/r1/decision');
const network = () => new AuthError({ kind: 'network' });

describe('DecisionRunner', () => {
  it('sends one operationId per action and returns the receipt', async () => {
    const { runner, api } = make();
    const receipt = await runner.decide('r1', 'interested');
    expect(receipt).toMatchObject({ state: 'interested', matchId: null });
    const body = decisionCalls(api)[0]!.body as { operationId: string };
    expect(body.operationId).toMatch(/[0-9a-f-]{36}/);
  });

  it('a double tap shares the in-flight request (a single call)', async () => {
    const { runner, api } = make();
    const gate = api.hold('POST /recommendations/r1/decision');
    const a = runner.decide('r1', 'interested');
    const b = runner.decide('r1', 'interested');
    gate.release();
    const [ra, rb] = await Promise.all([a, b]);
    expect(ra.operationId).toBe(rb.operationId);
    expect(decisionCalls(api)).toHaveLength(1);
  });

  it('retries only network/5xx errors, repeating the same operationId', async () => {
    const { runner, api, server } = make();
    api.failNext('POST /recommendations/r1/decision', network());
    api.failNext('POST /recommendations/r1/decision', apiError(500, 'unknown'));
    const receipt = await runner.decide('r1', 'declined');
    expect(receipt.state).toBe('declined');
    const ids = decisionCalls(api).map((c) => (c.body as { operationId: string }).operationId);
    expect(ids).toHaveLength(3);
    expect(new Set(ids).size).toBe(1);
    expect(server.decisionCalls).toBe(1);
  });

  it('after a lost response it asks for the operation instead of re-sending', async () => {
    const { runner, api, server } = make();
    // El servidor registra la decisión pero la respuesta se pierde.
    const original = api.extra!;
    let lost = false;
    api.extra = (method, path, body) => {
      const out = original(method, path, body);
      if (!lost && path === '/recommendations/r1/decision') {
        lost = true;
        throw network();
      }
      return out;
    };
    const receipt = await runner.decide('r1', 'interested');
    expect(receipt).toMatchObject({ state: 'interested', replayed: true });
    expect(decisionCalls(api)).toHaveLength(1);
    expect(api.calls.some((c) => c.path.startsWith('/connections/operations/'))).toBe(true);
    expect(server.decisionCalls).toBe(1);
  });

  it('does not retry a definitive rejection and uses a new operationId next time', async () => {
    const { runner, api } = make();
    await runner.decide('r1', 'interested');
    await expect(runner.decide('r1', 'declined')).rejects.toMatchObject({
      code: 'decision_conflict',
    });
    expect(decisionCalls(api)).toHaveLength(2);
    await expect(runner.decide('r1', 'declined')).rejects.toMatchObject({
      code: 'decision_conflict',
    });
    const ids = decisionCalls(api).map((c) => (c.body as { operationId: string }).operationId);
    expect(new Set(ids).size).toBe(3);
  });

  it('keeps the operationId after an exhausted network failure so repeating is safe', async () => {
    const { runner, api } = make([0]);
    for (let i = 0; i < 2; i += 1) api.failNext('POST /recommendations/r1/decision', network());
    await expect(runner.decide('r1', 'declined')).rejects.toBeInstanceOf(ConnectionError);
    const firstIds = decisionCalls(api).map((c) => (c.body as { operationId: string }).operationId);
    const receipt = await runner.decide('r1', 'declined');
    expect(receipt.state).toBe('declined');
    const last = decisionCalls(api).at(-1)!.body as { operationId: string };
    expect(last.operationId).toBe(firstIds[0]);
  });

  it('reverts and ends connections through their own operations', async () => {
    const { runner, server } = make();
    await runner.decide('r1', 'declined');
    expect((await runner.revert('r1', 'undo')).state).toBe('pending');
    server.matches.push({ id: 'm1', name: 'Lucía', status: 'active', celebrate: false });
    expect((await runner.end('m1')).matchStatus).toBe('ended');
  });

  it('after dispose nothing is sent', async () => {
    const { runner, api } = make();
    runner.dispose();
    await expect(runner.decide('r1', 'interested')).rejects.toBeInstanceOf(ScopeDisposedError);
    expect(api.calls).toHaveLength(0);
  });

  it('stops retrying when the scope is disposed mid-flight', async () => {
    const { runner, repo, api } = make();
    api.failNext('POST /recommendations/r1/decision', network());
    const pending = runner.decide('r1', 'interested');
    repo.dispose();
    await expect(pending).rejects.toBeInstanceOf(ScopeDisposedError);
    expect(decisionCalls(api)).toHaveLength(1);
  });
});
