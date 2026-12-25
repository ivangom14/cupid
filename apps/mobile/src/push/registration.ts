// Registro del dispositivo (Fase 12). El token push SOLO vive en memoria: en el almacenamiento local
// del ámbito de la cuenta se guarda únicamente el id del dispositivo que devolvió el servidor.
import AsyncStorage from '@react-native-async-storage/async-storage';

import type { PushPermission } from '@/contracts/api.generated';
import { createApiNotificationsRepository, type ApiTransport } from '@/data/api';
import type { NotificationsRepository } from '@/data/repositories';
import { scopedKey } from '@/data/storageScope';
import { NotificationsError } from '@/domain/notifications';

import {
  appVersion,
  clearDelivered,
  devicePlatform,
  getExpoToken,
  getPermission,
  pushSupport,
} from './native';

export const DEVICE_ID_KEY = 'push.device.v1';
/** Tiempo máximo que el cierre de sesión espera a la baja del dispositivo. */
export const UNREGISTER_TIMEOUT_MS = 3000;

const deviceKey = (accountId: string) => scopedKey({ kind: 'account', accountId }, DEVICE_ID_KEY);

interface Reported {
  accountId: string;
  permission: PushPermission;
  token: string | null;
}

let reported: Reported | null = null;
/** Sube con cada baja: un registro que estuviera en vuelo ya no guarda nada. */
let generation = 0;
let chain: Promise<unknown> = Promise.resolve();

/**
 * La sesión de la cuenta deja de estar activa (también si caducó sin cerrar sesión): al volver se
 * registra de nuevo, porque el servidor liga el dispositivo a la sesión.
 */
export function forgetRegistration(): void {
  reported = null;
}

/** Solo para pruebas. */
export function resetRegistrationMemory(): void {
  reported = null;
  generation = 0;
  chain = Promise.resolve();
}

async function sync(repo: NotificationsRepository, accountId: string): Promise<void> {
  if (pushSupport() !== 'supported') return;
  const born = generation;
  const { permission } = await getPermission();
  const key = deviceKey(accountId);
  const stored = await AsyncStorage.getItem(key);
  const same = reported?.accountId === accountId && reported.permission === permission;
  if (born !== generation) return;

  if (permission === 'granted' || permission === 'provisional') {
    const token = await getExpoToken();
    if (born !== generation) return;
    if (stored && same && reported?.token === token) return;
    const device = await repo.registerDevice({
      token,
      platform: devicePlatform(),
      permission,
      appVersion: appVersion(),
    });
    if (born !== generation) return;
    await AsyncStorage.setItem(key, device.id);
    reported = { accountId, permission, token };
    return;
  }

  // Permiso retirado (o aún sin pedir): solo se avisa si este dispositivo ya estaba registrado.
  if (!stored || same) return;
  try {
    await repo.updateDevice(stored, { permission });
    reported = { accountId, permission, token: null };
  } catch (error) {
    if (error instanceof NotificationsError && error.code === 'device_not_found') {
      await AsyncStorage.removeItem(key);
      return;
    }
    throw error;
  }
}

/**
 * Registra o actualiza el dispositivo de la cuenta si hay permiso y cambió algo. Las llamadas se
 * encadenan. No lanza: es mejor esfuerzo (se reintenta al volver a primer plano).
 */
export function syncDevice(repo: NotificationsRepository, accountId: string): Promise<void> {
  const next = chain.then(() => sync(repo, accountId)).catch(() => undefined);
  chain = next;
  return next;
}

/**
 * Antes de cerrar sesión: da de baja el dispositivo mientras el token de acceso aún vale. Tolera
 * cualquier fallo (el servidor tampoco envía a dispositivos cuya sesión ya no está activa).
 */
export async function unregisterDevice(transport: ApiTransport, accountId: string): Promise<void> {
  generation += 1;
  reported = null;
  void clearDelivered();
  const repo = createApiNotificationsRepository(transport);
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    const key = deviceKey(accountId);
    const id = await AsyncStorage.getItem(key);
    if (!id) return;
    const timeout = new Promise<void>((resolve) => {
      timer = setTimeout(resolve, UNREGISTER_TIMEOUT_MS);
    });
    await Promise.race([repo.deleteDevice(id), timeout]);
    await AsyncStorage.removeItem(key);
  } catch {
    // mejor esfuerzo
  } finally {
    clearTimeout(timer);
    repo.dispose();
  }
}
