# R1 — Propuesta de rediseño UX/UI integral (exploración de diseño)

**Estado:** ✅ prototipo y propuesta entregados · 🧪 revisado en Chromium (Playwright, emulado) · **decisión del propietario (2026-12-27): B · Verbena con fondo Lavanda**, polaroids en Cupido y ficha nueva · **no modifica la app real** (la implementación es la fase R2).

## Objetivo
Evaluar críticamente el diseño actual, proponer tres direcciones artísticas completas, recomendar una y entregar un **prototipo navegable de alta fidelidad** para decidir con una experiencia real.

## Alcance (y fuera de alcance)
- Dentro: prototipo independiente en `prototypes/redesign/` (sin dependencias), documento [PROPUESTA.md](../../prototypes/redesign/PROPUESTA.md), capturas reales de la app actual, sistema de diseño de cada dirección y priorización.
- Fuera (por instrucción): cambios en `apps/mobile`, `apps/api`, BD, dependencias de la app, commits, pushes y cambios de rama.

## Entregables
| Entregable | Dónde |
|---|---|
| Evaluación crítica, investigación visual, 3 direcciones, recomendación, rediseño por pantalla, sistema definitivo y priorización | [PROPUESTA.md](../../prototypes/redesign/PROPUESTA.md) (también en el prototipo, vista «Documento») |
| Prototipo navegable (14 pantallas × 3 direcciones + versión actual) | `prototypes/redesign/` · `npm run dev` → http://127.0.0.1:5180 |
| Comparación actual ↔ propuesta | Vista «Actual vs. nueva» (capturas en `prototypes/redesign/assets/current/`) |
| Tokens de cada dirección | `prototypes/redesign/src/directions.js` y vista «Sistema» |

## Decisiones (propuestas, pendientes de aprobación)
- **Recomendada: B · Verbena** (mandarina = marca = «¡Flechazo!», ciruela, lila; Bricolage + Plus Jakarta). Alternativas: A · Sobremesa (editorial) y C · Nocturna (oscura).
- Cambios que **requerirían aprobación o ADR** antes de implementarse: color de Flechazo compartido con la marca (DESIGN_SYSTEM §3), Ranking dentro de «Tú» (4 pestañas), rondas de 5 parejas, firma voluntaria de Cupidos en la revelación, invitaciones/equipo de Cupidos. Ver PROPUESTA §9.
- Se respetan todas las reglas vigentes de la UI (binario sin deshacer en Cupido, sin distancias ni apellidos en Cupido, sin porcentajes, sin confeti ni «Enviar mensaje» en la celebración, texto plano en el chat, sin «escribiendo»).

## Dependencias nuevas
Ninguna en la app. El prototipo incluye fuentes OFL descargadas de Google Fonts (Fraunces, Instrument Sans, Unbounded, Manrope, más Bricolage Grotesque y Plus Jakarta Sans) en `prototypes/redesign/assets/fonts/` (≈ 390 KB).

## Revisión 1 (feedback del propietario, 2026-12-27)
- **Fondo de Verbena:** Horchata no convence. Se añaden 5 fondos intercambiables en vivo (panel «Fondo de Verbena» de la barra lateral; parámetro `bg` del hash): Horchata, Hueso, Arena, **Lavanda (recomendado)** y Salvia. Fuente: `verbenaGrounds` en `src/directions.js`.
- **Tarjeta de pareja de Cupido en Verbena:** se adopta el estilo de Sobremesa (dos polaroids sueltas y torcidas), con cinta, borde de tinta y sombra sólida propios de Verbena.
- **Ficha de persona:** rediseñada (todas las direcciones) para que no sea monótona: pestañas para comparar a las dos personas, foto grande, cita en bloque noche, chispas en común resaltadas, fotos en polaroid intercaladas con las preguntas en bloques de color y el veredicto en el pie (binario, sin deshacer).
- Comprobado en Chromium emulado: los 5 fondos en Cupido, la ficha en A/B/C con desplazamiento, cambio de pestaña y voto desde la ficha (animación y avance de pareja); 0 errores de consola.

## Pruebas ejecutadas y resultados reales
- **Capturas de la app actual:** export web existente (`apps/mobile/dist`, 2026-12-24) servido en local y recorrido con Playwright en modo demo (bienvenida, modo, asistente, tutorial, Cupido, animación, «Para ti», perfil, mensajes, detalle) + capturas reales de las Fases 9–12 (chat, notificaciones, reputación, recompensas, celebración).
- **Prototipo (Chromium emulado, Playwright):** 14 pantallas × 3 direcciones renderizadas y revisadas visualmente; recorrido completo (Empezar → modo → 5 votos con botones y arrastre → fin de ronda → invitar → «Para ti» con galería y «Me interesa» → simulación → revelación → conexión → rompehielos → envío y respuesta en el chat), vistas de comparación, tres direcciones, sistema y documento; **0 errores de consola**. Vista móvil a 390 px comprobada.
- **No probado:** Safari/iOS real ni dispositivos físicos; lectores de pantalla.

## Instrucciones de validación
1. `cd prototypes/redesign && npm run dev` y abrir http://127.0.0.1:5180.
2. Cambiar de dirección (barra superior o teclas 1–4) y comprobar que la pantalla y el estado se conservan.
3. Vista «Actual vs. nueva» en Inicio, Cupido, «Para ti», Revelación, Chat, Tú y Notificaciones.
4. Vista «3 direcciones» en Cupido y Revelación.
5. Leer «Documento» §0, §3 y §8 y decidir la dirección.

## Limitaciones
- Las fotos de demo son sintéticas con licencia del modelo **pendiente de confirmar**: el prototipo es solo para revisión interna.
- El informe de 26 apps citado en el encargo no está en el repositorio; la investigación se basa en la Fase 1B y en conocimiento público (PROPUESTA §2).
- El export web usado para las capturas es del 2026-12-24 (anterior al commit de la Fase 13, que no cambia la UI de esas pantallas).

## Tareas pendientes
- ~~Tú: elegir dirección~~ → **Verbena + Lavanda** (2026-12-27). Siguen pendientes de aprobación los cambios de reglas de PROPUESTA §9 (rondas, firma de Cupidos, invitaciones): no se implementan sin ADR.
- Después: fase de migración visual por capas (PROPUESTA §10), con ADR para rondas, firma de Cupidos e invitaciones.
