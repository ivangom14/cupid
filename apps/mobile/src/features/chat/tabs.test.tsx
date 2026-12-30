import type { BottomTabBarProps } from 'expo-router/js-tabs';
import { act, fireEvent, screen, waitFor } from '@testing-library/react-native';
import { Text } from 'react-native';

import { TAB_META, TabBar } from '@/components';
import { allowedTabs } from '@/domain';
import { fakeConv, msg } from '@/test/fakeChat';

import { ConversationScreen } from './ConversationScreen';
import { useUnreadBadge } from './hooks';
import { renderChat, setupChat } from './testKit';
import { badgeText } from './time';

jest.mock('expo-router', () => ({
  useRouter: () => ({
    replace: jest.fn(),
    push: jest.fn(),
    back: jest.fn(),
    canGoBack: () => true,
  }),
}));

function tabBar(badge?: string) {
  const names = ['cupid', 'recommendations', 'messages', 'profile'] as const;
  const routes = names.map((name) => ({ key: name, name }));
  const descriptors = Object.fromEntries(
    routes.map((r) => [
      r.key,
      {
        options: {
          title: TAB_META[r.name].title,
          ...(r.name === 'messages' && badge ? { tabBarBadge: badge } : {}),
        },
      },
    ]),
  );
  return {
    state: { index: 2, routes },
    descriptors,
    emitter: { emit: jest.fn(() => ({ defaultPrevented: false })) },
    navigateToTab: jest.fn(),
  } as unknown as BottomTabBarProps;
}

describe('pestaña «Mensajes»', () => {
  it('sits between «Para ti» and «Perfil», only for people who look for a match', () => {
    expect(allowedTabs(['candidate'])).toEqual(['recommendations', 'messages', 'profile']);
    expect(allowedTabs(['cupid'])).not.toContain('messages');
    expect(TAB_META.messages.title).toBe('Mensajes');
  });

  it('shows four tabs with a compact unread badge and an accessible name', async () => {
    const props = tabBar('3');
    await renderChat(<TabBar {...props} />, setupChat());
    expect(screen.getAllByRole('tab')).toHaveLength(4);
    expect(screen.getByRole('tab', { name: 'Mensajes, 3 sin leer' })).toBeTruthy();
    expect(screen.getByTestId('tab-badge-messages')).toHaveTextContent('3');
  });

  it('shows «9+» for big numbers and no badge when there is nothing unread', async () => {
    const view = await renderChat(<TabBar {...tabBar(badgeText(40))} />, setupChat());
    expect(screen.getByRole('tab', { name: 'Mensajes, más de 9 sin leer' })).toBeTruthy();
    await view.rerenderUi(<TabBar {...tabBar()} />);
    expect(screen.queryByTestId('tab-badge-messages')).toBeNull();
    expect(screen.getByRole('tab', { name: 'Mensajes' })).toBeTruthy();
  });
});

function Badge() {
  return <Text testID="badge">{useUnreadBadge()}</Text>;
}

describe('pestaña «Logros» (Fase 10, R3)', () => {
  it('is only for Cupids, before «Perfil», and five tabs fit at 320 px', async () => {
    expect(allowedTabs(['cupid'])).toEqual(['cupid', 'reputation', 'profile']);
    expect(allowedTabs(['candidate'])).not.toContain('reputation');
    expect(TAB_META.reputation).toMatchObject({ title: 'Logros', iconActive: 'trophy' });
    const names = ['cupid', 'recommendations', 'messages', 'reputation', 'profile'] as const;
    const routes = names.map((name) => ({ key: name, name }));
    const props = {
      state: { index: 3, routes },
      descriptors: Object.fromEntries(
        routes.map((r) => [r.key, { options: { title: TAB_META[r.name].title } }]),
      ),
      emitter: { emit: jest.fn(() => ({ defaultPrevented: false })) },
      navigateToTab: jest.fn(),
    } as unknown as BottomTabBarProps;
    await renderChat(<TabBar {...props} />, setupChat());
    expect(screen.getAllByRole('tab')).toHaveLength(5);
    expect(screen.getByRole('tab', { name: 'Logros', selected: true })).toBeTruthy();
  });
});

describe('contadores de no leídos consistentes', () => {
  it('opening a conversation marks it read and the badge goes down with the server counters', async () => {
    const kit = setupChat([
      fakeConv('c1', 'Lucía', { messages: [msg(1, false, 'a'), msg(2, false, 'b')] }),
      fakeConv('c2', 'Marta', {
        messages: [msg(1, false, 'c')],
        lastActivityAt: '2026-12-01T10:00:00Z',
      }),
    ]);
    const gate = kit.api.hold('POST /conversations/c1/read');
    await renderChat(
      <>
        <Badge />
        <ConversationScreen id="c1" />
      </>,
      kit,
    );
    await waitFor(() => expect(screen.getByTestId('badge')).toHaveTextContent('2'));
    await act(async () => gate.release());
    await waitFor(() => expect(kit.chat.readCalls).toEqual([{ id: 'c1', upToSeq: 2 }]));
    await waitFor(() => expect(screen.getByTestId('badge')).toHaveTextContent('1'));
    // Mensajes propios no cuentan como no leídos.
    await fireEvent.changeText(screen.getByTestId('chat-input'), 'respuesta');
    await fireEvent.press(screen.getByRole('button', { name: 'Enviar mensaje' }));
    await waitFor(() => expect(kit.chat.sendCalls).toHaveLength(1));
    await waitFor(() => expect(screen.getByTestId('badge')).toHaveTextContent('1'));
  });
});
