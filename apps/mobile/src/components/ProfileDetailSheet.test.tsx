import { fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactNode } from 'react';
import { Text } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import type { PortraitSpec, PublicProfile } from '@/domain';

import { ProfileDetailSheet } from './ProfileDetailSheet';

async function wrap(ui: ReactNode) {
  return await render(
    <SafeAreaProvider
      initialMetrics={{
        frame: { x: 0, y: 0, width: 390, height: 844 },
        insets: { top: 47, left: 0, right: 0, bottom: 34 },
      }}
    >
      {ui}
    </SafeAreaProvider>,
  );
}

const spec: PortraitSpec = {
  seed: 1,
  skin: 2,
  hair: 'curly',
  hairColor: 1,
  outfit: 0,
  accessory: 'glasses',
  backdrop: 1,
};

const profile: PublicProfile = {
  id: 'p1',
  displayName: 'Marta',
  age: 30,
  city: 'Valencia · Ruzafa',
  distanceKm: 4.2,
  occupation: 'Arquitecta',
  tagline: 'Cafés largos',
  bio: 'Me gusta caminar.',
  interests: ['Cine'],
  lifestyle: ['Madrugadora'],
  goals: [],
  relationshipIntent: 'long_term_open',
  lookingFor: 'Alguien curioso',
  prompts: [{ id: 'q1', question: 'Mi domingo perfecto', answer: 'Mar y libro' }],
  photos: [],
  portraits: [spec, { ...spec, seed: 2 }],
  avatarSeed: 1,
  isSynthetic: true,
};

describe('ProfileDetailSheet', () => {
  it('renders the profile sections', async () => {
    await wrap(<ProfileDetailSheet profile={profile} visible onClose={jest.fn()} context="Ctx" />);
    expect(screen.getByText('Marta, 30')).toBeTruthy();
    expect(screen.getByText('Valencia · Ruzafa')).toBeTruthy();
    expect(screen.getByText('Arquitecta')).toBeTruthy();
    expect(screen.getByText('Me gusta caminar.')).toBeTruthy();
    expect(screen.getByText('Qué busca')).toBeTruthy();
    expect(screen.getByText('Estable, sin prisa')).toBeTruthy();
    expect(screen.getByText('Alguien curioso')).toBeTruthy();
    expect(screen.getByText('Mi domingo perfecto')).toBeTruthy();
    expect(screen.getByText('Mar y libro')).toBeTruthy();
    expect(screen.getByText('Intereses')).toBeTruthy();
    expect(screen.getByText('Cine')).toBeTruthy();
    expect(screen.getByText('Estilo de vida')).toBeTruthy();
    expect(screen.getByText('Madrugadora')).toBeTruthy();
    expect(screen.getByText('Perfil ficticio para la demo')).toBeTruthy();
    expect(screen.getByLabelText('Foto 1 de 2')).toBeTruthy();
  });

  it('hides the distance by default and shows it only with showDistance', async () => {
    const { rerender } = await wrap(
      <ProfileDetailSheet profile={profile} visible onClose={jest.fn()} />,
    );
    expect(screen.queryByText(/km/)).toBeNull();
    await rerender(
      <SafeAreaProvider
        initialMetrics={{
          frame: { x: 0, y: 0, width: 390, height: 844 },
          insets: { top: 47, left: 0, right: 0, bottom: 34 },
        }}
      >
        <ProfileDetailSheet profile={profile} visible onClose={jest.fn()} showDistance />
      </SafeAreaProvider>,
    );
    expect(screen.getByText('A unos 4 km de ti')).toBeTruthy();
  });

  it('closes with the fixed close button and shows the name in the bar after scrolling', async () => {
    const onClose = jest.fn();
    await wrap(<ProfileDetailSheet profile={profile} visible onClose={onClose} />);
    const title = screen.getByTestId('profile-detail-bar-title', { includeHiddenElements: true });
    expect(title).toHaveStyle({ opacity: 0 });
    await fireEvent.scroll(screen.getByTestId('profile-detail-scroll'), {
      nativeEvent: { contentOffset: { y: 800 } },
    });
    expect(screen.getByTestId('profile-detail-bar-title')).not.toHaveStyle({ opacity: 0 });
    await fireEvent.press(screen.getByRole('button', { name: 'Cerrar perfil' }));
    expect(onClose).toHaveBeenCalled();
  });

  it('renders the footer', async () => {
    await wrap(
      <ProfileDetailSheet
        profile={profile}
        visible
        onClose={jest.fn()}
        footer={<Text>Acciones</Text>}
      />,
    );
    expect(screen.getByText('Acciones')).toBeTruthy();
  });

  it('renders nothing without a profile', async () => {
    await wrap(<ProfileDetailSheet profile={null} visible onClose={jest.fn()} />);
    expect(screen.queryByTestId('profile-detail-sheet')).toBeNull();
  });

  it('shows the main photo first and one indicator per photo', async () => {
    const withPhotos: PublicProfile = {
      ...profile,
      photos: [1, 2, 3].map((n) => ({
        id: `ph${n}`,
        source: { uri: `https://example.test/${n}.jpg` },
        alt: `Escena ${n}`,
        width: 960,
        height: 1280,
        focus: { x: 0.5, y: 0.3 },
      })),
    };
    await wrap(<ProfileDetailSheet profile={withPhotos} visible onClose={jest.fn()} />);
    expect(screen.getByLabelText('Foto 1 de Marta: Escena 1')).toBeTruthy();
    expect(screen.getAllByTestId(/^gallery-bar/)).toHaveLength(3);
    await fireEvent.press(screen.getByRole('button', { name: 'Foto siguiente' }));
    expect(screen.getByLabelText('Foto 2 de Marta: Escena 2')).toBeTruthy();
  });
});
