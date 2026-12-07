import type { PortraitSpec, ProfilePhoto } from '@/domain';

/** Retratos ilustrados de ejemplo para la bienvenida y el tutorial (personas ficticias; no vienen del repositorio de datos). */
export const DEMO_PEOPLE: readonly {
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
