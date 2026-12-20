import { fireEvent, render, screen } from '@testing-library/react-native';
import type { ReactNode } from 'react';
import { StyleSheet } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import type { BottomTabBarProps } from 'expo-router/js-tabs';
import type { PortraitSpec, PublicProfile } from '@/domain';
import { allowedTabs } from '@/domain';

import { Button } from './Button';
import { IconButton } from './IconButton';
import { Logo } from './Logo';
import { Portrait } from './Portrait';
import { ProfileDetailSheet } from './ProfileDetailSheet';
import { TabBar } from './TabBar';
import { TAB_META } from './tabMeta';
import { ToggleRow } from './ToggleRow';

async function wrap(ui: ReactNode) {
  return await render(
    <SafeAreaProvider
      initialMetrics={{
        frame: { x: 0, y: 0, width: 390, height: 844 },
        insets: { top: 0, left: 0, right: 0, bottom: 34 },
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
  city: 'Valencia',
  distanceKm: 4,
  tagline: 'Cafés largos',
  bio: 'Me gusta caminar.',
  interests: ['Cine'],
  lifestyle: ['Madrugadora'],
  goals: [],
  idealPlan: 'Mercado y paseo',
  prompts: [{ id: 'q1', question: 'Mi domingo perfecto', answer: 'Mar y libro' }],
  photos: [],
  portraits: [spec, { ...spec, seed: 2 }],
  avatarSeed: 1,
  isSynthetic: true,
};

describe('shared components', () => {
  it('Logo and Portrait expose accessible labels', async () => {
    await wrap(
      <>
        <Logo />
        <Logo variant="mark" />
        <Portrait spec={spec} name="Marta" />
      </>,
    );
    expect(screen.getAllByLabelText('cupii')).toHaveLength(2);
    expect(screen.getByLabelText('Retrato ilustrado ficticio de Marta')).toBeTruthy();
  });

  it('IconButton uses its label and fires onPress', async () => {
    const onPress = jest.fn();
    await wrap(<IconButton icon="close" label="Cerrar" onPress={onPress} />);
    await fireEvent.press(screen.getByRole('button', { name: 'Cerrar' }));
    expect(onPress).toHaveBeenCalled();
  });

  it('ToggleRow toggles', async () => {
    const onChange = jest.fn();
    await wrap(<ToggleRow title="Ser Cupido" value={false} onValueChange={onChange} />);
    await fireEvent.press(screen.getByRole('switch', { name: 'Ser Cupido' }));
    expect(onChange).toHaveBeenCalledWith(true);
  });

  it('ProfileDetailSheet shows prompts, no intent and closes', async () => {
    const onClose = jest.fn();
    await wrap(
      <ProfileDetailSheet profile={profile} visible onClose={onClose} context="Propuesta" />,
    );
    expect(screen.getByText('Mi domingo perfecto')).toBeTruthy();
    expect(screen.getByText('Mar y libro')).toBeTruthy();
    expect(screen.queryByText(/Qué busca|Estable, sin prisa/i)).toBeNull();
    expect(screen.getByText('Perfil ficticio para la demo')).toBeTruthy();
    await fireEvent.press(screen.getByRole('button', { name: 'Cerrar perfil' }));
    expect(onClose).toHaveBeenCalled();
  });
});

describe('TabBar', () => {
  it('labels tabs «Cupido», «Para ti», «Perfil» and hides href:null tabs', async () => {
    expect(allowedTabs(['candidate'])).toEqual(['recommendations', 'messages', 'profile']);
    expect(TAB_META.recommendations.title).toBe('Para ti');
    const routes = (['cupid', 'recommendations', 'profile'] as const).map((name) => ({
      key: name,
      name,
    }));
    const descriptors = Object.fromEntries(
      routes.map((r) => [
        r.key,
        {
          options: {
            title: TAB_META[r.name].title,
            href: r.name === 'cupid' ? null : undefined,
          },
        },
      ]),
    );
    const navigateToTab = jest.fn();
    const props = {
      state: { index: 1, routes },
      descriptors,
      emitter: { emit: jest.fn(() => ({ defaultPrevented: false })) },
      navigateToTab,
    } as unknown as BottomTabBarProps;
    await wrap(<TabBar {...props} />);
    expect(screen.queryByText('Cupido')).toBeNull();
    expect(screen.getByText('Para ti')).toBeTruthy();
    await fireEvent.press(screen.getByRole('tab', { name: 'Perfil' }));
    expect(navigateToTab).toHaveBeenCalledWith('profile');
  });
});

describe('estado desactivado visible (Fase 2E)', () => {
  // Regresión: `pressFeedback` devolvía `opacity: 1` y anulaba la opacidad de «desactivado».
  it('keeps the disabled opacity on Button and IconButton', async () => {
    await render(
      <>
        <Button label="Siguiente" onPress={() => {}} disabled testID="b" />
        <IconButton icon="close" label="Cerrar" onPress={() => {}} disabled testID="i" />
        <IconButton
          icon="ellipsis-horizontal"
          label="Opciones"
          size="xs"
          onPress={() => {}}
          testID="x"
        />
      </>,
    );
    expect(StyleSheet.flatten(screen.getByTestId('b').props.style).opacity).toBeLessThan(1);
    expect(screen.getByTestId('b').props.accessibilityState).toMatchObject({ disabled: true });
    expect(StyleSheet.flatten(screen.getByTestId('x').props.style).width).toBe(32);
  });
});
