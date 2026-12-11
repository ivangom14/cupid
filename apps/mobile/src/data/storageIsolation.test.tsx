// Aislamiento del almacenamiento local: cuenta A ≠ cuenta B ≠ demo (perfil, borrador, roles,
// actividad, recomendaciones) y ninguna lectura sin ámbito.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { act, renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';

import { emptyFormValues, type MyProfileInput, type ProfileDraft } from '@/domain';
import type { StorageScope } from '@/domain/auth/types';
import { SessionProvider, useSession } from '@/session/SessionProvider';

import { DataSourceProvider, useRepositories } from './DataSourceProvider';
import { createMockRepositories } from './mock';
import { clearScope, DEMO_SCOPE, purgeLegacyUnscopedKeys, scopedKey } from './storageScope';

const A: StorageScope = { kind: 'account', accountId: 'acc-a' };
const B: StorageScope = { kind: 'account', accountId: 'acc-b' };

const input: MyProfileInput = {
  basics: {
    firstName: 'Ana',
    birthDate: '1995-06-15',
    city: 'Madrid',
    cityId: null,
    gender: 'woman',
  },
  about: {
    bio: 'Hola',
    occupation: null,
    interests: ['running', 'books', 'wine'],
    lifestyle: ['early_bird'],
    traits: ['calm'],
  },
  prompts: [{ questionId: 'sunday', answer: 'Paseo' }],
  photos: [],
};

const draft: ProfileDraft = {
  step: 'about',
  values: { ...emptyFormValues(), firstName: 'Borrador' },
  updatedAt: '2026-12-08T09:00:00.000Z',
};

const repos = (scope: StorageScope) => createMockRepositories({ latencyMs: 0, scope });

beforeEach(() => AsyncStorage.clear());

describe('storage scope isolation', () => {
  it('profile and draft saved in A are invisible to B and demo (and vice versa)', async () => {
    const a = repos(A);
    await a.me.saveProfile({ ...input, basics: { ...input.basics, firstName: 'Ana A' } });
    await a.me.saveDraft(draft);

    expect(await repos(B).me.getMyProfile()).toBeNull();
    expect(await repos(B).me.getDraft()).toBeNull();
    expect(await repos(DEMO_SCOPE).me.getMyProfile()).toBeNull();
    expect(await repos(DEMO_SCOPE).me.getDraft()).toBeNull();

    await repos(B).me.saveProfile({ ...input, basics: { ...input.basics, firstName: 'Bea B' } });
    await repos(DEMO_SCOPE).me.saveProfile({
      ...input,
      basics: { ...input.basics, firstName: 'Demo' },
    });
    expect((await repos(A).me.getMyProfile())?.basics.firstName).toBe('Ana A');
    expect((await repos(B).me.getMyProfile())?.basics.firstName).toBe('Bea B');
    expect((await repos(DEMO_SCOPE).me.getMyProfile())?.basics.firstName).toBe('Demo');
    expect((await repos(A).me.getDraft())?.values.firstName).toBe('Borrador');
  });

  it('recommendation decisions are scoped', async () => {
    const a = repos(A);
    const [first] = await a.recommendations.list();
    await a.recommendations.respond(first!.id, 'dismissed');
    expect((await repos(A).recommendations.list()).find((r) => r.id === first!.id)?.status).toBe(
      'dismissed',
    );
    expect((await repos(B).recommendations.list()).find((r) => r.id === first!.id)?.status).toBe(
      first!.status,
    );
  });

  it('every key written lives under cupii.scope.<id>. (nothing unscoped)', async () => {
    const a = repos(A);
    await a.me.saveProfile(input);
    await a.me.saveDraft(draft);
    const keys = await AsyncStorage.getAllKeys();
    expect(keys.length).toBeGreaterThan(0);
    for (const key of keys) expect(key.startsWith('cupii.scope.acc-a.')).toBe(true);
  });

  it('clearScope deletes only that scope; legacy unscoped keys are purged', async () => {
    await AsyncStorage.multiSet([
      [scopedKey(A, 'roles.v1'), '1'],
      [scopedKey(B, 'roles.v1'), '2'],
      [scopedKey(DEMO_SCOPE, 'roles.v1'), '3'],
      ['cupii.roles.v1', 'old'],
      ['other.key', 'keep'],
    ]);
    await clearScope(A);
    expect(await AsyncStorage.getItem(scopedKey(A, 'roles.v1'))).toBeNull();
    expect(await AsyncStorage.getItem(scopedKey(B, 'roles.v1'))).toBe('2');
    expect(await AsyncStorage.getItem(scopedKey(DEMO_SCOPE, 'roles.v1'))).toBe('3');
    await purgeLegacyUnscopedKeys();
    expect(await AsyncStorage.getItem('cupii.roles.v1')).toBeNull();
    expect(await AsyncStorage.getItem('other.key')).toBe('keep');
  });
});

