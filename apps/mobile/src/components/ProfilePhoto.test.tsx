import { fireEvent, render, screen } from '@testing-library/react-native';

import type { PublicProfile } from '@/domain';

import { mediaCount, ProfilePhoto } from './ProfilePhoto';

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
});
