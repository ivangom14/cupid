# Contrato de trabajo — Fase 1C (refinamiento visual y funcional)

Documento para el orquestador y los subagentes. **Histórico:** la Fase 1C está implementada y subida; el estado vive en README. El estado y los resultados van en README, QUALITY y CHANGELOG.

## Alcance

- **Modo Cupido binario:**
  - solo «¡Flechazo!» (derecha) y «No encajan» (izquierda), más deshacer;
  - se eliminan «Tengo dudas», «Saltar» y «¿Por qué? (opcional)».
- **Tarjeta de pareja:**
  - fotos más grandes y solo el nombre de pila;
  - 1–2 intereses propios por persona sin repetir las «Chispas»;
  - se puede votar sin scroll.
- **Perfiles sintéticos:**
  - catálogo de 24 identidades ficticias, con manifiesto de fotos y prompts;
  - las fotos no se generan en esta sesión (sin herramienta adecuada); se usan los retratos ilustrados como respaldo.
- **«Para ti»:**
  - galería, apoyo comunitario destacado y orden por apoyo;
  - swipe derecha = «Me interesa», izquierda = «Descartar»;
  - deshacer, y recuperar las descartadas.
- **Perfil individual:** galería con indicadores, menos tarjetas, botón de cerrar que no tapa el contenido y sin distancias ambiguas.
- **Mi perfil:** Mi actividad como Cupido · Mis conexiones · Mis modos · Configuración. Sin dudas ni saltos.
- **Sin cambios en:** backend, autenticación, chat y almacenamiento externo.

## Contratos ya implementados por el orquestador (no modificar sin avisar)

- **`@/domain` (`types.ts`):**
  - `EvaluationVerdict = 'fit' | 'no_fit'`.
  - `EvaluationInput { pairId; verdict }`, sin `reasons`. `AffinityReason`, `REASON_LABELS` y `applicableReasons` ya no existen.
  - `ProfilePhoto { id; source: {uri} | number; alt; width?; height? }`.
  - `PublicProfile.photos: ProfilePhoto[]`, que puede estar vacío. `portraits` sigue siendo el respaldo ilustrado.
  - `displayName` = solo el nombre de pila.
  - `distanceKm` solo tiene sentido en «Para ti».
- **`@/domain` (`affinity.ts`):**
  - `sparksForPair(pair)`: «Chispas en común», máximo 4.
  - `highlightsFor(person, other)`: hasta 2 intereses propios no compartidos.
  - `reasonsForRecommendation(me, other)`: motivos derivados de los datos, sin porcentajes.
- **`@/domain` (`labels.ts`):** `VERDICT_LABELS` = `{ fit: '¡Flechazo!', no_fit: 'No encajan' }`.
- **`@/session` (`useSession()`):**
  - `activity: { evaluated, fit, noFit }`;
  - `verdicts: Record<pairId, verdict>` (persistidos);
  - `recordVerdict` y `retractVerdict`.
  - Ya no existen `recordSkip` ni `retractSkip`.
  - Los datos antiguos `unsure`/`skipped` se ignoran al leer; no se convierten en votos negativos.
- **`@/data/repositories`:** `RecommendationRepository.respond(id, 'accepted' | 'dismissed' | 'pending')`. `pending` sirve para deshacer.
- **`@/lib`:**
  - `resolveSwipe(...) → 'right' | 'left' | null`;
  - `useSwipeCard({ width, onSwipe(direction), testID })` → `{ pan, cardStyle, rightStamp, leftStamp, animateOut(direction, done), enter(instant?), hide, wasDragged }`;
  - `swipeTouchAction`.
  - Lo usan Cupido y «Para ti». No modificarlo: si hace falta un cambio, avisar al orquestador.
- **`@/components`:**
  - `ProfilePhoto({ profile, index, radius, crop, style })`: es el único punto de carga de fotos, con respaldo ilustrado si falla o no hay foto.
  - `mediaCount(profile)`.
  - `Icon`: se han añadido `heart`, `images-outline`, `arrow-undo-outline`, `hourglass-outline`, `shield-checkmark-outline`, etc. Si hace falta otro, pedirlo.
- **`@/design` (tokens):**
  - `colors.onPhoto`, `onPhotoMuted`, `scrimTopStrong`, `galleryDot`, `galleryDotActive` y `photoChip`;
  - `motion.flechazo { arrow, burst, hold }`, `motion.gallery`;
  - `PHOTO_ASPECT` (4/5) y `GALLERY_INDICATOR_HEIGHT`.
  - Se han eliminado `verdictColors.unsure` y `verdictColors.skip`, y las tonalidades `unsure`/`skip` de `IconButton`.

## Archivos exclusivos por subagente

| Subagente | Archivos | No tocar |
|---|---|---|
| **A — Datos y catálogo** | `src/data/**` · `assets/demo-photos/**` · `scripts/**` · `package.json` (solo el script `demo-photos:sync`) · `docs/DEMO_CATALOG.md` | resto |
| **B — Modo Cupido y tutorial** | `src/features/cupid/**` · `src/features/onboarding/**` · `src/components/FlechazoMark.tsx` · `src/components/IconButton.tsx` | resto |
| **C — Para ti y perfil individual** | `src/features/recommendations/**` · `src/components/ProfileDetailSheet.tsx` · `src/components/PhotoGallery.tsx` · `src/components/components.test.tsx` · nuevos `src/components/PhotoGallery.test.tsx` y `ProfileDetailSheet.test.tsx` | resto |
| **D — Mi perfil** | `src/features/profile/**` · `src/components/StatTile.tsx` | resto |
| Orquestador | dominio, sesión, lib, tokens, `components/index.ts`, `Icon.tsx`, `ProfilePhoto.tsx`, documentación general, QA con Playwright | — |

## Reglas comunes

- UI en español.
  - Sin colores, tamaños ni espaciados literales: usar `@/design`.
  - Todo el texto con `AppText`.
  - Botones con etiqueta accesible y un significado que no dependa solo del color.
- Las acciones principales van en el `footer` de `Screen`, visibles a 320×568.
- Hay que respetar `useReducedMotion` / `useDuration`.
  - Para la vibración, usar `haptic()` de `@/lib`.
- «¡Flechazo!» y «Me interesa» nunca son un match. Los datos sintéticos siempre van etiquetados (Demo / Perfil ficticio).
- Las pantallas nunca importan `@/data/mock`.
- Comprobación al terminar: `npx tsc --noEmit`, `npx eslint <tus archivos>`, `npx prettier --check <tus archivos>` y `npx jest <tus carpetas>`.
  - Informar de los resultados reales.
  - Los errores de tipos fuera de tus archivos pueden ser de otro subagente en curso: no los corrijas, menciónalos.
- Prohibido:
  - hacer commit, push o instalar dependencias;
  - tocar `apps/api`, `infra` o `.github`.
