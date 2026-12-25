import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { Image, StyleSheet } from 'react-native';

import type { PublicProfile } from '@/domain';
import { defaultCrop } from '@/domain/profile';

import { mediaCount, PHOTO_RETRY_MS, prefetchPhoto, ProfilePhoto } from './ProfilePhoto';

const spec = {
  seed: 1,
  skin: 1,
  hair: 'bob',
  hairColor: 1,
  outfit: 0,
  accessory: 'none',
  backdrop: 0,
} as const;

const base: PublicProfile = {
  id: 'p',
  displayName: 'Nora',
  age: 31,
  city: 'Bilbao',
  tagline: 't',
  bio: 'b',
  interests: [],
  lifestyle: [],
  goals: [],
  prompts: [],
  photos: [],
  portraits: [spec, { ...spec, seed: 2 }],
  avatarSeed: 1,
  isSynthetic: true,
};

describe('ProfilePhoto', () => {
  it('falls back to the illustrated portrait when there are no photos', async () => {
    await render(<ProfilePhoto profile={base} />);
    expect(screen.getByLabelText('Retrato ilustrado ficticio de Nora')).toBeTruthy();
    expect(mediaCount(base)).toBe(2);
  });

  it('shows the photo and falls back to the portrait if it fails to load', async () => {
    const profile: PublicProfile = {
      ...base,
      photos: [
        { id: 'f1', source: { uri: 'https://example.invalid/f1.jpg' }, alt: 'en un mirador' },
      ],
    };
    expect(mediaCount(profile)).toBe(1);
    await render(<ProfilePhoto profile={profile} />);
    const img = screen.getByLabelText('Foto 1 de Nora: en un mirador');
    await fireEvent(img, 'error');
    expect(screen.getByLabelText('Retrato ilustrado ficticio de Nora')).toBeTruthy();
  });

  const remote = (uri: string, thumb?: string): PublicProfile => ({
    ...base,
    photos: [
      {
        id: 'f1',
        source: { uri },
        ...(thumb ? { thumbSource: { uri: thumb } } : {}),
        alt: 'mirador',
      },
    ],
  });
  const image = () => screen.queryByLabelText('Foto 1 de Nora: mirador');

  it('tries again when the URL of a failed photo changes (same photo id)', async () => {
    const view = await render(<ProfilePhoto profile={remote('https://x.invalid/a?s=1')} />);
    await fireEvent(image()!, 'error');
    expect(image()).toBeNull();
    await view.rerender(<ProfilePhoto profile={remote('https://x.invalid/a?s=2')} />);
    expect(image()!.props.source).toEqual({ uri: 'https://x.invalid/a?s=2' });
  });

  it('retries the same URL once and then keeps the illustrated portrait', async () => {
    jest.useFakeTimers();
    try {
      await render(<ProfilePhoto profile={remote('https://x.invalid/a')} />);
      await fireEvent(image()!, 'error');
      expect(image()).toBeNull();
      await act(async () => jest.advanceTimersByTime(PHOTO_RETRY_MS));
      expect(image()).toBeTruthy();
      await fireEvent(image()!, 'error');
      await act(async () => jest.advanceTimersByTime(PHOTO_RETRY_MS * 3));
      expect(image()).toBeNull();
    } finally {
      jest.useRealTimers();
    }
  });

  it('uses the thumbnail only for head-cropped avatars', async () => {
    const profile = remote('https://x.invalid/full', 'https://x.invalid/thumb');
    const view = await render(<ProfilePhoto profile={profile} crop="head" />);
    expect(image()!.props.source).toEqual({ uri: 'https://x.invalid/thumb' });
    await view.rerender(<ProfilePhoto profile={profile} />);
    expect(image()!.props.source).toEqual({ uri: 'https://x.invalid/full' });
  });

  it('applies a uniform focus crop after measuring the container', async () => {
    const profile: PublicProfile = {
      ...base,
      photos: [
        {
          id: 'f2',
          source: 1,
          alt: 'retrato',
          width: 960,
          height: 1280,
          focus: { x: 0.5, y: 0.3 },
        },
      ],
    };
    await render(<ProfilePhoto profile={profile} testID="pp" />);
    await fireEvent(screen.getByTestId('pp'), 'layout', {
      nativeEvent: { layout: { x: 0, y: 0, width: 400, height: 200 } },
    });
    const style = StyleSheet.flatten(screen.getByLabelText('Foto 1 de Nora: retrato').props.style);
    expect(style.width).toBeCloseTo(400, 3);
    expect(style.height).toBeCloseTo(400 * (1280 / 960), 3);
    expect(style.top).toBeLessThan(0);
  });

  describe.each([
    ['vertical', 800, 1600],
    ['horizontal', 2000, 1000],
    ['cuadrada', 1000, 1000],
  ])('with a saved crop (%s photo)', (_name, w, h) => {
    const max = defaultCrop(w, h, { x: 0.3, y: 0.4 });
    const half = {
      x: max.x + max.width / 4,
      y: max.y + max.height / 4,
      width: max.width / 2,
      height: max.height / 2,
    };
    const profile: PublicProfile = {
      ...base,
      photos: [{ id: 'c', source: 1, alt: 'c', width: w, height: h, crop: half }],
    };
    const measure = async (width: number, height: number, mode?: 'head') => {
      await render(<ProfilePhoto profile={profile} crop={mode} testID="pp" />);
      await fireEvent(screen.getByTestId('pp'), 'layout', {
        nativeEvent: { layout: { x: 0, y: 0, width, height } },
      });
      return StyleSheet.flatten(screen.getByLabelText('Foto 1 de Nora: c').props.style);
    };

    it('shows exactly the saved rectangle in a 4:5 box', async () => {
      const s = await measure(200, 250);
      expect(-s.left / s.width).toBeCloseTo(half.x, 5);
      expect(-s.top / s.height).toBeCloseTo(half.y, 5);
      expect(200 / s.width).toBeCloseTo(half.width, 5);
      expect(s.width / s.height).toBeCloseTo(w / h, 5);
    });

    it('covers a square thumbnail without gaps or distortion', async () => {
      const q = await measure(60, 60, 'head');
      expect(q.left).toBeLessThanOrEqual(1e-9);
      expect(q.top).toBeLessThanOrEqual(1e-9);
      expect(q.left + q.width).toBeGreaterThanOrEqual(60 - 1e-9);
      expect(q.top + q.height).toBeGreaterThanOrEqual(60 - 1e-9);
      expect(q.width / q.height).toBeCloseTo(w / h, 5);
    });
  });

  it('does not prefetch local modules outside the web', () => {
    const spy = jest.spyOn(Image, 'prefetch').mockResolvedValue(true);
    prefetchPhoto({ id: 'l', source: 7, alt: 'x' });
    expect(spy).not.toHaveBeenCalled();
    prefetchPhoto({ id: 'r', source: { uri: 'https://example.invalid/a.jpg' }, alt: 'x' });
    expect(spy).toHaveBeenCalledWith('https://example.invalid/a.jpg');
    spy.mockRestore();
  });

  it('never fetches anything when rendering a local photo', async () => {
    const spy = jest.spyOn(Image, 'prefetch');
    await render(
      <ProfilePhoto profile={{ ...base, photos: [{ id: 'l', source: 1, alt: 'local' }] }} />,
    );
    expect(spy).not.toHaveBeenCalled();
    spy.mockRestore();
  });
});
