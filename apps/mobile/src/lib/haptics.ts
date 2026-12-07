import * as Haptics from 'expo-haptics';
import { Platform } from 'react-native';

export type HapticKind = 'selection' | 'light' | 'success' | 'warning';

/** Háptica ligera solo en nativo: no-op en web y en pruebas. Nunca lanza. */
export function haptic(kind: HapticKind): void {
  if (Platform.OS === 'web' || process.env.JEST_WORKER_ID !== undefined) return;
  try {
    switch (kind) {
      case 'selection':
        void Haptics.selectionAsync();
        break;
      case 'light':
        void Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
        break;
      case 'success':
        void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
        break;
      case 'warning':
        void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
        break;
    }
  } catch {
    // La háptica es opcional.
  }
}
