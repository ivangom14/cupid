import type { MyProfile, MyPhoto } from '@/domain/profile';

import { URL_REFRESH_MARGIN_MS, nextUrlRefreshMs } from './sync';

const photo = (expires?: string): MyPhoto => ({
  id: 'p',
  ref: expires
    ? { kind: 'remote', url: 'u', urlsExpireAt: expires }
    : { kind: 'device', uri: 'file:///a.jpg' },
  source: { uri: 'u' },
  width: 1,
  height: 1,
  mimeType: 'image/webp',
  byteSize: null,
  processingStatus: 'ready',
  moderationStatus: 'not_reviewed',
});
const profile = (photos: MyPhoto[]) => ({ photos }) as unknown as MyProfile;
const NOW = Date.parse('2026-12-10T10:00:00Z');

describe('nextUrlRefreshMs', () => {
  it('is false without server photos or profile', () => {
    expect(nextUrlRefreshMs(null, NOW)).toBe(false);
    expect(nextUrlRefreshMs(profile([]), NOW)).toBe(false);
    expect(nextUrlRefreshMs(profile([photo()]), NOW)).toBe(false);
  });

  it('refreshes a margin before the earliest expiry', () => {
    const early = new Date(NOW + 60 * 60_000).toISOString();
    const late = new Date(NOW + 5 * 60 * 60_000).toISOString();
    expect(nextUrlRefreshMs(profile([photo(late), photo(early)]), NOW)).toBe(
      60 * 60_000 - URL_REFRESH_MARGIN_MS,
    );
  });

  it('never loops faster than every 30 s when already (almost) expired', () => {
    expect(nextUrlRefreshMs(profile([photo(new Date(NOW - 1000).toISOString())]), NOW)).toBe(
      30_000,
    );
  });
});
