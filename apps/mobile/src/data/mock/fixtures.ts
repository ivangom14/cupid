import type { PublicProfile } from '@/domain';

import { identities } from './catalog/identities';
import { me, pairs, recommendations } from './catalog/scenarios';

// Datos sintéticos de desarrollo: el catálogo completo está en `./catalog` y documentado en
// docs/DEMO_CATALOG.md. Solo los usan los repositorios mock; nunca deben llegar a producción.

export { identities, me, pairs, recommendations };

/** Todos los perfiles públicos que aparecen en pares o recomendaciones (sin duplicados). */
export const allProfiles: PublicProfile[] = [
  ...new Map(
    [...pairs.flatMap((p) => [p.first, p.second]), ...recommendations.map((r) => r.profile)].map(
      (p) => [p.id, p] as const,
    ),
  ).values(),
];
