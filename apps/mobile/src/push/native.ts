// Único punto de contacto con `expo-notifications` (Fase 12): así se puede simular en Jest y nada
// de la app depende del módulo nativo. El módulo se carga de forma diferida (`require`) para que no
// se importe en web ni en Expo Go de Android, donde el push remoto no existe.
import Constants from 'expo-constants';
import { Platform } from 'react-native';

import type { DevicePlatform, PushPermission } from '@/contracts/api.generated';

type Module = typeof import('expo-notifications');
type Subscription = { remove(): void };

export type PushSupport = 'supported' | 'web' | 'expo_go' | 'no_project_id';

export interface PermissionState {
  permission: PushPermission;
  /** `false` ⇒ el sistema ya no vuelve a preguntar: solo se activa desde Ajustes. */
  canAskAgain: boolean;
}

export interface PushResponse {
  id: string;
  data: unknown;
}

const NONE: Subscription = { remove: () => undefined };

/** Ids de canal de Android: los mismos que las categorías (el servidor envía `channel_id`). */
const CHANNELS = [
  ['recommendations', 'Recomendaciones'],
  ['matches', 'Conexiones'],
  ['messages', 'Mensajes'],
  ['cupid', 'Actividad como Cupido'],
  ['achievements', 'Logros'],
  ['rewards', 'Recompensas'],
  ['account', 'Seguridad y cuenta'],
] as const;

function isExpoGoAndroid(): boolean {
  return (
    Platform.OS === 'android' &&
    (Constants.executionEnvironment === 'storeClient' || Constants.appOwnership === 'expo')
  );
}

export function easProjectId(): string | null {
  const id: unknown =
    Constants.easConfig?.projectId ?? Constants.expoConfig?.extra?.eas?.projectId ?? null;
  return typeof id === 'string' && id.length > 0 ? id : null;
}

/** `true` si se puede usar el módulo nativo (escuchar, consultar el permiso). */
export function canUseNative(): boolean {
  return Platform.OS !== 'web' && !isExpoGoAndroid();
}

export function pushSupport(): PushSupport {
  if (Platform.OS === 'web') return 'web';
  if (isExpoGoAndroid()) return 'expo_go';
  return easProjectId() ? 'supported' : 'no_project_id';
}

export function devicePlatform(): DevicePlatform {
  return Platform.OS === 'android' ? 'android' : 'ios';
}

export function appVersion(): string | null {
  return Constants.expoConfig?.version ?? null;
}

function load(): Module {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  return require('expo-notifications') as Module;
}

type Status = Awaited<ReturnType<Module['getPermissionsAsync']>>;

function toState(status: Status): PermissionState {
  const canAskAgain = status.canAskAgain !== false;
  if (status.ios?.status === load().IosAuthorizationStatus.PROVISIONAL) {
    return { permission: 'provisional', canAskAgain };
  }
  if (status.granted || status.status === 'granted') return { permission: 'granted', canAskAgain };
  if (status.status === 'denied') return { permission: 'denied', canAskAgain };
  return { permission: 'undetermined', canAskAgain };
}

export async function getPermission(): Promise<PermissionState> {
  return toState(await load().getPermissionsAsync());
}

async function ensureChannels(): Promise<void> {
  if (Platform.OS !== 'android') return;
  const native = load();
  for (const [id, name] of CHANNELS) {
    await native.setNotificationChannelAsync(id, {
      name,
      importance:
        id === 'account' ? native.AndroidImportance.HIGH : native.AndroidImportance.DEFAULT,
    });
  }
}

/** Muestra el diálogo del sistema. Solo tras explicar el beneficio (nunca al abrir la app). */
export async function requestPermission(): Promise<PermissionState> {
  // Android 13 exige un canal antes de preguntar.
  await ensureChannels();
  return toState(await load().requestPermissionsAsync());
}

export async function getExpoToken(): Promise<string> {
  const projectId = easProjectId();
  if (!projectId) throw new Error('Missing EAS projectId.');
  await ensureChannels();
  return (await load().getExpoPushTokenAsync({ projectId })).data;
}

/** En primer plano: los mensajes no muestran banner (ya está la insignia); el resto sí. */
export function installForegroundHandler(): void {
  if (!canUseNative()) return;
  load().setNotificationHandler({
    handleNotification: async (notification) => {
      const data = notification.request.content.data as { kind?: unknown } | null | undefined;
      const show = data?.kind !== 'chat.message';
      return {
        shouldShowBanner: show,
        shouldShowList: show,
        shouldPlaySound: false,
        shouldSetBadge: false,
      };
    },
  });
}

export function onReceived(listener: () => void): Subscription {
  return canUseNative() ? load().addNotificationReceivedListener(() => listener()) : NONE;
}

type NativeResponse = Parameters<
  Parameters<Module['addNotificationResponseReceivedListener']>[0]
>[0];

const toResponse = (response: NativeResponse): PushResponse => ({
  id: response.notification.request.identifier,
  data: response.notification.request.content.data,
});

export function onResponse(listener: (response: PushResponse) => void): Subscription {
  return canUseNative()
    ? load().addNotificationResponseReceivedListener((r) => listener(toResponse(r)))
    : NONE;
}

/** Respuesta con la que se abrió la app (arranque en frío); se consume al leerla. */
export async function takeInitialResponse(): Promise<PushResponse | null> {
  if (!canUseNative()) return null;
  const native = load();
  const last = await native.getLastNotificationResponseAsync();
  if (!last) return null;
  await native.clearLastNotificationResponseAsync();
  return toResponse(last);
}

/** Avisa cuando rota el token del dispositivo (no el de Expo: hay que volver a pedirlo). */
export function onTokenRotated(listener: (deviceToken: string) => void): Subscription {
  return canUseNative()
    ? load().addPushTokenListener((token) => listener(String(token.data)))
    : NONE;
}

/**
 * Vacía la bandeja del sistema y el número del icono: al cerrar sesión o cambiar de cuenta no deben
 * quedar avisos de la cuenta anterior a la vista (revisión C-05). Mejor esfuerzo.
 */
export async function clearDelivered(): Promise<void> {
  if (!canUseNative()) return;
  try {
    const native = load();
    await native.dismissAllNotificationsAsync();
    await native.setBadgeCountAsync(0);
  } catch {
    // mejor esfuerzo
  }
}
