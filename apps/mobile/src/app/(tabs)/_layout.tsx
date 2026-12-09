import { Redirect } from 'expo-router';
import { Tabs } from 'expo-router/js-tabs';

import { Icon, InTabsContext, TabBar, TAB_META } from '@/components';
import { colors } from '@/design';
import { AppGate } from '@/features/auth';
import { allowedTabs, type TabName } from '@/domain';
import { useSession } from '@/session/SessionProvider';

const TAB_ORDER: readonly TabName[] = ['cupid', 'recommendations', 'profile'];

function TabsNavigator() {
  const { ready, roles } = useSession();
  if (ready && roles.length === 0) return <Redirect href="/welcome" />;
  const allowed = allowedTabs(roles);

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
