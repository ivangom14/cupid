import AsyncStorage from '@react-native-async-storage/async-storage';

import type { StorageScope } from '@/domain/auth/types';
import { emptyFormValues } from '@/domain/profile';

import { clearLocalProfileData, readLocalProfileData } from './localImport';
import {
  MY_PROFILE_STORAGE_KEY,
  PROFILE_DRAFT_STORAGE_KEY,
  createMockMyProfileRepository,
} from './mock';
import { scopedKey } from './storageScope';

const A: StorageScope = { kind: 'account', accountId: 'acc-a' };
const B: StorageScope = { kind: 'account', accountId: 'acc-b' };

const local = (scope: StorageScope) =>
  createMockMyProfileRepository({ scope, delay: () => Promise.resolve(), persist: true });

beforeEach(() => AsyncStorage.clear());

describe('local data import (phase 4)', () => {
  it('reads the local draft/profile of the account, without photos, and flags that it had photos', async () => {
    const repo = local(A);
    const [sample] = await repo.listSamplePhotos();
    await repo.saveProfile({
      basics: {
        firstName: 'Ana',
        birthDate: '1995-06-15',
        city: 'Madrid',
        cityId: null,
        gender: 'woman',
      },
      about: { bio: 'Hola', occupation: null, interests: [], lifestyle: [], traits: [] },
      prompts: [],
      photos: sample ? [sample] : [],
    });
    const data = await readLocalProfileData(A);
    expect(data?.values.firstName).toBe('Ana');
    expect(data?.values.photos).toEqual([]);
    expect(data?.hadPhotos).toBe(true);
  });

  it('prefers the draft and never reads another scope or the demo', async () => {
    await local(A).saveDraft({
      step: 'about',
      updatedAt: 'x',
      values: { ...emptyFormValues(), firstName: 'Borrador' },
    });
    expect((await readLocalProfileData(A))?.step).toBe('about');
    expect(await readLocalProfileData(B)).toBeNull();
    expect(await readLocalProfileData({ kind: 'demo' })).toBeNull();
  });

  it('clearing removes only that account keys (v2 and legacy)', async () => {
    await AsyncStorage.multiSet([
      [scopedKey(A, MY_PROFILE_STORAGE_KEY), '{}'],
      [scopedKey(A, PROFILE_DRAFT_STORAGE_KEY), '{}'],
      [scopedKey(B, MY_PROFILE_STORAGE_KEY), '{}'],
      [scopedKey(A, 'roles.v1'), '[]'],
    ]);
    await clearLocalProfileData(A);
    expect(await AsyncStorage.getAllKeys()).toEqual(
      expect.arrayContaining([scopedKey(B, MY_PROFILE_STORAGE_KEY), scopedKey(A, 'roles.v1')]),
    );
    expect(await AsyncStorage.getItem(scopedKey(A, MY_PROFILE_STORAGE_KEY))).toBeNull();
    expect(await AsyncStorage.getItem(scopedKey(A, PROFILE_DRAFT_STORAGE_KEY))).toBeNull();
  });
});
