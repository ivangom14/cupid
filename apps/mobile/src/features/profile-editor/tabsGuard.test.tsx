/* eslint-disable @typescript-eslint/no-require-imports */
import { screen } from '@testing-library/react-native';

import TabsLayout from '@/app/(tabs)/_layout';
import { createMockRepositories } from '@/data/mock';
import { renderWithProviders } from '@/test/utils';

import { toProfileInput } from './formModel';
import { validValues } from './testSupport';

jest.mock('expo-router', () => {
  const { Text: MockText } = require('react-native');
  return {
    Redirect: ({ href }: { href: string }) => <MockText testID="redirect">{href}</MockText>,
  };
});

jest.mock('expo-router/js-tabs', () => {
  const { View: MockView } = require('react-native');
  function Tabs({ children }: { children: unknown }) {
    return <MockView testID="tabs">{children}</MockView>;
  }
  Tabs.Screen = function TabsScreen() {
    return null;
  };
  return { Tabs };
});

// Las pestañas también exigen el mínimo del perfil: «Guardar y seguir luego» o un enlace directo
// no deben dejar a nadie en las pestañas con un perfil vacío («, 34», Cupido sin activar).
describe('tabs profile guard', () => {
  it('sends an account without a profile back to the wizard', async () => {
    await renderWithProviders(<TabsLayout />, {
      roles: ['cupid', 'candidate'],
      repositories: createMockRepositories({ latencyMs: 0, persist: false }),
    });
    expect((await screen.findByTestId('redirect')).props.children).toBe('/profile/setup');
  });

  it('sends a profile without a name back to the wizard', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    // Como el perfil vacío que devuelve el servidor a una cuenta nueva: fecha de la cuenta, sin nombre.
    const full = await repositories.me.saveProfile(toProfileInput(validValues()));
    jest
      .spyOn(repositories.me, 'getMyProfile')
      .mockResolvedValue({ ...full, basics: { ...full.basics, firstName: '' } });
    await renderWithProviders(<TabsLayout />, { roles: ['cupid'], repositories });
    expect((await screen.findByTestId('redirect')).props.children).toBe('/profile/setup');
  });

  it('shows the tabs once the minimum is there', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    await repositories.me.saveProfile(toProfileInput(validValues()));
    await renderWithProviders(<TabsLayout />, { roles: ['cupid'], repositories });
    expect(await screen.findByTestId('tabs')).toBeTruthy();
    expect(screen.queryByTestId('redirect')).toBeNull();
  });
});
