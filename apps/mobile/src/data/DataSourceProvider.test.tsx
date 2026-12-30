import { act, renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';

import type { StorageScope } from '@/domain/auth/types';
import { ScopeDisposedError } from '@/domain/profile';
import { AuthContext } from '@/session/authContext';
import { authValue } from '@/features/auth/testSupport';
import { createFakeApi, emptyProfile } from '@/test/fakeApi';

import { DataSourceProvider, useRepositories } from './DataSourceProvider';

const A: StorageScope = { kind: 'account', accountId: 'acc-a' };
const B: StorageScope = { kind: 'account', accountId: 'acc-b' };

function setup(initial: StorageScope | null, withTransport = true) {
  const apis = { a: createFakeApi(), b: createFakeApi() };
  let scope = initial;
  const transports = new Map<string, ReturnType<typeof createFakeApi>>();
  const transportFor = (s: StorageScope | null) => {
    if (!withTransport || s?.kind !== 'account') return undefined;
    const api = s.accountId === 'acc-a' ? apis.a : apis.b;
    transports.set(s.accountId, api);
    return api.transport;
  };
  const wrapper = ({ children }: { children: ReactNode }) => (
    <AuthContext.Provider value={authValue({ scope, transport: transportFor(scope) })}>
      <DataSourceProvider scope={scope}>{children}</DataSourceProvider>
    </AuthContext.Provider>
  );
  return { apis, wrapper, setScope: (s: StorageScope | null) => (scope = s) };
}

describe('DataSourceProvider by scope (phase 4)', () => {
  it('without a session the repositories are inert; an account uses the API and never the mock', async () => {
    const { wrapper, setScope } = setup(null);
    const hook = await renderHook(() => useRepositories(), { wrapper });
    await expect(hook.result.current.me.getMyProfile()).rejects.toThrow('No active storage scope');
    setScope(A);
    await act(async () => hook.rerender({}));
    expect(hook.result.current.me.source).toBe('api');
    expect(await hook.result.current.recommendations.list()).toEqual([]);
    expect(await hook.result.current.cupid.getPairs()).toEqual({ items: [], nextCursor: null });
  });

  it('an account without transport gets inert repositories, not the mock', async () => {
    const { wrapper } = setup(A, false);
    const hook = await renderHook(() => useRepositories(), { wrapper });
    await expect(hook.result.current.me.getMyProfile()).rejects.toThrow('No active storage scope');
    await expect(hook.result.current.recommendations.list()).rejects.toThrow();
  });

  it('API failure never falls back to the mock', async () => {
    const { wrapper, apis } = setup(A);
    apis.a.failNext('GET /me/profile', new Error('boom'));
    const hook = await renderHook(() => useRepositories(), { wrapper });
    await expect(hook.result.current.me.getMyProfile()).rejects.toThrow('boom');
  });

  it('switching account cancels the old source: a late answer from A never reaches B', async () => {
    const { wrapper, apis, setScope } = setup(A);
    apis.a.profile = emptyProfile({ profileStatus: 'incomplete' });
    const gate = apis.a.hold('GET /me/profile');
    const hook = await renderHook(() => useRepositories(), { wrapper });
    const oldRepos = hook.result.current;
    const late = oldRepos.me.getMyProfile();
    setScope(B);
    await act(async () => hook.rerender({}));
    gate.release();
    await expect(late).rejects.toBeInstanceOf(ScopeDisposedError);
    // La cuenta B tiene su propia fuente, sin nada de A.
    expect(hook.result.current).not.toBe(oldRepos);
    await waitFor(async () => expect(await hook.result.current.me.getMyProfile()).toBeNull());
    expect(apis.b.calls.some((c) => c.path === '/me/profile')).toBe(true);
  });

  it('signing out (no scope) disposes the account source and falls back to inert repositories', async () => {
    const { wrapper, apis, setScope } = setup(A);
    const gate = apis.a.hold('GET /me/profile');
    const hook = await renderHook(() => useRepositories(), { wrapper });
    const late = hook.result.current.me.getMyProfile();
    setScope(null);
    await act(async () => hook.rerender({}));
    gate.release();
    await expect(late).rejects.toBeInstanceOf(ScopeDisposedError);
    await expect(hook.result.current.me.getMyProfile()).rejects.toThrow('No active storage scope');
  });
});
