// Páginas públicas que sirve la propia API (textos legales y eliminación por web).
import { Linking } from 'react-native';

import { getEnv } from '@/config/env';

export const PUBLIC_PAGES = [
  { id: 'rules', label: 'Normas de la comunidad', path: '/legal/normas/' },
  { id: 'privacy', label: 'Privacidad', path: '/legal/privacidad/' },
  { id: 'terms', label: 'Términos', path: '/legal/terminos/' },
  { id: 'child-safety', label: 'Seguridad infantil', path: '/legal/seguridad-infantil/' },
] as const;

export const WEB_DELETION_PATH = '/cuenta/eliminar/';

/** URL absoluta de una ruta relativa de la API (`/legal/…`, `/cuenta/…`). */
export function publicUrl(path: string): string {
  return `${getEnv().apiUrl.replace(/\/+$/, '')}${path}`;
}

export function openPublicPage(path: string): void {
  void Linking.openURL(publicUrl(path)).catch(() => undefined);
}
