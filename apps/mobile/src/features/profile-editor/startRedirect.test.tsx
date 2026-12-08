/* eslint-disable @typescript-eslint/no-require-imports */
import { screen } from '@testing-library/react-native';

import Index from '@/app/index';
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

const redirectTo = async () => (await screen.findByTestId('redirect')).props.children as string;

describe('start redirect', () => {
  it('goes to the welcome screen without roles', async () => {
    await renderWithProviders(<Index />, {
      repositories: createMockRepositories({ latencyMs: 0, persist: false }),
    });
    expect(await redirectTo()).toBe('/welcome');
  });

  it('goes to the wizard when there are roles but no ready profile', async () => {
    await renderWithProviders(<Index />, {
      roles: ['cupid'],
      repositories: createMockRepositories({ latencyMs: 0, persist: false }),
    });
    expect(await redirectTo()).toBe('/profile/setup');
  });

  it('keeps the previous redirects once the profile is ready', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    await repositories.me.saveProfile(toProfileInput(validValues()));
    await renderWithProviders(<Index />, { roles: ['cupid'], repositories });
    expect(await redirectTo()).toBe('/onboarding');
  });

  it('goes to the first tab when the tutorial was seen', async () => {
    const repositories = createMockRepositories({ latencyMs: 0, persist: false });
    await repositories.me.saveProfile(toProfileInput(validValues()));
    await renderWithProviders(<Index />, {
      roles: ['candidate'],
      onboardingSeen: true,
      repositories,
    });
    expect(await redirectTo()).toBe('/recommendations');
  });
});
