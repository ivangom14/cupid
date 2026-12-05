import { Ionicons } from '@expo/vector-icons';
import { Redirect, Tabs } from 'expo-router';

import { colors } from '@/design';
import { allowedTabs } from '@/domain';
import { useSession } from '@/session/SessionProvider';

export default function TabsLayout() {
  const { ready, roles } = useSession();
  if (ready && roles.length === 0) return <Redirect href="/welcome" />;
  const allowed = allowedTabs(roles);

  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colors.primary,
        tabBarInactiveTintColor: colors.inkMuted,
        tabBarLabelStyle: { fontWeight: '700', fontSize: 12 },
        tabBarStyle: {
          backgroundColor: colors.surface,
          borderTopColor: colors.border,
          height: 62,
          paddingTop: 6,
          paddingBottom: 6,
        },
      }}
    >
      <Tabs.Screen
        name="cupid"
        options={{
          title: 'Cupido',
          href: allowed.includes('cupid') ? undefined : null,
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="sparkles" color={color as string} size={size} />
          ),
        }}
      />
      <Tabs.Screen
        name="recommendations"
        options={{
          title: 'Recomendaciones',
          href: allowed.includes('recommendations') ? undefined : null,
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="people" color={color as string} size={size} />
          ),
        }}
      />
      <Tabs.Screen
        name="profile"
        options={{
          title: 'Perfil',
          tabBarIcon: ({ color, size }) => (
            <Ionicons name="person" color={color as string} size={size} />
          ),
        }}
      />
    </Tabs>
  );
}
