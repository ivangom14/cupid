# Fase 1B — Rediseño UX/UI e interacciones locales

**Estado:** ✅ Implementada · 🧪 Probada automáticamente (Chromium emulado) · 👤 Validada por el propietario en Safari de iPhone · ☁️ `150c9a5` (2026-12-07), CI en verde.
**Fuentes:** CHANGELOG (Fase 1B), QUALITY, ROADMAP, [contrato 01B](contracts/01B-contract.md), [ADR 0006](../decisions/0006-interaccion-gestos-retratos-y-web.md).

## Objetivo
Que la app pareciera un producto social moderno y que evaluar parejas fuera rápido y divertido.

## Alcance
Solo interfaz e interacciones locales; backend sin cambios.

## Dependencias
Fase 1.

## Funcionalidades implementadas
- Identidad visual (violeta, crema, coral, lima; Bricolage Grotesque + Plus Jakarta Sans; logo `cupii`) y [DESIGN_SYSTEM](../DESIGN_SYSTEM.md).
- Componentes reutilizables (`AppText`, `Button`, `IconButton`, `Chip`, `Card`, `Screen` con `footer`, `ScreenHeader`, `ToggleRow`, `StatTile`, `ProfileDetailSheet`, `TabBar`, estados vacío/error/carga…).
- Bienvenida con 3 modos y aviso 18+; tutorial de swipe saltable.
- Cupido con swipe de la pareja completa (gesto, botones, teclado, ratón), «¡Flechazo!» (no es match), dudas/saltar/motivos (retirados en la 1C) y deshacer (retirado en el cierre 1C).
- Para ti con tarjeta grande, apoyo comunitario explicado (no es probabilidad), Revisadas; Perfil social con modos independientes.

## Módulos y archivos relevantes
`apps/mobile/src/components/**`, `src/design/tokens.ts`, `src/features/{cupid,recommendations,profile,onboarding}`, `src/lib/{swipe,useSwipeCard,motion,haptics}.ts`, `src/session/SessionProvider.tsx`, `public/index.html`.

## Decisiones técnicas
[ADR 0006](../decisions/0006-interaccion-gestos-retratos-y-web.md): RNGH 3 + Reanimated 4, retratos SVG, `web.output: single` con plantilla (`100dvh`, `viewport-fit=cover`).

## Cambios en contratos de API · modelo de datos
Ninguno en la API. Persistencia local: `cupii.roles.v1`, `cupii.activity.v1`, `cupii.onboarding.v1`, `cupii.demo.recommendations.v1`.

## Dependencias nuevas
`react-native-gesture-handler`, `react-native-reanimated`, `react-native-worklets`, `react-native-svg`, `expo-haptics`, `expo-asset`, `@expo-google-fonts/bricolage-grotesque`, `@expo-google-fonts/plus-jakarta-sans` (justificación en CHANGELOG).

## Pruebas ejecutadas y resultados reales (2026-12-07)
Jest **99/99** (15 suites), API 26/26, `expo-doctor` 20/20, export web; Playwright (Chromium emulado) en 8 resoluciones de 320×568 a 1280×800. No probado: WebKit real, VoiceOver/TalkBack, háptica.

## Limitaciones · deuda técnica (heredadas por la 1C)
Retratos ilustrados en lugar de fotos; Para ti vuelve a la primera propuesta al remontarse.

## Impacto sobre fases posteriores
`Screen.footer` (acciones visibles a 320×568), lógica de swipe pura y bloqueo síncrono contra votos duplicados, que la 1C reutiliza.

## Anexo — Registro detallado de pruebas (trasladado de QUALITY.md)

### Fase 1B — Pruebas ejecutadas (2026-12-07, entorno de desarrollo cloud)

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

