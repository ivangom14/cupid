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
    expect(screen.queryByText(/Qué busca/i)).toBeNull();
    expect(screen.queryByText(/Estable, sin prisa|Relación estable/i)).toBeNull();
    expect(screen.getByText('Intereses')).toBeTruthy();
    expect(screen.getByText('Cine')).toBeTruthy();
    expect(screen.queryByText(/Estilo de vida|Personalidad/)).toBeNull();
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

  it('in Cupido mode compares the pair: tabs, every interest and a link to the other person (no sparks)', async () => {
    const other: PublicProfile = {
      ...profile,
      id: 'p2',
      displayName: 'Hugo',
      interests: ['Cine', 'Pádel'],
    };
    const both = { ...profile, interests: ['Cine', 'Yoga'] };
    const onSelect = jest.fn();
    await wrap(
      <ProfileDetailSheet
        profile={both}
        visible
        onClose={jest.fn()}
        pair={{ first: both, second: other }}
        onSelectProfile={onSelect}
      />,
    );
    expect(screen.getByRole('tab', { name: 'Ver a Marta' })).toBeSelected();
    expect(screen.queryByText(/chispa|en común/i)).toBeNull();
    expect(screen.getAllByText('Cine')).toHaveLength(1);
    expect(screen.getByText('Yoga')).toBeTruthy();
    expect(screen.queryByText(/km|%/)).toBeNull();
    await fireEvent.press(screen.getByRole('tab', { name: 'Ver a Hugo' }));
    expect(onSelect).toHaveBeenCalledWith(other);
    await fireEvent.press(screen.getByTestId('profile-detail-next'));
    expect(onSelect).toHaveBeenCalledTimes(2);
  });

  it('without a pair it shows no tabs', async () => {
    await wrap(<ProfileDetailSheet profile={profile} visible onClose={jest.fn()} />);
    expect(screen.queryByRole('tab')).toBeNull();
    // La bio completa va una sola vez, en el bloque destacado (no el extracto `tagline`).
    expect(screen.getAllByText('Me gusta caminar.')).toHaveLength(1);
    expect(screen.queryByText('Cafés largos')).toBeNull();
  });

  it('shows a long bio whole, once and without an ellipsis', async () => {
    const bio = `${'Entre semana arreglo espaldas y los domingos patino por Madrid Río. '.repeat(4)}Fin.`;
    await wrap(
      <ProfileDetailSheet
        profile={{ ...profile, bio, tagline: `${bio.slice(0, 69)}…` }}
        visible
        onClose={jest.fn()}
      />,
    );
    expect(screen.getAllByText(bio.trim())).toHaveLength(1);
    expect(screen.queryByText(/…$/)).toBeNull();
  });
});
