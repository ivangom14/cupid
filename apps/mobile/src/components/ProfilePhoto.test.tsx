import { fireEvent, render, screen } from '@testing-library/react-native';
import { Image, StyleSheet } from 'react-native';

import type { PublicProfile } from '@/domain';

import { mediaCount, prefetchPhoto, ProfilePhoto } from './ProfilePhoto';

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
