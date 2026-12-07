import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { render } from '@testing-library/react-native';
import type { ReactElement } from 'react';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { DataSourceProvider } from '@/data/DataSourceProvider';
import { createMockRepositories } from '@/data/mock';
import type { Repositories } from '@/data/repositories';
import type { EvaluationVerdict, Role } from '@/domain';
import {
  ACTIVITY_STORAGE_KEY,
  ONBOARDING_STORAGE_KEY,
  ROLES_STORAGE_KEY,
  SessionProvider,
} from '@/session/SessionProvider';

interface Options {
  roles?: Role[];
  repositories?: Repositories;
  /** Marca la bienvenida como vista antes de renderizar. */
  onboardingSeen?: boolean;
  /** Registro de actividad inicial. `skipped` solo simula datos antiguos de la Fase 1B (se ignoran). */
  activity?: { verdicts?: Record<string, EvaluationVerdict>; skipped?: number };
}

export async function renderWithProviders(ui: ReactElement, options: Options = {}) {
  await AsyncStorage.clear();
  if (options.roles) await AsyncStorage.setItem(ROLES_STORAGE_KEY, JSON.stringify(options.roles));
  if (options.onboardingSeen) await AsyncStorage.setItem(ONBOARDING_STORAGE_KEY, 'true');
  if (options.activity) {
    const { verdicts = {}, skipped = 0 } = options.activity;
    await AsyncStorage.setItem(ACTIVITY_STORAGE_KEY, JSON.stringify({ verdicts, skipped }));
  }
  const repositories = options.repositories ?? createMockRepositories({ latencyMs: 0 });
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: Infinity },
      mutations: { retry: false, gcTime: Infinity },
    },
  });
  return render(
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider
        initialMetrics={{
          frame: { x: 0, y: 0, width: 390, height: 844 },
          insets: { top: 0, left: 0, right: 0, bottom: 0 },
        }}
      >
        <QueryClientProvider client={queryClient}>
          <DataSourceProvider repositories={repositories}>
            <SessionProvider>{ui}</SessionProvider>
          </DataSourceProvider>
        </QueryClientProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>,
  );
}
