# Calidad: pruebas, validaciones pendientes y avisos de seguridad

> Registro del **resultado real** de las verificaciones. Actualizar al cerrar cada fase.

## Fase 1C (cierre) — Pruebas ejecutadas (2026-12-07, entorno cloud, Chromium emulado)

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

## Fase 1C — Pruebas ejecutadas (2026-12-07, entorno de desarrollo cloud)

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

## Fase 1B — Pruebas ejecutadas (2026-12-07, entorno de desarrollo cloud)

| Ámbito | Comando | Resultado |
|---|---|---|
| Móvil lint/formato/tipos | `npx eslint src --max-warnings 0` · `npx prettier --check src` · `npx tsc --noEmit` | ✅ sin incidencias |
| Móvil pruebas | `npx jest` y `--runInBand` | ✅ **99/99**, 15 suites, sin procesos colgados |
| Móvil dependencias | `npx expo-doctor` | ✅ 20/20 |
| Móvil build web | `npx expo export --platform web` | ✅; servidor de desarrollo `expo start --web` sin errores |
| API | `make check-api` | ✅ Ruff, mypy estricto, pytest **26/26**; sin cambios en `apps/api` |
| Navegador (Playwright, **Chromium emulado**) | Recorrido completo en 8 perfiles: iPhone SE 320×568, Galaxy S9+ 320×658, Galaxy S8 360×740, iPhone SE3 375×667, iPhone 13 390×664, Pixel 7 412×839, iPhone 14 Pro Max 430×740, escritorio 1280×800 | ✅ en los 8 perfiles (detalle abajo) |

**Comprobaciones del recorrido, en los 8 perfiles:**
- botones de acción visibles sin scroll;
- arrastre con el ratón a la derecha: «1 evaluada · 1 flechazo»;
- dudas + saltar dan «2 evaluadas»; 2× deshacer vuelve a 1;
- 4 pulsaciones rápidas cuentan como 1;
- la hoja de perfil abre y se cierra con Escape;
- aceptar en Para ti muestra «Esperando su respuesta», sin la palabra «match»;
- las pestañas persisten tras recargar;
- sin scroll horizontal y 0 errores de consola.

Los textos fuera de la ventana que detecta el script son contenido desplazable o de pestañas ocultas, no recortes.

**Corregido durante la integración:**
- Al salir una tarjeta quedaba ~300 ms un hueco blanco. Ahora el par siguiente se ve debajo, inerte y oculto a lectores de pantalla; tiene una prueba de regresión.
- «Siguiente» del tutorial y las acciones de Para ti quedaban fuera de pantalla a 320×568: pasaron a barras fijas (`Screen.footer`).
- Error de hidratación #418 con `web.output: static`: se vuelve a `single` con plantilla (ADR 0006).
- Interruptor de color incorrecto en web.

**No comprobado (requiere el móvil del propietario):**
- Safari/WebKit real; Firefox no se ha probado.
- Gesto táctil frente al scroll vertical en iOS/Android; háptica; animaciones nativas con worklets.
- VoiceOver/TalkBack; tamaño de texto del sistema aumentado.
- Notch y zonas seguras reales.

En el contenedor solo está Chromium; no se instalan otros navegadores. «Emulado» significa ventana y agente de usuario de móvil en Chromium de escritorio, no un dispositivo.

**Limitaciones conocidas:**
- La tarjeta de fondo de la baraja es decorativa.
- «Reiniciar» la baraja conserva la actividad local.
- Descartar en Para ti no se deshace, aunque se puede aceptar después desde Revisadas.
- La página de Para ti vuelve a la primera propuesta al volver a montarse.
- Los retratos son ilustraciones; las fotos sintéticas con licencia están pendientes.
- En escritorio, la sombra de la tarjeta se ve algo marcada.

## Fase 1 — Pruebas ejecutadas (2026-12-05, entorno de desarrollo cloud)

