import { Ionicons } from '@expo/vector-icons';

import { colors } from '@/design';

/** Subconjunto tipado de Ionicons que usa la app. Añadir aquí antes de usar un icono nuevo. */
export type IconName =
  | 'sparkles'
  | 'sparkles-outline'
  | 'people'
  | 'people-outline'
  | 'person'
  | 'person-outline'
  | 'flash'
  | 'close'
  | 'checkmark'
  | 'checkmark-circle'
  | 'help'
  | 'help-circle-outline'
  | 'play-skip-forward'
  | 'arrow-undo'
  | 'arrow-back'
  | 'arrow-forward'
  | 'chevron-forward'
  | 'chevron-back'
  | 'chevron-down'
  | 'information-circle-outline'
  | 'location-outline'
  | 'search'
  | 'swap-horizontal'
  | 'refresh'
  | 'alert-circle-outline'
  | 'hand-left-outline'
  | 'hand-right-outline'
  | 'settings-outline'
  | 'eye-outline'
  | 'leaf-outline'
  | 'trash-outline'
  | 'heart'
  | 'heart-outline'
  | 'images-outline'
  | 'briefcase-outline'
  | 'home-outline'
  | 'ellipsis-horizontal'
  | 'options-outline'
  | 'stats-chart-outline'
  | 'arrow-undo-outline'
  | 'heart-circle-outline'
  | 'hourglass-outline'
  | 'link-outline'
  | 'flag-outline'
  | 'shield-checkmark-outline'
  | 'chatbubble-ellipses-outline'
  | 'chatbubble-ellipses'
  | 'camera-outline'
  | 'link'
  | 'ribbon'
  | 'trophy'
  | 'trophy-outline'
  | 'eye'
  | 'locate'
  | 'chatbubbles'
  | 'thumbs-up'
  | 'diamond'
  | 'calendar'
  | 'shield-checkmark'
  | 'trending-up'
  | 'lock-closed-outline'
  | 'star'
  | 'notifications-outline';

interface Props {
  name: IconName;
  size?: number;
  color?: string;
}

export function Icon({ name, size = 22, color = colors.ink }: Props) {
  return <Ionicons name={name} size={size} color={color} aria-hidden />;
}
