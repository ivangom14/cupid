/* eslint-disable @typescript-eslint/no-require-imports */
import 'react-native-gesture-handler/jestSetup';

jest.mock('@react-native-async-storage/async-storage', () =>
  jest.requireActual('@react-native-async-storage/async-storage/jest/async-storage-mock'),
);

/**
 * Reanimated 4 / Worklets no tienen runtime nativo en Jest y su `mock` oficial arrastra el módulo real
 * (falla con `setCSSEventHandler`). Se usa un mock mínimo y síncrono con la API que usa la app:
 * los valores animados se asignan directamente y los callbacks de animación se resuelven al instante.
 */
jest.mock('react-native-worklets', () => ({
  scheduleOnRN: (fn: (...args: unknown[]) => void, ...args: unknown[]) => fn(...args),
  scheduleOnUI: (fn: (...args: unknown[]) => void, ...args: unknown[]) => fn(...args),
}));

jest.mock('react-native-reanimated', () => {
  const { View, Text } = require('react-native');
  const anim = (value: unknown, _config?: unknown, cb?: (finished: boolean) => void) => {
    cb?.(true);
    return value;
  };
  const passthrough = (value: unknown) => value;
  return {
    __esModule: true,
    default: { View, Text, createAnimatedComponent: (c: unknown) => c },
    useSharedValue: (initial: unknown) => ({
      value: initial,
      get() {
        return this.value;
      },
      set(v: unknown) {
        this.value = v;
      },
    }),
    useAnimatedStyle: (fn: () => object) => fn(),
    useReducedMotion: () => false,
    withTiming: anim,
    withSpring: anim,
    withDelay: (_ms: number, value: unknown) => value,
    withRepeat: passthrough,
    withSequence: (...values: unknown[]) => values[values.length - 1],
    interpolate: (_v: number, _i: number[], o: number[]) => o[0],
    Extrapolation: { CLAMP: 'clamp', EXTEND: 'extend', IDENTITY: 'identity' },
    Easing: { inOut: () => undefined, quad: undefined, linear: undefined },
    runOnJS: passthrough,
    isSharedValue: (v: unknown) => !!v && typeof v === 'object' && 'value' in (v as object),
  };
});

/** `expo-notifications` no tiene módulo nativo en Jest: permiso sin pedir y sin eventos. */
jest.mock('expo-notifications', () => {
  const subscription = () => ({ remove: jest.fn() });
  return {
    __esModule: true,
    IosAuthorizationStatus: { NOT_DETERMINED: 0, DENIED: 1, AUTHORIZED: 2, PROVISIONAL: 3 },
    AndroidImportance: { DEFAULT: 3, HIGH: 4 },
    getPermissionsAsync: jest.fn(async () => ({
      status: 'undetermined',
      granted: false,
      canAskAgain: true,
    })),
    requestPermissionsAsync: jest.fn(async () => ({
      status: 'granted',
      granted: true,
      canAskAgain: true,
    })),
    getExpoPushTokenAsync: jest.fn(async () => ({
      type: 'expo',
      data: 'ExponentPushToken[test-token-000000]',
    })),
    setNotificationChannelAsync: jest.fn(async () => null),
    setNotificationHandler: jest.fn(),
    addNotificationReceivedListener: jest.fn(subscription),
    addNotificationResponseReceivedListener: jest.fn(subscription),
    addPushTokenListener: jest.fn(subscription),
    getLastNotificationResponseAsync: jest.fn(async () => null),
    clearLastNotificationResponseAsync: jest.fn(async () => undefined),
    dismissAllNotificationsAsync: jest.fn(async () => undefined),
    setBadgeCountAsync: jest.fn(async () => true),
  };
});
