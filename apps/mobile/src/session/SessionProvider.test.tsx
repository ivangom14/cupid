import AsyncStorage from '@react-native-async-storage/async-storage';
import { act, renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';

import { DataSourceProvider } from '@/data/DataSourceProvider';
import { createMockRepositories } from '@/data/mock';
import { fixtureKey, FIXTURE_SCOPE } from '@/data/mock/scope';
import type { Repositories } from '@/data/repositories';

import { ROLES_STORAGE_KEY, SessionProvider, useSession } from './SessionProvider';

async function setup(
  repositories: Repositories = createMockRepositories({ latencyMs: 0, persist: false }),
) {
  const wrapper = ({ children }: { children: ReactNode }) => (
    <DataSourceProvider repositories={repositories} scope={FIXTURE_SCOPE}>
      <SessionProvider scope={FIXTURE_SCOPE}>{children}</SessionProvider>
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
  });

  it('has no local vote ledger nor demo reset (Fase 14): votes live only in the server', async () => {
    const hook = await setup();
    await ready(hook);
    for (const gone of ['activity', 'verdicts', 'recordVerdict', 'resetDemo', 'retractVerdict']) {
      expect(gone in hook.result.current).toBe(false);
    }
  });

  it('removes the legacy local vote ledger of the retired demo when the scope loads', async () => {
    await AsyncStorage.setItem(
      fixtureKey('activity.v1'),
      JSON.stringify({ verdicts: { a: 'fit' } }),
    );
    const hook = await setup();
    await ready(hook);
    await waitFor(async () =>
      expect(await AsyncStorage.getItem(fixtureKey('activity.v1'))).toBeNull(),
    );
  });

  it('persists roles and onboarding across remounts', async () => {
    const first = await setup();
    await ready(first);
    await act(async () => {
      await first.result.current.setRoles(['candidate', 'cupid']);
      await first.result.current.markOnboardingSeen();
    });
    await first.unmount();

    const second = await setup();
    await ready(second);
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
    await AsyncStorage.setItem(fixtureKey(ROLES_STORAGE_KEY), 'nope');
    const hook = await setup();
    await ready(hook);
    expect(hook.result.current.roles).toEqual([]);
  });
});
