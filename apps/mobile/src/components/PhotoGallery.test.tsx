import { fireEvent, render, screen } from '@testing-library/react-native';
import { Text } from 'react-native';

import type { PortraitSpec, PublicProfile } from '@/domain';

import { PhotoGallery } from './PhotoGallery';

const spec: PortraitSpec = {
  seed: 1,
  skin: 2,
  hair: 'curly',
  hairColor: 1,
  outfit: 0,
  accessory: 'glasses',
  backdrop: 1,
};

function makeProfile(photoCount: number, portraitCount = 2): PublicProfile {
  return {
    id: 'p1',
    displayName: 'Marta',
    age: 30,
    city: 'Valencia',
    tagline: 'Cafés largos',
    bio: 'Me gusta caminar.',
    interests: [],
    lifestyle: [],
    goals: [],
    prompts: [],
    photos: Array.from({ length: photoCount }, (_, i) => ({
      id: `ph${i}`,
      source: { uri: `https://example.test/${i}.jpg` },
      alt: `Foto de prueba ${i + 1}`,
    })),
    portraits: Array.from({ length: portraitCount }, (_, i) => ({ ...spec, seed: i + 1 })),
    avatarSeed: 1,
    isSynthetic: true,
  };
}

describe('PhotoGallery', () => {
  it('shows one indicator per photo and the position label', async () => {
    await render(<PhotoGallery profile={makeProfile(3)} />);
    expect(screen.getByLabelText('Foto 1 de 3')).toBeTruthy();
    expect(screen.getAllByTestId(/^gallery-bar/)).toHaveLength(3);
    expect(screen.getAllByTestId('gallery-bar-active')).toHaveLength(1);
  });

  it('navigates with the previous/next buttons and stops at the limits', async () => {
    const onIndexChange = jest.fn();
    await render(<PhotoGallery profile={makeProfile(3)} onIndexChange={onIndexChange} />);
    expect(screen.getByRole('button', { name: 'Foto anterior' })).toBeDisabled();
    await fireEvent.press(screen.getByRole('button', { name: 'Foto siguiente' }));
    expect(screen.getByLabelText('Foto 2 de 3')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Foto siguiente' }));
    expect(screen.getByLabelText('Foto 3 de 3')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Foto siguiente' })).toBeDisabled();
    expect(onIndexChange).toHaveBeenLastCalledWith(2);
    await fireEvent.press(screen.getByRole('button', { name: 'Foto anterior' }));
    expect(screen.getByLabelText('Foto 2 de 3')).toBeTruthy();
    expect(onIndexChange).toHaveBeenCalledTimes(3);
  });

  it('follows `index` when controlled and does not move on its own', async () => {
    const onIndexChange = jest.fn();
    const profile = makeProfile(3);
    const { rerender } = await render(
      <PhotoGallery profile={profile} index={1} onIndexChange={onIndexChange} />,
    );
    expect(screen.getByLabelText('Foto 2 de 3')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Foto siguiente' }));
    expect(onIndexChange).toHaveBeenCalledWith(2);
    expect(screen.getByLabelText('Foto 2 de 3')).toBeTruthy();
    await rerender(<PhotoGallery profile={profile} index={2} onIndexChange={onIndexChange} />);
    expect(screen.getByLabelText('Foto 3 de 3')).toBeTruthy();
  });

  it('clamps an out-of-range index', async () => {
    await render(<PhotoGallery profile={makeProfile(2)} index={9} />);
    expect(screen.getByLabelText('Foto 2 de 2')).toBeTruthy();
  });

  it('has no indicators or navigation with a single image', async () => {
    await render(<PhotoGallery profile={makeProfile(1)} />);
    expect(screen.queryByTestId('gallery-indicators')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Foto siguiente' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Foto anterior' })).toBeNull();
    expect(screen.getByLabelText(/Foto 1 de Marta/)).toBeTruthy();
  });

  it('falls back to the illustrated portraits when there are no photos', async () => {
    await render(<PhotoGallery profile={makeProfile(0, 2)} />);
    expect(screen.getByLabelText('Foto 1 de 2')).toBeTruthy();
    expect(screen.getByLabelText('Retrato ilustrado ficticio de Marta')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Foto siguiente' }));
    expect(screen.getByLabelText('Foto 2 de 2')).toBeTruthy();
  });

  it('renders the overlay above the photo', async () => {
    await render(<PhotoGallery profile={makeProfile(2)} overlay={<Text>Contenido encima</Text>} />);
    expect(screen.getByText('Contenido encima')).toBeTruthy();
  });

  it('generates exactly as many indicators as photos (2 and 3), without repeating images', async () => {
    for (const n of [2, 3]) {
      const { unmount } = await render(<PhotoGallery profile={makeProfile(n)} />);
      expect(screen.getAllByTestId(/^gallery-bar/)).toHaveLength(n);
      const seen = new Set<string>();
      for (let i = 0; i < n; i++) {
        seen.add(
          screen.getByLabelText(new RegExp(`^Foto ${i + 1} de Marta: `)).props.accessibilityLabel,
        );
        if (i < n - 1)
          await fireEvent.press(screen.getByRole('button', { name: 'Foto siguiente' }));
      }
      expect(seen.size).toBe(n);
      expect(screen.getByRole('button', { name: 'Foto siguiente' })).toBeDisabled();
      await unmount();
    }
  });

  it('does not mount every photo at once', async () => {
    await render(<PhotoGallery profile={makeProfile(3)} />);
    expect(screen.getAllByLabelText(/^Foto \d+ de Marta/)).toHaveLength(1);
  });
});
