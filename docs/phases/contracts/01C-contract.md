# Contrato de trabajo — Cierre de la Fase 1C (fotos reales y pulido)

Documento para el orquestador y los subagentes. **Histórico:** el cierre de la 1C está implementado; el estado vive en README; los resultados, en QUALITY y CHANGELOG.

## Alcance
- **Fotos:** 26 fotos sintéticas (IA, externas) de 10 identidades ficticias en `assets/demo-photos/<id>/NN.webp`. `01` es siempre la principal y el resto va en orden. Ya están optimizadas (≤ 285 KB).
  - 7 identidades ya existen: alvaro, diego, hugo, javier, lucia, nuria, rocio.
  - 3 son nuevas: irene, marcos, sara.
- **Cupido:**
  - la tarjeta ocupa toda la altura disponible, con fotos protagonistas (≈ 65–70 % de la tarjeta);
  - solo dos botones («No encajan» y «¡Flechazo!»): **sin Deshacer** en ningún sitio de Cupido;
  - nuevo símbolo y nueva animación de Flechazo;
  - chispas más compactas y distinguidas por tipo.
- **Tutorial:** más compacto, con los dos botones reales y el nuevo símbolo, sin «Deshacer».
- **Fotos en todas las pantallas:**
  - recorte por punto de interés (sin deformar);
  - miniaturas centradas en la cara;
  - galería con un número variable de fotos.
- **Sin cambios en:** backend, autenticación, lógica de elegibilidad/matchmaking, ni el «Deshacer» de «Para ti».

## Contratos ya implementados por el orquestador (no modificar sin avisar)
- **`@/domain`:**
  - `ProfilePhoto` amplía `{ width?, height?, focus?: {x, y} (0–1, centro de la cara), faceSize? (ancho de la cara / ancho de la foto) }`.
  - `sparksForPair`: orden intención → aficiones (máx. 2) → hábito → objetivo → cercanía. Sin repetidos. La cercanía es «Viven cerca», sin km. `AffinitySpark.kind` ∈ `interest | intent | lifestyle | goal | nearby | plan`.
- **`@/session`:** ya no existe `retractVerdict`. Los votos de Cupido son definitivos.
- **`@/data/repositories`:** ya no existe `CupidRepository.retractEvaluation`. Se eliminó también del mock.
- **`@/components`:**
  - `FlechazoMark({ size, tone: 'onLight' | 'onAccent' | 'onNight', heartColor?, arrowColor?, sparkColor?, sparkle? })`;
  - `FLECHAZO_PATHS` (`heart`, `shaft`, `head`, `feathers[]`, `spark`; viewBox 48), para animar piezas sueltas.
  - Las props antiguas `color` / `accentColor` ya no existen.
- **Metadatos de las fotos** (dimensiones, foco y tamaño de cara detectados con OpenCV y revisados a mano): ver la tabla del subagente A.

## Archivos exclusivos por subagente
| Subagente | Archivos | No tocar |
|---|---|---|
| **A — Datos, catálogo y fotos** | `src/data/**` · `assets/demo-photos/**` · `scripts/**` · `docs/DEMO_CATALOG.md` | resto |
| **B — Cupido y tutorial** | `src/features/cupid/**` · `src/features/onboarding/**` · `src/components/IconButton.tsx` | resto |
| **C — Presentación de fotos** | `src/components/ProfilePhoto.tsx` (+test) · `PhotoGallery.tsx` (+test) · `ProfileDetailSheet.tsx` (+test) · `Portrait.tsx` · `src/features/recommendations/**` | resto |
| Orquestador | dominio, sesión, lib, tokens, `FlechazoMark`, `components/index.ts`, `Icon.tsx`, `features/profile/**`, documentación general, QA con Playwright | — |

## Reglas comunes
- **UI en español:**
  - nada de colores, tamaños ni espaciados literales: todo sale de `@/design`;
  - texto siempre con `AppText`;
  - etiquetas accesibles en todo lo interactivo.
- **Movimiento:** respetar `useReducedMotion` / `useDuration`. La vibración, con `haptic()`.
- «¡Flechazo!» y «Me interesa» nunca son un match. Los datos sintéticos van etiquetados.
- Las pantallas no importan `@/data/mock`.
- No se usan llamadas de red para las fotos de la demo: solo `require` local.
- **Comprobación al terminar:** `npx tsc --noEmit`, `npx eslint <tus archivos>`, `npx prettier --check <tus archivos>` y `npx jest <tus carpetas>`.
  - Informar de los resultados reales.
  - Los errores de tipos fuera de tus archivos pueden ser de otro subagente: menciónalos sin corregirlos.
- **Prohibido:**
  - hacer commit o push;
  - instalar dependencias;
  - tocar `apps/api`, `infra` o `.github`.
