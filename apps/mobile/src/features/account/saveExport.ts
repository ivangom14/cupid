// Guardado de la copia de datos. Solo en web: en nativo harían falta `expo-file-system` y
// `expo-sharing` (no están entre las dependencias), así que no se simula la descarga.
import { Platform } from 'react-native';

import type { DataExport } from '@/contracts/api.generated';

export const canSaveExport = (): boolean =>
  Platform.OS === 'web' && typeof document !== 'undefined';

/** `cupii-datos-AAAA-MM-DD.json` (CORS no expone `Content-Disposition`). */
export const exportFileName = (generatedAt: string): string =>
  `cupii-datos-${generatedAt.slice(0, 10)}.json`;

export function saveExport(data: DataExport): string {
  const name = exportFileName(data.generatedAt);
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }),
  );
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Se libera más tarde: algunos navegadores leen la URL después del clic.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
  return name;
}
