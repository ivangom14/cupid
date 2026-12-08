# Fase 1C — Refinamiento visual, perfiles sintéticos y fotos

**Estado:** ✅ Implementada · 🧪 Probada automáticamente (Chromium emulado) · ☁️ `be0f1a0` (inicial) y `83200a5` (cierre), 2026-12-07, CI en verde en ambos.
**Validación del propietario:** la batería C1–C18 no tiene resultado registrado. El 2026-12-08 el propietario indicó que las fases 1, 1B y 1C son la base para continuar y pidió la Fase 2.
**Fuentes:** CHANGELOG (dos entradas 1C), QUALITY, ROADMAP, [contrato 01C](contracts/01C-contract.md), [ADR 0007](../decisions/0007-perfiles-sinteticos-e-imagenes.md), [DEMO_CATALOG](../DEMO_CATALOG.md).

## Objetivo
Que cupii pareciera una app de citas moderna y profesional, con evaluación muy sencilla y perfiles de demostración creíbles.

## Alcance
Solo la app (local y simulada); backend sin cambios.

## Dependencias
Fase 1B.

## Funcionalidades implementadas
- **Cupido binario y definitivo:** «¡Flechazo!» / «No encajan»; sin dudas, saltos, motivos ni deshacer (cierre). Las parejas evaluadas no reaparecen tras recargar.
- **Tarjeta de pareja** a toda altura con fotos protagonistas, chispas por tipo sin repetir y sin km; `FlechazoMark` y animación de ~700 ms.
- **Fotos:** `ProfilePhoto` (único punto de carga, respaldo ilustrado), `PhotoGallery` (indicadores, toque por zonas, fundido), recorte por punto de interés sin deformar (`photoCrop.ts`).
- **Para ti:** galería, orden por apoyo, swipe, deshacer y recuperar.
- **Mi perfil:** Mi actividad como Cupido · Mis conexiones · Mis modos · Configuración.
- **Catálogo sintético:** 27 identidades ficticias, 17 parejas y 8 propuestas; 26 fotos sintéticas (IA) de 10 identidades con manifiesto y `npm run demo-photos:sync`.

## Módulos y archivos relevantes
`src/features/cupid/**`, `src/features/recommendations/**`, `src/features/profile/ProfileScreen.tsx`, `src/components/{ProfilePhoto,PhotoGallery,FlechazoMark,photoCrop}.ts(x)`, `src/data/mock/catalog/**`, `src/data/mock/photos.generated.ts`, `assets/demo-photos/**`, `scripts/sync-demo-photos.mjs`.

## Decisiones técnicas
[ADR 0007](../decisions/0007-perfiles-sinteticos-e-imagenes.md): decisión binaria, modelo `PublicProfile.photos`, catálogo sintético con datos de elegibilidad internos, triple guarda contra datos de demo en producción.

## Cambios en contratos de API · modelo de datos
API sin cambios. App: `EvaluationVerdict = 'fit' | 'no_fit'`; `PublicProfile.photos: ProfilePhoto[]` con `width`, `height`, `focus`, `faceSize`; se eliminan `retractEvaluation`/`retractVerdict`.

## Dependencias nuevas
Ninguna.

## Pruebas ejecutadas y resultados reales (cierre, 2026-12-07)
Jest **174/174** (22 suites), API 26/26, `expo-doctor` 20/20, `demo-photos:sync --check`, export web (14,0 MB con fotos); Playwright (Chromium emulado, UA de iPhone) en 10 tamaños de 320×568 a 430×932. Verificado de nuevo al iniciar la Fase 2 (2026-12-08): 174/174 y 26/26.

## Instrucciones de validación
Batería C1–C18 (anexo al final; sigue sirviendo como regresión de Cupido y Para ti).

## Limitaciones · deuda técnica
- Solo 10 de 27 identidades tienen fotos; licencia del modelo de IA de las fotos sin confirmar.
- Datos y fotos de demo excluidos solo en ejecución, no en compilación (antes de la beta).
- Sin pruebas en WebKit real, VoiceOver/TalkBack ni háptica.

