import {
  BricolageGrotesque_700Bold,
  BricolageGrotesque_800ExtraBold,
} from '@expo-google-fonts/bricolage-grotesque';
import {
  PlusJakartaSans_400Regular,
  PlusJakartaSans_500Medium,
  PlusJakartaSans_600SemiBold,
  PlusJakartaSans_700Bold,
  PlusJakartaSans_800ExtraBold,
} from '@expo-google-fonts/plus-jakarta-sans';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useFonts } from 'expo-font';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useState } from 'react';
import { StyleSheet } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { colors, fonts } from '@/design';
import { DataSourceProvider } from '@/data/DataSourceProvider';
import { installViewportGuard } from '@/platform';
import { SessionProvider } from '@/session/SessionProvider';

export default function RootLayout() {
  const [queryClient] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: 1 } } }),
  );
  // Web: restaura el scroll de la ventana al cerrar el teclado de iOS (no-op en nativo).
  useEffect(() => installViewportGuard(), []);
  // No se bloquea el render: hasta que cargan las fuentes se usa la del sistema (sin salto de layout grave).
  useFonts({
    [fonts.display]: BricolageGrotesque_800ExtraBold,
    [fonts.displayBold]: BricolageGrotesque_700Bold,
    [fonts.body]: PlusJakartaSans_400Regular,
    [fonts.bodyMedium]: PlusJakartaSans_500Medium,
    [fonts.bodySemibold]: PlusJakartaSans_600SemiBold,
    [fonts.bodyBold]: PlusJakartaSans_700Bold,
    [fonts.bodyExtraBold]: PlusJakartaSans_800ExtraBold,
  });

  return (
    <GestureHandlerRootView style={styles.root}>
      <SafeAreaProvider>
        <QueryClientProvider client={queryClient}>
          <DataSourceProvider>
            <SessionProvider>
              <StatusBar style="dark" />
              <Stack
                screenOptions={{
                  headerShown: false,
                  contentStyle: { backgroundColor: colors.background },
                  animation: 'fade',
                }}
              />
            </SessionProvider>
          </DataSourceProvider>
        </QueryClientProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}

const styles = StyleSheet.create({ root: { flex: 1, backgroundColor: colors.background } });
