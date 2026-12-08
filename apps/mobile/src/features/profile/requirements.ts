import type { RequirementId } from '@/domain';

export type EditSection = 'basics' | 'photos' | 'about' | 'intent' | 'preferences' | 'prompts';

/** Qué falta, en español natural, y dónde se arregla. */
export const REQUIREMENT_INFO: Record<RequirementId, { label: string; section: EditSection }> = {
  first_name: { label: 'Tu nombre', section: 'basics' },
  birth_date: { label: 'Tu fecha de nacimiento', section: 'basics' },
  city: { label: 'Tu ciudad', section: 'basics' },
  gender: { label: 'Tu género (privado)', section: 'basics' },
  photo: { label: 'Al menos una foto', section: 'photos' },
  intent: { label: 'Qué buscas', section: 'intent' },
  preference_genders: { label: 'A quién te gustaría conocer (privado)', section: 'preferences' },
  bio: { label: 'Una breve descripción sobre ti', section: 'about' },
  interests: { label: 'Al menos 3 intereses', section: 'about' },
  prompts: { label: 'Responder una pregunta', section: 'prompts' },
  more_photos: { label: 'Una segunda foto', section: 'photos' },
  lifestyle: { label: 'Algo de tu estilo de vida', section: 'about' },
};
