import type { TabName } from '@/domain';

import type { IconName } from './Icon';

/** Etiquetas e iconos de pestañas. Para añadir otra: ampliar `TabName` y esta tabla. */
export const TAB_META: Record<TabName, { title: string; icon: IconName; iconActive: IconName }> = {
  cupid: { title: 'Cupido', icon: 'sparkles-outline', iconActive: 'sparkles' },
  recommendations: { title: 'Para ti', icon: 'people-outline', iconActive: 'people' },
  messages: {
    title: 'Mensajes',
    icon: 'chatbubble-ellipses-outline',
    iconActive: 'chatbubble-ellipses',
  },
  reputation: { title: 'Ranking', icon: 'trophy-outline', iconActive: 'trophy' },
  profile: { title: 'Perfil', icon: 'person-outline', iconActive: 'person' },
};