## Impacto sobre fases posteriores
`ProfilePhoto`/`PhotoGallery`/`ProfileDetailSheet` son la base de la vista previa del perfil propio (Fase 2) y de los perfiles reales (Fase 4). El catálogo sintético define el vocabulario inicial de intereses y estilo de vida.

## Anexo — Registro detallado de pruebas (trasladado de QUALITY.md)

### Fase 1C (cierre) — Pruebas ejecutadas (2026-12-07, entorno cloud, Chromium emulado)

**Todas las pruebas son emuladas.** No hay pruebas en dispositivos físicos y WebKit no está instalado en el entorno.

| Comprobación | Resultado |
|---|---|
| `tsc --noEmit` · `eslint . --max-warnings 0` · `prettier --check .` | ✅ |
| Jest (app) | ✅ 174/174 en 22 suites (antes 140/20) |
| `demo-photos:sync --check` (26 fotos: dimensiones reales, `01` principal, sin duplicados ni URL) | ✅ |
| `expo-doctor` | ✅ 20/20 |
| Exportación web | ✅ JS 2 940 → 2 952 KB (+12 KB); imágenes +26 WebP (≈ 4 963 KB); total 9,0 → 14,0 MB |
| API: ruff · mypy · pytest (PostgreSQL real) | ✅ 26/26 (`apps/api`, `infra` y `.github` sin cambios) |

**Playwright (Chromium, táctil, UA de iPhone)** en 10 tamaños: 320×568, 320×658, 375×667, 375×812, 390×664, 390×844, 393×700, 393×852, 430×740 y 430×932. En todos:
- **Sin errores ni elementos problemáticos:** 0 errores de consola, 0 peticiones externas, sin scroll horizontal, sin fotos deformadas (proporción renderizada = natural) y sin fotos sin cargar.
- **Cupido, presentación:**
  - sin «Deshacer»; los dos botones son visibles;
  - las chispas se ven por encima de los botones y la baraja no necesita scroll (ni siquiera a 320×568);
  - las fotos ocupan el 67–85 % de la tarjeta (tras corregir el tope de proporción en las pantallas altas).
- **Cupido, votación:**
  - arrastrar a la derecha o a la izquierda cuenta una vez;
  - 4 pulsaciones rápidas cuentan una;
  - U y Ctrl+Z no hacen nada; ← funciona.
- **Cupido, perfil y persistencia:**
  - el perfil abierto no muestra km, y pasar sus fotos no vota;
  - al cerrarlo sigue la misma pareja;
  - tras recargar se mantiene el contador.
- **Tutorial:** sin «Deshacer», con los dos botones; practicar no guarda votos.
- **Para ti:**
  - tocar la galería no decide;
  - «Me interesa» → «Deshacer» devuelve la misma propuesta;
  - botones visibles y fotos sin deformar.
- **Animación de Flechazo** (fotogramas a 90, 250, 420, 620 y 900 ms): corazón → flecha que une las fotos y destello → salida → siguiente pareja.

**No verificado:** Safari/WebKit real, Expo Go, háptica, VoiceOver/TalkBack, texto grande del sistema, gesto táctil real frente a scroll, y rendimiento de carga en una red Tailscale real.

### Fase 1C — Pruebas ejecutadas (2026-12-07, entorno de desarrollo cloud)

| Ámbito | Comando | Resultado |
|---|---|---|
| Móvil: lint, formato y tipos | `npx eslint . --max-warnings 0` · `npx prettier --check .` · `npx tsc --noEmit` | ✅ sin incidencias |
| Móvil: pruebas (unitarias, integración de pantallas y regresión) | `npx jest` | ✅ **140/140** en 20 suites (antes 99 en 15) |
| Móvil: dependencias | `npx expo-doctor` | ✅ 20/20; sin dependencias nuevas |
| Móvil: build web | `npx expo export --platform web` | ✅ |
| Fotos de demo | `node scripts/sync-demo-photos.mjs --check` | ✅ sincronizado (0 fotos en disco) |
| API | `uv run pytest` (con PostgreSQL en Docker) | ✅ **26/26**; sin cambios en `apps/api`, `infra` ni `.github` |
| Navegador (Playwright, **Chromium emulado**) | 8 perfiles: 320×568, 320×658, 360×740, 375×667, 390×664, 412×839, 430×740 y 1280×800 | ✅ (detalle abajo) |

