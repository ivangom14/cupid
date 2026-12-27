# R2 — Implementación de la dirección «Verbena» (bloque 1: fundamentos y Cupido)

**Estado:** 🛠 🧪 bloque 1 implementado (2026-12-27) · Chromium emulado + Jest · pendiente de tu validación visual · bloques 2+ pendientes.

## Objetivo
Llevar a la app real la dirección elegida en [R1](R1-redesign-proposal.md): **Verbena con fondo Lavanda**, las tarjetas de pareja tipo polaroid y la ficha de persona nueva, sin tocar la API, la BD ni las reglas de negocio.

## Alcance del bloque 1 (hecho)
- **Tokens** (`apps/mobile/src/design/tokens.ts`): paleta Verbena (mandarina, ciruela, lavanda, lila, limón); mismos nombres semánticos con valores nuevos; nuevos `primaryInk`, `onStrong`, `nightSoft`, `lilac`/`onLilac`, `stroke`, `strokes` y sombras de pegatina (`sticker`, `stickerPressed`, `stickerCorner`). `onPrimary` pasa a ciruela (texto sobre mandarina); los usos que significaban «blanco sobre oscuro/peligro/foto» pasan a `onStrong`. Texto e iconos de marca sobre claro usan `primaryInk`; focos de campos, `stroke`.
- **Componentes:** `Button` (pegatina en `primary`/`accent`/`secondary`), `TabBar` (dock ciruela flotante, píldora mandarina activa, insignia limón), `Chip` neutro lila, `FlechazoMark` (tonos), `Logo` en tinta, `AppText` (tonos `onStrong`, `onLilac`; `primary`/`accent` ⇒ `primaryInk`).
- **Cupido:** `ActionBar` con dos veredictos anchos tipo pegatina (mismos `testID` y etiquetas); `PairCard` con dos polaroids giradas, cinta, «Ver perfil» y conector limón; chispas lila/blanco.
- **Ficha** (`ProfileDetailSheet`): rediseño visual completo y, en Cupido, pestañas de la pareja, «N chispas con …», «Ver a …» y veredicto en el pie (`CupidScreen` y `AssignmentScreen`): votar cierra la ficha y registra **un** voto definitivo (sin deshacer; la baraja sigue sin votar con la ficha abierta).
- Documentación: [DESIGN_SYSTEM §3 y §7.5](../DESIGN_SYSTEM.md).

## Decisiones
- Se conservan las claves de los tokens para migrar por capas; los colores antiguos quedan en `palette` solo para los retratos ilustrados.
- La mandarina nunca lleva texto blanco (3,1:1): `onPrimary` = ciruela (5,5:1).
- Las chispas en común no llevan borde (en web el borde provocaba solapes en filas con `flexWrap`).
- Fotos 2 y 3 en polaroid dentro de la ficha: decorativas y ocultas a lectores de pantalla (la galería ya las anuncia).

## Pruebas (reales)
- `make check-mobile`: ESLint ✅, `tsc` ✅, Jest **109 suites / 1291 pruebas** ✅ (3 nuevas: pestañas y chispas de la ficha, ficha sin pareja, voto desde la ficha). El aviso «A worker process has failed to exit gracefully» ya aparecía antes de estos cambios.
- Prettier ✅. API y BD sin cambios (no se ejecutó `check-api`).
- Visual: export web (`EXPO_PUBLIC_APP_ENV=development EXPO_PUBLIC_DATA_SOURCE=mock`) en Chromium 390×844 emulado: bienvenida, alta de perfil, tutorial, Cupido, ficha (desplazamiento completo), voto desde la ficha (contador 1 evaluada), animación de «¡Flechazo!» y Perfil; 0 errores de página. **No** probado en Safari/WebKit, iOS ni Android, ni las pantallas de «Para ti», chat, notificaciones y ranking en cuenta real (solo cambian por tokens).

## Validación manual
1. `make mobile-web` (o `cd apps/mobile && npx expo start --web`), «Probar la demo sin cuenta» → «Ser Cupido».
2. Cupido: dos polaroids giradas con cinta; botones «No encajan» / «¡Flechazo!» con borde y sombra de tinta.
3. Toca una foto: ficha con pestañas Lucía/Hugo, chispas en común, bloques de color; vota desde el pie y comprueba que avanza una sola pareja y no hay «Deshacer».
4. Revisa a 320×568 que el pie sigue visible.

## Pendiente (bloques siguientes, sin empezar)
- Bloque 2: «Para ti» (tarjeta de persona, sello comunitario), conexión y chat (burbujas), notificaciones, perfil «Tú» y estados (vacío, error, carga).
- Bloque 3: set de iconos propio (sustituir Ionicons) y revisión de movimiento.
- Requieren ADR/aprobación antes de implementarse (PROPUESTA §9): rondas de Cupido con final, firma voluntaria de Cupidos en la revelación, invitaciones y equipo de Cupidos, «Rondas en grupo».
