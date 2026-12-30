import { Redirect } from 'expo-router';
import { useMemo } from 'react';
import { Tabs } from 'expo-router/js-tabs';

import { Icon, InTabsContext, TabBar, TAB_META } from '@/components';
import { colors } from '@/design';
import { AppGate } from '@/features/auth';
import { badgeText, useChatRealtime, useChatRepository, useUnreadBadge } from '@/features/chat';
import { allowedTabs, type TabName } from '@/domain';
import { computeCompleteness, roleFlags } from '@/domain/profile';
import { useMyProfile } from '@/features/profile-editor';
import { useReputationRepository } from '@/features/reputation';
import { useSession } from '@/session/SessionProvider';

const TAB_ORDER: readonly TabName[] = [
  'cupid',
  'recommendations',
  'messages',
  'reputation',
  'profile',
];

function TabsNavigator() {
  const { ready, roles } = useSession();
  const allowed = allowedTabs(roles);
  // Mensajes (Fase 9): solo cuentas reales que buscan pareja; en la demo no hay chat ni llamadas.
  const hasChat = useChatRepository() !== undefined;
  const chatOn = ready && hasChat && allowed.includes('messages');
  useChatRealtime(chatOn);
  // «Logros» (Fase 10, R3): solo cuentas reales con Cupido; la demo no inventa reputación.
  const hasReputation = useReputationRepository() !== undefined;
  const unread = useUnreadBadge(chatOn);
  // Igual que el arranque (`app/index.tsx`): sin el mínimo del perfil (nombre y fecha) no se usan
  // las pestañas; se vuelve al asistente. Un error al leer el perfil no deja a nadie atrapado.
  const profile = useMyProfile();
  const today = useMemo(() => new Date(), []);
  const profileIncomplete =
    ready &&
    roles.length > 0 &&
    profile.isSuccess &&
    (profile.data == null ||
      !computeCompleteness(profile.data, roleFlags(roles), today).cupidReady);
  if (ready && roles.length === 0) return <Redirect href="/welcome" />;
  if (profileIncomplete) return <Redirect href="/profile/setup" />;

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
                href:
                  allowed.includes(name) && (name !== 'reputation' || hasReputation)
                    ? undefined
                    : null,
                tabBarIcon: ({ focused, color }) => (
                  <Icon
                    name={focused ? meta.iconActive : meta.icon}
                    size={22}
                    color={typeof color === 'string' ? color : undefined}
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
