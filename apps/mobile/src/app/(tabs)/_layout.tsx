import { Redirect } from 'expo-router';
import { Tabs } from 'expo-router/js-tabs';

import { Icon, InTabsContext, TabBar, TAB_META } from '@/components';
import { colors } from '@/design';
import { AppGate } from '@/features/auth';
import { badgeText, useChatRealtime, useChatRepository, useUnreadBadge } from '@/features/chat';
import { allowedTabs, type TabName } from '@/domain';
import { useSession } from '@/session/SessionProvider';

const TAB_ORDER: readonly TabName[] = ['cupid', 'recommendations', 'messages', 'profile'];

function TabsNavigator() {
  const { ready, roles } = useSession();
  const allowed = allowedTabs(roles);
  // Mensajes (Fase 9): solo cuentas reales que buscan pareja; en la demo no hay chat ni llamadas.
  const hasChat = useChatRepository() !== undefined;
  const chatOn = ready && hasChat && allowed.includes('messages');
  useChatRealtime(chatOn);
  const unread = useUnreadBadge(chatOn);
  if (ready && roles.length === 0) return <Redirect href="/welcome" />;

  return (
    <InTabsContext.Provider value>
      <Tabs
        tabBar={(props) => <TabBar {...props} />}
        screenOptions={{ headerShown: false, sceneStyle: { backgroundColor: colors.background } }}
      >
        {TAB_ORDER.map((name) => {
          const meta = TAB_META[name];
          return (
            <Tabs.Screen
              key={name}
              name={name}
              options={{
                title: meta.title,
                tabBarBadge: name === 'messages' && unread > 0 ? badgeText(unread) : undefined,
                href: allowed.includes(name) ? undefined : null,
                tabBarIcon: ({ focused }) => (
                  <Icon
                    name={focused ? meta.iconActive : meta.icon}
                    size={22}
                    color={focused ? colors.primary : colors.inkMuted}
                  />
                ),
              }}
            />
          );
        })}
      </Tabs>
    </InTabsContext.Provider>
  );
}

export default function TabsLayout() {
  return (
    <AppGate>
      <TabsNavigator />
    </AppGate>
  );
}
