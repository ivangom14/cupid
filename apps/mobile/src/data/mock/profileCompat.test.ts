import { labelToInterestId, labelToLifestyleId } from '@/domain';

import { identities, me } from './fixtures';

// Compatibilidad: todo interés y estilo de vida del catálogo sintético existe, con la misma
// etiqueta, en el catálogo del perfil propio (contrato Fase 2 §2.1 y §2.2).
describe('synthetic catalog vs profile catalog', () => {
  it('has every synthetic interest label in the profile catalog', () => {
    const missing = new Set<string>();
    for (const identity of [...identities, me]) {
      for (const label of identity.interests) {
        if (!labelToInterestId(label)) missing.add(label);
      }
    }
    expect([...missing]).toEqual([]);
  });

  it('has every synthetic lifestyle label in the profile catalog', () => {
    const missing = new Set<string>();
    for (const identity of identities) {
      for (const label of identity.lifestyle) {
        if (!labelToLifestyleId(label)) missing.add(label);
      }
    }
    expect([...missing]).toEqual([]);
  });
});