| Ámbito | Comando | Resultado |
|---|---|---|
| API lint/formato | `make api-lint` | ✅ Ruff sin incidencias, 26 archivos formateados |
| API tipos | `make api-typecheck` | ✅ mypy estricto, 23 archivos sin errores |
| API pruebas | `make api-test` | ✅ 26/26 (PostgreSQL real: health, readiness 200/503, request-id, errores, OpenAPI, configuración, migraciones arriba/abajo) |
| API manual | `make api-dev` + `curl` | ✅ health 200, ready 200, `/docs` 200, 404 problem+json, ready **503** con la BD parada, logs JSON |
| Móvil lint/formato/tipos | `make check-mobile` | ✅ ESLint 0 avisos, Prettier OK, `tsc` estricto OK |
| Móvil pruebas | `npm test -- --ci` y `--runInBand` | ✅ 31/31 (8 suites), sin procesos colgados |
| Móvil build web | `npx expo export --platform web` | ✅ |
| Móvil dependencias | `npx expo-doctor` | ✅ 20/20 |
| Navegador (Playwright) | recorrido de las 4 pantallas | ✅ contador, cambio de pestañas por rol, persistencia tras recargar, sin errores de consola |
| Imagen Docker API (`Dockerfile` original) | `docker build apps/api` | ⚠️ **No verificable aquí**: el proxy TLS del entorno cloud provoca `invalid peer certificate: UnknownIssuer` en `uv sync`. Con la CA del proxy añadida (solo en una copia temporal, no versionada) la imagen se construyó, arrancó *healthy* y respondió 200. Se valida en el job `docker` de la CI y en Docker Desktop. |

## Pendiente de validación

- Fase 1: ejecución de la CI en GitHub ✅ (3 jobs en verde, commit `8d0d2c2`). Fase 1B: CI del commit de la Fase 1B en GitHub Actions (resultado en el informe de entrega).
- `docker compose up` con el `Dockerfile` original en una red normal (CI y Docker Desktop del propietario).
- Pruebas en dispositivo real con Expo Go (iOS/Android) — batería manual M1–M13 del README.
- Accesibilidad con lectores de pantalla (VoiceOver/TalkBack): no probada.

## Incidencias resueltas en la revisión

- **Jest «A worker process has failed to exit gracefully»**: las pruebas que enviaban una evaluación dejaban un temporizador de 5 min (`gcTime` por defecto de las *mutations* de TanStack Query). Con `--runInBand` la suite no terminaba nunca. Corregido en `src/test/utils.tsx` (`mutations.gcTime: Infinity` en el cliente de pruebas). No afecta a la app.
- `.gitattributes` fuerza finales de línea LF (evita que `entrypoint.sh` falle si se clona en Windows) y `COPY --chmod=0755` garantiza que sea ejecutable en la imagen.

## `npm audit` (apps/mobile) — clasificación

Resultado: **22 avisos, todos de gravedad moderada; 0 bajos, 0 altos, 0 críticos.** Los 22 paquetes listados derivan de **2 librerías raíz**:

| Librería raíz | Avisos (GHSA) | Llega a través de | ¿Se incluye en la app? | Aplicabilidad real |
|---|---|---|---|---|
| `glob` | GHSA-3g3m-2fjr-6pw4, GHSA-qxr8-q827-836c, GHSA-c6wh-w8c3-cv3g | `jest`, `jest-expo`, `babel-plugin-istanbul` (pruebas y cobertura) | No (solo herramientas de desarrollo) | Baja: los patrones los define el propio proyecto, no entradas de usuarios. |
| `minimatch` | GHSA-g3hv-75wg-m249 (ReDoS), GHSA-c859-jr93-m5j4 | `@expo/fingerprint` (CLI de Expo, tiempo de build) y herramientas de pruebas | No | Baja: se ejecuta en la máquina del desarrollador/CI con patrones propios. |

La «corrección» que propone `npm audit fix --force` es **bajar** `expo` a 52 y `jest-expo` a 56 (cambios de versión mayor que rompen el SDK 58). **Decisión:** no aplicar; no se fuerzan `overrides` sobre dependencias internas de Expo. Revisar en cada actualización de SDK (`npx expo install --check`) y antes de la beta (Fase 13).
