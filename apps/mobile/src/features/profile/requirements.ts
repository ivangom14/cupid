import type { RequirementId } from '@/domain';

export type EditSection = 'basics' | 'photos' | 'about' | 'preferences';

/** Qué falta, en español natural, y dónde se arregla. */
export const REQUIREMENT_INFO: Record<RequirementId, { label: string; section: EditSection }> = {
  first_name: { label: 'Tu nombre', section: 'basics' },
  birth_date: { label: 'Tu fecha de nacimiento', section: 'basics' },
  city: { label: 'Tu ciudad', section: 'basics' },
  gender: { label: 'Tu género (privado)', section: 'basics' },
  photo: { label: 'Al menos una foto', section: 'photos' },
  preference_genders: { label: 'A quién te gustaría conocer (privado)', section: 'preferences' },
  bio: { label: 'Una breve descripción sobre ti', section: 'about' },
  occupation: { label: 'A qué te dedicas', section: 'about' },
  interests: { label: 'Al menos 3 intereses', section: 'about' },
  more_photos: { label: 'Una segunda foto', section: 'photos' },
};
