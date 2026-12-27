# R2 — Implementación de la dirección «Verbena» (bloques 1–3)

**Estado:** 🛠 🧪 bloques 1, 2 y 3 implementados (2026-12-27) · Chromium emulado + Jest · pendiente de tu validación visual.

## Objetivo
Llevar a la app real la dirección elegida en [R1](R1-redesign-proposal.md): **Verbena con fondo Lavanda**, las tarjetas de pareja tipo polaroid y la ficha de persona nueva, sin tocar la API, la BD ni las reglas de negocio.

## Alcance del bloque 1 (hecho)
- **Tokens** (`apps/mobile/src/design/tokens.ts`): paleta Verbena (mandarina, ciruela, lavanda, lila, limón); mismos nombres semánticos con valores nuevos; nuevos `primaryInk`, `onStrong`, `nightSoft`, `lilac`/`onLilac`, `stroke`, `strokes` y sombras de pegatina (`sticker`, `stickerPressed`, `stickerCorner`). `onPrimary` pasa a ciruela (texto sobre mandarina); los usos que significaban «blanco sobre oscuro/peligro/foto» pasan a `onStrong`. Texto e iconos de marca sobre claro usan `primaryInk`; focos de campos, `stroke`.
- **Componentes:** `Button` (pegatina en `primary`/`accent`/`secondary`), `TabBar` (dock ciruela flotante, píldora mandarina activa, insignia limón), `Chip` neutro lila, `FlechazoMark` (tonos), `Logo` en tinta, `AppText` (tonos `onStrong`, `onLilac`; `primary`/`accent` ⇒ `primaryInk`).
- **Cupido:** `ActionBar` con dos veredictos anchos tipo pegatina (mismos `testID` y etiquetas); `PairCard` con dos polaroids giradas, cinta, «Ver perfil» y conector limón; chispas lila/blanco.
- **Ficha** (`ProfileDetailSheet`): rediseño visual completo y, en Cupido, pestañas de la pareja, «N chispas con …», «Ver a …» y veredicto en el pie (`CupidScreen` y `AssignmentScreen`): votar cierra la ficha y registra **un** voto definitivo (sin deshacer; la baraja sigue sin votar con la ficha abierta).
- Documentación: [DESIGN_SYSTEM §3 y §7.5](../DESIGN_SYSTEM.md).

## Alcance del bloque 2 (hecho)
- **«Para ti»** (`RecommendationCard`, `RecommendationsScreen`): foto con borde de tinta; sello comunitario como pegatina lila girada (`FlechazoMark` `onLight` en el origen comunitario); sellos del gesto «Me interesa»/«Descartar» con borde y giro; «En común» en bloque lila; «Ver perfil completo» `secondary`; segmentos Nuevas/Revisadas con la opción activa en ciruela. «Deshacer» de «Para ti» sin cambios.
- **Conexión:** `MatchMoment` con anillos mandarina/limón alrededor de las dos fotos (sin «Enviar mensaje» en la celebración, como antes); `ConnectionDetailScreen` con foto enmarcada y confirmación en lila.
- **Chat:** burbujas propias en mandarina con texto ciruela y recibidas en blanco con filo de tinta (radio `lg`); `Composer` con campo redondeado. Texto plano, sin indicadores nuevos.
- **Notificaciones:** filas no leídas con filo de tinta; icono en disco lila.
- **Perfil «Tú»:** cabecera en bloque noche con avatar con anillo mandarina; «Editar» en `accent`; avisos en lila.
- **Estados:** `EmptyState` con la ilustración en un disco lila de pegatina; `ErrorState` en tarjeta blanca con filo y disco de aviso; `LoadingState` con esqueleto lila/lavanda; `Card` con radio `xl` y sin sombra.

