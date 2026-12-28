import { PROFILE_CATALOG, migrateInterestIds } from '@/domain';

import { identities, me } from './fixtures';

// Compatibilidad: todo interés del catálogo sintético existe, con la misma etiqueta, en el
// catálogo del perfil propio.
describe('synthetic catalog vs profile catalog', () => {
  it('has every synthetic interest label in the profile catalog', () => {
    const known = new Set(PROFILE_CATALOG.interests.map((i) => i.label));
    const missing = [...identities, me].flatMap((i) => i.interests.filter((x) => !known.has(x)));
    expect(missing).toEqual([]);
  });

  it('translates old interest ids, drops unknown ones, deduplicates and keeps five', () => {
    expect(migrateInterestIds(['hiking', 'birdwatching', 'dogs', 'indie_film', 'sport'])).toEqual([
      'nature',
      'film_series',
      'sport',
    ]);
    expect(migrateInterestIds(['wine', 'yoga', 'books', 'gadgets', 'karaoke', 'museums'])).toEqual([
      'food',
      'sport',
      'reading',
      'technology',
      'plans',
    ]);
    expect(migrateInterestIds('music')).toEqual([]);
  });
});