**Pruebas nuevas en Jest:**
- **Cupido:**
  - no aparecen dudas, saltos ni «¿Por qué?»;
  - votación binaria por botón, gesto y teclado;
  - deshacer funciona;
  - doble o triple pulsación, o botón + tecla, generan un solo envío;
  - las parejas evaluadas no reaparecen al volver a montar la pantalla;
  - los datos antiguos con `unsure` no cuentan;
  - la vista previa queda oculta a tecnologías de apoyo;
  - la celebración no bloquea.
- **Sesión:** ignora `unsure` y `skipped` antiguos sin convertirlos en votos; el deshacer es idempotente.
- **Para ti:**
  - orden por apoyo;
  - «Me interesa» y «Descartar» por botón y gesto;
  - deshacer y recuperar;
  - sin decisiones dobles;
  - «Esperando su respuesta» se muestra y nunca se habla de match.
- **Galería y perfil:**
  - indicadores, límites y respaldo ilustrado si una foto falla;
  - la distancia solo aparece con `showDistance`.
- **Mi perfil:**
  - sin dudas ni saltadas;
  - contadores coherentes con la sesión y con las propuestas aceptadas;
  - variantes por rol.
- **Datos:**
  - catálogo de 24 identidades (ids y nombres únicos, adultos, prompts de la lista);
  - elegibilidad mutua de los 14 pares y cobertura de escenarios;
  - motivos derivados de los datos;
  - manifiesto sincronizado;
  - guarda de producción;
  - aislamiento de imports de `data/mock`.

**Recorrido en navegador.** En los 8 perfiles, salvo que se indique:
- **Textos antiguos:** no aparecen dudas, saltos, «¿Por qué?» ni «Pareja N».
- **Visibilidad sin scroll:**
  - los botones Deshacer / No encajan / ¡Flechazo! se ven sin scroll;
  - «Chispas en común» queda por encima de los botones (la tarjeta cabe sin scroll en 320×658 y mayores);
  - a 320×568 la tarjeta se desplaza 17 px dentro de su área, pero los botones siguen visibles.
- **Votación:**
  - arrastrar con el ratón a la derecha y a la izquierda da 1→2 evaluadas;
  - 4 pulsaciones rápidas cuentan como 1;
  - deshacer y teclado (←) funcionan.
- **Perfil individual:**
  - el de Cupido no muestra distancia;
  - al cerrarlo sigue la misma pareja.
- **Recarga:** se mantienen el contador y la pareja actual.
- **Para ti:**
  - el apoyo comunitario y los botones se ven sin scroll;
  - swipe → «Esperando su respuesta», y Deshacer la devuelve a Nuevas;
  - 3 pulsaciones rápidas de «Descartar» cuentan como 1;
  - el perfil completo muestra «a N km de ti»;
  - no queda el mensaje antiguo «La encontrarás en Revisadas».
- **Mi perfil:** no aparecen Dudas, Saltadas ni «Mi impacto».
- **Global:** sin scroll horizontal y 0 errores de consola.
- **Cobertura:** el bloque Para ti / Revisadas / Perfil se repitió con un script aparte en 320×568, 390×664 y escritorio. En el primer script fallaba por un selector que tomaba el «Deshacer» de la pestaña Cupido inactiva, que en web está marcada `inert` (no es un fallo de la app).

**Corregido durante la integración:**
- En Para ti, la foto 4:5 dejaba el nombre y los motivos fuera de la pantalla. Ahora la altura se ajusta al alto visible (`Screen.onViewportHeight`).
- El indicador «Demo» de la cabecera de Cupido quedaba solo en una segunda línea.
- En Para ti el indicador «Demo» aparecía duplicado sobre la foto.

