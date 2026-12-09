import * as SecureStore from 'expo-secure-store';

import { createCookieTokenStore, createSecureTokenStore, createTokenStore } from './tokenStore';

jest.mock('expo-secure-store', () => ({
  AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY: 'AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY',
  getItemAsync: jest.fn(),
  setItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

const mocked = SecureStore as jest.Mocked<typeof SecureStore>;

describe('token store', () => {
  beforeEach(() => jest.clearAllMocks());

  it('native: stores the refresh token in SecureStore with device-only accessibility', async () => {
    const store = createSecureTokenStore();
    await store.setRefreshToken('r1');
    expect(mocked.setItemAsync).toHaveBeenCalledWith('cupii.auth.refresh.v1', 'r1', {
      keychainAccessible: 'AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY',
    });
    mocked.getItemAsync.mockResolvedValue('r1');
    expect(await store.getRefreshToken()).toBe('r1');
    await store.clear();
    expect(mocked.deleteItemAsync).toHaveBeenCalledWith('cupii.auth.refresh.v1');
  });

  it('native: a SecureStore failure reads as no token and clear never throws', async () => {
    mocked.getItemAsync.mockRejectedValue(new Error('keychain'));
    mocked.deleteItemAsync.mockRejectedValue(new Error('keychain'));
    const store = createSecureTokenStore();
    expect(await store.getRefreshToken()).toBeNull();
    await expect(store.clear()).resolves.toBeUndefined();
  });

  it('web: persists nothing (the cookie is managed by the browser)', async () => {
    const store = createCookieTokenStore();
    await store.setRefreshToken('r1');
    expect(await store.getRefreshToken()).toBeNull();
    expect(store.usesCookie).toBe(true);
    expect(mocked.setItemAsync).not.toHaveBeenCalled();
    expect(createTokenStore('web').usesCookie).toBe(true);
    expect(createTokenStore('ios').usesCookie).toBe(false);
  });
});