## Alcance del bloque 3 (hecho)
- **Iconos propios** (`components/iconPaths.ts` + `Icon.tsx` con `react-native-svg`, ya instalado): rejilla de 24, trazo redondeado de 1,9; los nombres sin `-outline` rellenan las formas marcadas (pestañas activas). Se conservan los nombres de icono anteriores, así que ninguna pantalla cambia. `@expo/vector-icons` ya no se importa en `src/` (la dependencia sigue en `package.json`; retirarla es una limpieza aparte).
- **Movimiento:** `durations.base` 250 → 260 ms; el resto de curvas y la reducción de movimiento (`useReducedMotion`) sin cambios.

## Decisiones
- Se conservan las claves de los tokens para migrar por capas; los colores antiguos quedan en `palette` solo para los retratos ilustrados.
- La mandarina nunca lleva texto blanco (3,1:1): `onPrimary` = ciruela (5,5:1).
- Las chispas en común no llevan borde (en web el borde provocaba solapes en filas con `flexWrap`).
- Fotos 2 y 3 en polaroid dentro de la ficha: decorativas y ocultas a lectores de pantalla (la galería ya las anuncia).

## Pruebas (reales) — bloques 2 y 3
- `make check-mobile`: ESLint ✅, Prettier ✅, `tsc` ✅, Jest **110 suites / 1293 pruebas** ✅ (nueva `Icon.test.tsx`: todos los glifos se dibujan; variante sólida rellena y `-outline` hueca).
- Visual (Chromium 390×844 emulado, demo «Ambas cosas»): Cupido, «Para ti», Mensajes (vacío), Perfil, Conexiones y Notificaciones (vacíos de la demo); 0 errores de página. **No** probado: Safari/WebKit, iOS, Android, ni chat, celebración y detalle de conexión con datos reales (en la demo no hay matches).

## Pruebas (reales) — bloque 1
- `make check-mobile`: ESLint ✅, `tsc` ✅, Jest **109 suites / 1291 pruebas** ✅ (3 nuevas: pestañas y chispas de la ficha, ficha sin pareja, voto desde la ficha). El aviso «A worker process has failed to exit gracefully» ya aparecía antes de estos cambios.
- Prettier ✅. API y BD sin cambios (no se ejecutó `check-api`).
- Visual: export web (`EXPO_PUBLIC_APP_ENV=development EXPO_PUBLIC_DATA_SOURCE=mock`) en Chromium 390×844 emulado: bienvenida, alta de perfil, tutorial, Cupido, ficha (desplazamiento completo), voto desde la ficha (contador 1 evaluada), animación de «¡Flechazo!» y Perfil; 0 errores de página. **No** probado en Safari/WebKit, iOS ni Android, ni las pantallas de «Para ti», chat, notificaciones y ranking en cuenta real (solo cambian por tokens).

## Validación manual
1. `make mobile-web` (o `cd apps/mobile && npx expo start --web`), «Probar la demo sin cuenta» → «Ser Cupido».
2. Cupido: dos polaroids giradas con cinta; botones «No encajan» / «¡Flechazo!» con borde y sombra de tinta.
3. Toca una foto: ficha con pestañas Lucía/Hugo, chispas en común, bloques de color; vota desde el pie y comprueba que avanza una sola pareja y no hay «Deshacer».
4. Revisa a 320×568 que el pie sigue visible.

5. Bloques 2–3: «Para ti» (sello lila, «En común» en lila), Perfil (cabecera noche), Mensajes y Notificaciones vacíos (disco lila) e iconos nuevos en la barra inferior (rellenos al estar activos). Con cuenta real y un match: celebración, detalle de la conexión y burbujas del chat.

## Pendiente
- Tu validación visual de los bloques 1–3 (y en un teléfono real).
- Opcional: retirar `@expo/vector-icons` de `package.json` si nada más lo usa.
- Requieren ADR/aprobación antes de implementarse (PROPUESTA §9): rondas de Cupido con final, firma voluntaria de Cupidos en la revelación, invitaciones y equipo de Cupidos, «Rondas en grupo».
