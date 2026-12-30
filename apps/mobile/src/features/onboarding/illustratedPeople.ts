import type { PortraitSpec, ProfilePhoto } from '@/domain';

/** Personajes ilustrados de la bienvenida y del tutorial: dibujos vectoriales, nunca usuarios ni perfiles (no vienen de ningún repositorio de datos). */
export const ILLUSTRATED_PEOPLE: readonly {
  name: string;
  spec: PortraitSpec;
  /** Ilustraciones: sin fotos (los ejemplos nunca usan fotos reales ni sintéticas). */
  photos: ProfilePhoto[];
}[] = [
  {
    name: 'Alba',
    photos: [],
    spec: {
      seed: 3,
      skin: 1,
      hair: 'wavy',
      hairColor: 1,
      outfit: 1,
      accessory: 'earrings',
      backdrop: 0,
    },
  },
  {
    name: 'Dani',
    photos: [],
    spec: {
      seed: 8,
      skin: 3,
      hair: 'short',
      hairColor: 0,
      outfit: 0,
      accessory: 'glasses',
      backdrop: 2,
    },
  },
];