describe('providers react to scope changes', () => {
  // Fase 4: una cuenta ya nunca usa el mock; este bloque prueba el aislamiento LOCAL (sesión y
  // datos del mock por ámbito), así que se inyecta un mock por ámbito.
  const mocks = new Map<string, ReturnType<typeof repos>>();
  const mockFor = (scope: StorageScope | null) => {
    if (!scope) return undefined;
    const id = scope.kind === 'demo' ? 'demo' : scope.accountId;
    if (!mocks.has(id)) mocks.set(id, repos(scope));
    return mocks.get(id);
  };
  const makeWrapper = (initial: StorageScope | null) => {
    let scope = initial;
    const wrapper = ({ children }: { children: ReactNode }) => (
      <DataSourceProvider scope={scope} repositories={mockFor(scope)}>
        <SessionProvider scope={scope}>{children}</SessionProvider>
      </DataSourceProvider>
    );
    return {
      wrapper,
      setScope: (next: StorageScope | null) => {
        scope = next;
      },
    };
  };

  it('roles and activity of A, B and demo never mix when the scope changes', async () => {
    const { wrapper, setScope } = makeWrapper(A);
    const hook = await renderHook(() => ({ s: useSession(), r: useRepositories() }), { wrapper });
    await waitFor(() => expect(hook.result.current.s.ready).toBe(true));
    await act(async () => {
      await hook.result.current.s.setMode('cupid');
      hook.result.current.s.recordVerdict('p1', 'fit');
      await hook.result.current.s.markOnboardingSeen();
      await hook.result.current.r.me.saveProfile(input);
    });
    expect(hook.result.current.s.roles).toEqual(['cupid']);

    setScope(B);
    await act(async () => hook.rerender({}));
    // Al cambiar el ámbito, jamás se ve lo de A (ni siquiera un instante).
    expect(hook.result.current.s.roles).toEqual([]);
    expect(hook.result.current.s.activity.evaluated).toBe(0);
    await waitFor(() => expect(hook.result.current.s.ready).toBe(true));
    expect(hook.result.current.s.roles).toEqual([]);
    expect(hook.result.current.s.onboardingSeen).toBe(false);
    expect(await hook.result.current.r.me.getMyProfile()).toBeNull();
    await act(async () => {
      await hook.result.current.s.setMode('both');
    });

    setScope(DEMO_SCOPE);
    await act(async () => hook.rerender({}));
    await waitFor(() => expect(hook.result.current.s.ready).toBe(true));
    expect(hook.result.current.s.roles).toEqual([]);
    expect(await hook.result.current.r.me.getMyProfile()).toBeNull();

    setScope(A);
    await act(async () => hook.rerender({}));
    await waitFor(() => expect(hook.result.current.s.ready).toBe(true));
    expect(hook.result.current.s.roles).toEqual(['cupid']);
    expect(hook.result.current.s.activity.fit).toBe(1);
    expect(hook.result.current.s.onboardingSeen).toBe(true);
    expect((await hook.result.current.r.me.getMyProfile())?.basics.firstName).toBe('Ana');
  });

  it('without scope nothing is loaded, shown or written', async () => {
    await AsyncStorage.setItem(scopedKey(A, 'roles.v1'), '["cupid"]');
    const { wrapper } = makeWrapper(null);
    const hook = await renderHook(() => ({ s: useSession(), r: useRepositories() }), { wrapper });
    await act(async () => {
      await hook.result.current.s.setMode('cupid');
      hook.result.current.s.recordVerdict('p', 'fit');
    });
    expect(hook.result.current.s.ready).toBe(false);
    expect(hook.result.current.s.roles).toEqual([]);
    expect(hook.result.current.s.activity.evaluated).toBe(0);
    await expect(hook.result.current.r.me.getMyProfile()).rejects.toThrow();
    expect(await AsyncStorage.getAllKeys()).toEqual([scopedKey(A, 'roles.v1')]);
  });

  it('resetDemo clears only the current scope', async () => {
    await AsyncStorage.setItem(scopedKey(B, 'roles.v1'), '["cupid"]');
    const { wrapper } = makeWrapper(DEMO_SCOPE);
    const hook = await renderHook(() => useSession(), { wrapper });
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    await act(async () => {
      await hook.result.current.setMode('both');
    });
    await act(() => hook.result.current.resetDemo());
    expect(await AsyncStorage.getItem(scopedKey(DEMO_SCOPE, 'roles.v1'))).toBeNull();
    expect(await AsyncStorage.getItem(scopedKey(B, 'roles.v1'))).toBe('["cupid"]');
  });
});
