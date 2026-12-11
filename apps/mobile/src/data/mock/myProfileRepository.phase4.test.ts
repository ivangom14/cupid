import { PhotoOperationError, type PhotoUploadInput } from '@/domain/profile';

import { createMockMyProfileRepository } from './myProfileRepository';
import { MOCK_LOCALITIES, searchMockLocalities } from './localities';

const repo = () =>
  createMockMyProfileRepository({ delay: () => Promise.resolve(), persist: false });

const up = (n: number, over: Partial<PhotoUploadInput> = {}): PhotoUploadInput => ({
  clientUploadId: `id-${n}`,
  uri: `file:///${n}.jpg`,
  mimeType: 'image/jpeg',
  byteSize: 1000,
  width: 800,
  height: 1000,
  crop: null,
  replacesPhotoId: null,
  ...over,
});

describe('mock repository (demo) — phase 4 operations', () => {
  it('declares its source', () => {
    expect(repo().source).toBe('mock');
  });

  it('searches the small local list by accent-insensitive prefix, min 2 chars', async () => {
    const r = repo();
    expect(await r.searchLocalities('M')).toEqual([]);
    expect((await r.searchLocalities('mad')).map((l) => l.id)).toEqual(['28079']);
    expect((await r.searchLocalities('malaga')).map((l) => l.name)).toEqual(['Málaga']);
    expect(searchMockLocalities('zz')).toEqual([]);
  });

  it('local list uses real 5-digit INE codes for the big cities', () => {
    const byName = Object.fromEntries(MOCK_LOCALITIES.map((l) => [l.name, l.id]));
    expect(byName).toMatchObject({
      Madrid: '28079',
      Barcelona: '08019',
      Valencia: '46250',
      Sevilla: '41091',
      Zaragoza: '50297',
      Málaga: '29067',
      Bilbao: '48020',
    });
    expect(MOCK_LOCALITIES.length).toBeGreaterThanOrEqual(40);
    expect(MOCK_LOCALITIES.every((l) => /^[0-9]{5}$/.test(l.id))).toBe(true);
  });

  it('upload creates a ready device photo locally; replace keeps the position; delete and reorder work', async () => {
    const r = repo();
    const a = await r.uploadPhoto(up(1));
    const b = await r.uploadPhoto(up(2, { crop: { x: 0, y: 0, width: 0.8, height: 1 } }));
    expect(a.ref.kind).toBe('device');
    expect(b.processingStatus).toBe('ready');
    expect(b.crop).toEqual({ x: 0, y: 0, width: 0.8, height: 1 });
    const c = await r.uploadPhoto(up(3, { replacesPhotoId: a.id }));
    expect((await r.listPhotos()).map((p) => p.id)).toEqual([c.id, b.id]);
    expect((await r.reorderPhotos([b.id, c.id])).map((p) => p.id)).toEqual([b.id, c.id]);
    const cropped = await r.updatePhotoCrop(b.id, { x: 0.1, y: 0, width: 0.8, height: 1 });
    expect(cropped.crop?.x).toBe(0.1);
    await r.deletePhoto(c.id);
    expect((await r.listPhotos()).map((p) => p.id)).toEqual([b.id]);
  });

  it('enforces the limit and unknown ids', async () => {
    const r = repo();
    for (let i = 0; i < 6; i += 1) await r.uploadPhoto(up(i));
    await expect(r.uploadPhoto(up(9))).rejects.toMatchObject({ code: 'photo_limit_reached' });
    await expect(r.deletePhoto('nope')).rejects.toBeInstanceOf(PhotoOperationError);
    await expect(r.reorderPhotos(['x'])).rejects.toBeInstanceOf(PhotoOperationError);
  });

  it('stores and returns cityId with the profile', async () => {
    const r = repo();
    const saved = await r.saveProfile({
      basics: {
        firstName: 'Ana',
        birthDate: '1995-06-15',
        city: 'Madrid',
        cityId: '28079',
        gender: null,
      },
      about: { bio: '', occupation: null, interests: [], lifestyle: [], traits: [] },
      prompts: [],
      photos: [],
    });
    expect(saved.basics.cityId).toBe('28079');
    expect((await r.getMyProfile())?.basics.cityId).toBe('28079');
  });
});
