// Sincronización del perfil en cuentas (Fase 4): frescura de los datos y caducidad de las URLs
// firmadas de las fotos.
import type { MyProfile } from '@/domain/profile';

/** Los datos del perfil se consideran frescos durante este tiempo (cuentas). */
export const PROFILE_STALE_MS = 30_000;
/** Se recarga con este margen antes de que caduquen las URLs firmadas. */
export const URL_REFRESH_MARGIN_MS = 5 * 60_000;
const MIN_REFRESH_MS = 30_000;

/**
 * Milisegundos hasta recargar el perfil para renovar las URLs firmadas de las fotos (antes de que
 * caduquen), o `false` si no hay fotos del servidor.
 */
export function nextUrlRefreshMs(
  profile: MyProfile | null | undefined,
  now: number,
): number | false {
  if (!profile) return false;
  let earliest = Infinity;
  for (const photo of profile.photos) {
    if (photo.ref.kind !== 'remote' || !photo.ref.urlsExpireAt) continue;
    const at = Date.parse(photo.ref.urlsExpireAt);
    if (Number.isFinite(at) && at < earliest) earliest = at;
  }
  if (!Number.isFinite(earliest)) return false;
  return Math.max(MIN_REFRESH_MS, earliest - URL_REFRESH_MARGIN_MS - now);
}
