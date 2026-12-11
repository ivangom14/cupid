// Roles en cuentas (Fase 4): el servidor es la fuente de verdad, con estado de carga y de error.
import AsyncStorage from '@react-native-async-storage/async-storage';
import { act, renderHook, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';

import { createApiRepositories } from '@/data/api';
import { DataSourceProvider } from '@/data/DataSourceProvider';
import { scopedKey } from '@/data/storageScope';
import type { StorageScope } from '@/domain/auth/types';
import { ConsentRequiredError } from '@/domain/profile';
import { apiError, createFakeApi } from '@/test/fakeApi';

import { ROLES_STORAGE_KEY, SessionProvider, useSession } from './SessionProvider';

const A: StorageScope = { kind: 'account', accountId: 'acc-a' };

function setup() {
  const api = createFakeApi();
  const repositories = createApiRepositories(api.transport);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <DataSourceProvider repositories={repositories} scope={A}>
      <SessionProvider scope={A}>{children}</SessionProvider>
    </DataSourceProvider>
  );
  return { api, wrapper };
}

beforeEach(() => AsyncStorage.clear());

describe('SessionProvider with server roles', () => {
  it('is not ready until the server roles arrive, then uses them (ignores local roles)', async () => {
    await AsyncStorage.setItem(scopedKey(A, ROLES_STORAGE_KEY), '["candidate"]');
    const { api, wrapper } = setup();
    api.profile = { ...api.profile, roles: { cupid: true, seeking: false } };
    const gate = api.hold('GET /me/profile');
    const hook = await renderHook(() => useSession(), { wrapper });
    expect(hook.result.current.ready).toBe(false);
    expect(hook.result.current.roles).toEqual([]);
    await act(async () => gate.release());
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    expect(hook.result.current.roles).toEqual(['cupid']);
    expect(hook.result.current.rolesError).toBe(false);
  });

  it('a failure shows rolesError (no infinite load) and reloadRoles retries', async () => {
    const { api, wrapper } = setup();
    api.failNext('GET /me/profile', apiError(503, 'unavailable'));
    const hook = await renderHook(() => useSession(), { wrapper });
    await waitFor(() => expect(hook.result.current.rolesError).toBe(true));
    expect(hook.result.current.ready).toBe(false);
    await act(async () => hook.result.current.reloadRoles());
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    expect(hook.result.current.rolesError).toBe(false);
    expect(hook.result.current.roles).toEqual(['cupid']);
  });

  it('does not ask for the roles while the account has pending requirements (no sticky error)', async () => {
    const api = createFakeApi();
    const repositories = createApiRepositories(api.transport);
    let accountReady = false;
    const wrapper = ({ children }: { children: ReactNode }) => (
      <DataSourceProvider repositories={repositories} scope={A}>
        <SessionProvider scope={A} accountReady={accountReady}>
          {children}
        </SessionProvider>
      </DataSourceProvider>
    );
    // Con requisitos pendientes la API respondería 403: no debe llegar a pedirse.
    const hook = await renderHook(() => useSession(), { wrapper });
    await act(async () => undefined);
    expect(api.calls.filter((c) => c.path === '/me/profile')).toHaveLength(0);
    expect(hook.result.current.ready).toBe(false);
    expect(hook.result.current.rolesError).toBe(false);
    // Se completa la fecha de nacimiento: ahora sí se leen los roles.
    accountReady = true;
    await hook.rerender({});
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    expect(hook.result.current.rolesError).toBe(false);
  });

  it('setRoles changes only what the server confirms and never writes roles locally', async () => {
    const { api, wrapper } = setup();
    const hook = await renderHook(() => useSession(), { wrapper });
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    await act(async () => hook.result.current.setRoles(['cupid', 'candidate']));
    expect(hook.result.current.roles).toEqual(['cupid', 'candidate']);
    expect(api.profile.roles).toEqual({ cupid: true, seeking: true });
    expect(await AsyncStorage.getItem(scopedKey(A, ROLES_STORAGE_KEY))).toBeNull();
  });

  it('consent_required reaches the caller and the roles stay as they were', async () => {
    const { api, wrapper } = setup();
    const hook = await renderHook(() => useSession(), { wrapper });
    await waitFor(() => expect(hook.result.current.ready).toBe(true));
    api.failNext('PUT /me/roles', apiError(403, 'consent_required'));
    await act(async () => {
      await expect(hook.result.current.setRoles(['cupid', 'candidate'])).rejects.toBeInstanceOf(
        ConsentRequiredError,
      );
    });
    expect(hook.result.current.roles).toEqual(['cupid']);
  });
});