**WebKit:** no disponible. El contenedor solo tiene Chromium, y no se instalan navegadores adicionales. Por eso **no se ha probado Safari/WebKit**.

**No comprobado (requiere el móvil del propietario):**
- Safari real de iPhone y Expo Go;
- gesto táctil frente al scroll vertical; la galería táctil;
- háptica y animación nativa;
- VoiceOver/TalkBack y texto grande del sistema;
- notch y zonas seguras reales.

**Limitaciones conocidas:**
- **Fotos:** no hay fotos fotorrealistas (pendientes de generar); el respaldo ilustrado se ve en todas partes.
- **Para ti:**
  - sin atajos de teclado: la pantalla no sabe si su pestaña está activa;
  - la foto puede encogerse ligeramente si la ventana cambia de tamaño.
- **Tamaños pequeños:** en 320×568 las fotos de la pareja son pequeñas, porque se prioriza ver los chips y los botones.
- **Datos de demo:** siguen en el bundle; aún no se excluyen en compilación.

### Anexo — Batería de pruebas manuales (Fase 1C, cierre)

| # | Pasos | Resultado esperado |
|---|---|---|
| C1 | Abrir por primera vez → «Ambas cosas» | Tutorial de una pantalla: tarjeta de práctica que se mece, «← Desliza →», **los mismos dos botones** que Cupido, «Omitir»; sin «Deshacer» |
| C2 | Practicar en el tutorial (gesto y botones) → «Empezar» | La práctica no cuenta: Cupido empieza en «0 evaluadas» |
| C3 | Cupido, vertical | Tarjeta hasta casi los botones, **fotos fotorrealistas** protagonistas (Lucía · Hugo), «Nombre, edad» y ciudad legibles, nº de fotos arriba, chispas por tipo; **sin scroll** y sin hueco vacío |
| C4 | Comprobar la barra | Solo ✕ «No encajan» y «¡Flechazo!» (más grande, coral, nuevo símbolo); no existe «Deshacer»; no aparecen «¿Por qué?», dudas, saltar ni apellidos |
| C5 | Arrastrar a la derecha / pulsar ¡Flechazo! | El corazón crece, una flecha une las fotos, destello y sale la tarjeta (< 1 s); la siguiente pareja ya responde; nunca dice «match» |
| C6 | Arrastrar a la izquierda / ✕ | «No encajan»; cuenta como evaluada, no como flechazo |
| C7 | Arrastrar poco y soltar; deslizar en vertical | La tarjeta vuelve; no cuenta |
| C8 | Pulsar ¡Flechazo! 3-4 veces muy rápido | Una sola evaluación |
| C9 | Tocar una foto → pasar fotos tocando los laterales → cerrar | Perfil con 2 o 3 fotos e indicadores exactos, caras visibles, sin deformar; sin distancia; al cerrar, misma pareja y mismo contador |
| C10 | Evaluar 2 parejas y recargar | El contador se mantiene y no reaparecen |
| C11 | Ir a Perfil | Cifras iguales a Cupido; «Flechazos enviados» con el nuevo símbolo |
| C12 | Para ti | Javier (2 fotos) primero; «N Cupidos creen que encajáis»; nombre legible sobre la foto; botones visibles |
| C13 | Tocar los lados de la foto | Cambia la foto (fundido suave); no decide |
| C14 | Arrastrar a la derecha / izquierda | Me interesa / Descartar con aviso y **«Deshacer»** (se mantiene en Para ti) |
| C15 | Deshacer y Revisadas → «Recuperar» | Vuelve a Nuevas; miniatura con la cara centrada; nunca dice match |
| C16 | «Ver perfil completo» desde Para ti | Muestra «A unos N km de ti» |
| C17 | Girar a horizontal o ampliar/encoger la barra de Safari | La tarjeta se reajusta sin solaparse con los botones |
| C18 | Ajustes → texto grande / reducir movimiento | Textos legibles (scroll permitido, botones visibles); Flechazo solo con fundido del corazón |
