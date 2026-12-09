import AsyncStorage from '@react-native-async-storage/async-storage';
import { DEMO_SCOPE, demoKey } from '@/data/storageScope';
import { act, renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';

import { DataSourceProvider } from '@/data/DataSourceProvider';
import { createMockRepositories } from '@/data/mock';
import type { Repositories } from '@/data/repositories';

import {
  ACTIVITY_STORAGE_KEY,
  ONBOARDING_STORAGE_KEY,
  ROLES_STORAGE_KEY,
  SessionProvider,
  useSession,
} from './SessionProvider';

async function setup(
  repositories: Repositories = createMockRepositories({ latencyMs: 0, persist: false }),
) {
  const wrapper = ({ children }: { children: ReactNode }) => (
    <DataSourceProvider repositories={repositories} scope={DEMO_SCOPE}>
      <SessionProvider scope={DEMO_SCOPE}>{children}</SessionProvider>
    </DataSourceProvider>
  );
  return await renderHook(() => useSession(), { wrapper });
}

async function ready(hook: Awaited<ReturnType<typeof setup>>) {
  await waitFor(() => expect(hook.result.current.ready).toBe(true));
}

beforeEach(async () => {
  await AsyncStorage.clear();
});

describe('SessionProvider', () => {
  it('starts empty once persisted keys are read', async () => {
    const hook = await setup();
    await ready(hook);
    expect(hook.result.current.roles).toEqual([]);
    expect(hook.result.current.onboardingSeen).toBe(false);
    expect(hook.result.current.activity).toEqual({ evaluated: 0, fit: 0, noFit: 0 });
  });

  it('counts a pair once even if its verdict is recorded twice or replaced', async () => {
    const hook = await setup();
    await ready(hook);
    await act(() => {
      hook.result.current.recordVerdict('pair-1', 'fit');
      hook.result.current.recordVerdict('pair-1', 'fit');
    });
    expect(hook.result.current.activity).toMatchObject({ evaluated: 1, fit: 1 });
    await act(() => hook.result.current.recordVerdict('pair-1', 'no_fit'));
    expect(hook.result.current.activity).toMatchObject({ evaluated: 1, fit: 0, noFit: 1 });
    expect(hook.result.current.evaluationsThisSession).toBe(1);
  });

  it('keeps verdicts final: no retract API and persisted across reloads', async () => {
    const hook = await setup();
    await ready(hook);
    await act(() => {
      hook.result.current.recordVerdict('a', 'no_fit');
      hook.result.current.recordVerdict('b', 'fit');
    });
    expect(hook.result.current.activity).toEqual({ evaluated: 2, fit: 1, noFit: 1 });
    expect(hook.result.current.verdicts).toEqual({ a: 'no_fit', b: 'fit' });
    expect('retractVerdict' in hook.result.current).toBe(false);
    expect(await AsyncStorage.getItem(demoKey(ACTIVITY_STORAGE_KEY))).toContain('"b":"fit"');
  });

  it('ignores legacy «unsure» verdicts and skip counters without turning them into votes', async () => {
    await AsyncStorage.setItem(
      demoKey(ACTIVITY_STORAGE_KEY),
      JSON.stringify({ verdicts: { a: 'fit', b: 'unsure', c: 'no_fit' }, skipped: 4 }),
    );
    const hook = await setup();
    await ready(hook);
    expect(hook.result.current.activity).toEqual({ evaluated: 2, fit: 1, noFit: 1 });
    expect(hook.result.current.verdicts).toEqual({ a: 'fit', c: 'no_fit' });
  });

  it('persists activity, roles and onboarding across remounts', async () => {
    const first = await setup();
    await ready(first);
    await act(async () => {
      first.result.current.recordVerdict('pair-2', 'no_fit');
      await first.result.current.setRoles(['candidate', 'cupid']);
      await first.result.current.markOnboardingSeen();
    });
    await first.unmount();

    const second = await setup();
    await ready(second);
    expect(second.result.current.activity).toEqual({ evaluated: 1, fit: 0, noFit: 1 });
    expect(second.result.current.roles).toEqual(['cupid', 'candidate']);
    expect(second.result.current.mode).toBe('both');
    expect(second.result.current.onboardingSeen).toBe(true);
  });

  it('ignores an empty role list and keeps setMode working', async () => {
    const hook = await setup();
    await ready(hook);
    await act(() => hook.result.current.setMode('cupid'));
    await act(() => hook.result.current.setRoles([]));
    expect(hook.result.current.roles).toEqual(['cupid']);
    await act(() => hook.result.current.setRoles(['candidate']));
    expect(hook.result.current.roles).toEqual(['candidate']);
  });

  it('tolerates corrupted persisted data', async () => {
    await AsyncStorage.setItem(demoKey(ACTIVITY_STORAGE_KEY), '{oops');
    await AsyncStorage.setItem(demoKey(ROLES_STORAGE_KEY), 'nope');
    const hook = await setup();
    await ready(hook);
    expect(hook.result.current.activity.evaluated).toBe(0);
    expect(hook.result.current.roles).toEqual([]);
  });

  it('resetDemo clears roles, activity, onboarding and the repositories demo state', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    const reset = jest.spyOn(repositories.demo!, 'reset');
    const hook = await setup(repositories);
    await ready(hook);
    await act(async () => {
      hook.result.current.recordVerdict('x', 'fit');
      await hook.result.current.setMode('both');
      await hook.result.current.markOnboardingSeen();
    });
    await act(() => hook.result.current.resetDemo());
    expect(hook.result.current.roles).toEqual([]);
    expect(hook.result.current.onboardingSeen).toBe(false);
    expect(hook.result.current.activity.evaluated).toBe(0);
    expect(reset).toHaveBeenCalledTimes(1);
    for (const key of [ROLES_STORAGE_KEY, ACTIVITY_STORAGE_KEY, ONBOARDING_STORAGE_KEY]) {
      expect(await AsyncStorage.getItem(demoKey(key))).toBeNull();
    }
  });
});
