# Fase 10 — Reputación, niveles, insignias y ranking de Cupidos

Estado: ✅🧪 Implementada y probada (automatizado + Chromium emulado) — **pendiente de validación del propietario** (batería G1–G16 en el iPhone); **no aceptada** · Inicio: 2026-12-23 · Cierre de la implementación: 2026-12-24 (autorizada por el propietario con el encargo «Fase 10: ranking, niveles e insignias de Cupidos») · Commits: `1495890` (commit y push autorizados el 2026-12-24)
Contrato: [10](contracts/10-contract.md) · ADR: [0025](../decisions/0025-reputacion-niveles-insignias-y-ranking.md)

## Objetivo

Reconocer a los Cupidos que **aciertan** — recomendaciones que acaban en aceptación mutua y en conexiones que van a más — con una reputación calculada en el servidor, niveles, insignias y un ranking voluntario, sin premiar el volumen, sin exponer nada privado de las parejas recomendadas y sin adelantar recompensas (Fase 11).

> En cupii importa más acertar que recomendar mucho.

## Auditoría inicial (2026-12-23)

- Rama `claude/cupii-fase-1-dev-n21oq8`, árbol limpio, último commit `18d7a5c` (chat: origen rechazado del WebSocket). La Fase 9 tiene commit (`08d963c`, `455000e`, `18d7a5c`) pero sigue **pendiente de validación del propietario** (batería M1–M17 sin registro); la Fase 8 fue validada «suficientemente» al autorizar la 9. El encargo de la Fase 10 equivale a la autorización de empezarla.
- Coherencia código ↔ documentación: los módulos `identity`, `safety`, `profiles`, `photos`, `matchmaking`, `evaluations`, `connections`, `chat` y `moderation` existen con sus migraciones `0001`–`0009`. Sin discrepancias relevantes para esta fase.
- Datos reales para la reputación: `connection_evidence` (atribución `attr-1`: voto válido → oportunidad), `connection_opportunities` (`open|matched|closed` + `close_reason`), participaciones (`pending|interested|declined`), `matches`, `chat_messages.sender_side` (lado, sin id) y `connection_events` (outbox solo con ids). **No existía feedback** de las personas sobre la recomendación. No hay señales de dispositivo/IP por persona.
- «Mi impacto» (Fase 7) ya muestra agregados propios (votos, `fit`, parejas respaldadas, recomendaciones, conexiones).
- Línea base de pruebas registrada en la Fase 9: API 2088, app 1123/97 suites.

## Alcance

**Dentro:** reputación interna (`rep-1`), niveles (6) con histéresis, catálogo de insignias (`badges-1`, 11), ranking general voluntario, perfil público de reputación, evolución mensual, feedback voluntario sobre la recomendación en el detalle de la conexión, antiabuso, integración con restricciones de la Fase 8, auditoría (ledger), CLI de operación.

**Fuera (no implementado):** recompensas, premios, cupones, créditos, monedas, visibilidad, boosts, prioridad en recomendaciones, compra de posiciones, pagos, suscripciones, notificaciones de gamificación, rankings por ciudad/género/edad, fotos en el ranking, panel administrativo de reputación (solo CLI).

## Decisiones (ADR 0025)

Resumen; detalle y justificación en el ADR.

- Módulo nuevo `reputation`, último de la cadena; lee a los demás solo por fachadas `application/reputation_facts.py`; nadie lo importa.
- Unidad: contribución positiva = voto `fit` válido referenciado por `attr-1`. `no_fit` nunca cuenta.
- Valor de un acierto: 0,60 (match) + 0,25 (conversación recíproca, hecho booleano) + 0,075 por persona que responde «Sí, tenía sentido». Fallo = 0. Invalidada o sin decisiones = neutral.
- Puntuación interna = límite inferior de una Beta(1 + S, 4 + n − S) con z = 1,28; nunca visible. Sin decaimiento temporal.
- Niveles: Nuevo Cupido → Cupido en prácticas → Cupido destacado → Cupido experto → Cupido de confianza → Cupido referente. Ascenso inmediato; descenso tras 14 días sin sostener el nivel (margen 0,02); nunca por inactividad.
- Antiabuso: neutralización `close_contact`, `reciprocal_credit`, `person_concentration`; ≥ 3 anomalías abiertas ⇒ fuera del ranking «en revisión» (sin sanción automática). Congelado con `evaluate` denegado.
- Ranking voluntario (opt-in), con handle aleatorio, elegibilidad estricta, bandas de 0,02, posiciones compartidas, mínimo 5 elegibles, ejecuciones materializadas cada hora.

## Bloques de trabajo

| Bloque | Contenido | Responsable | Estado |
|---|---|---|---|
| 10A | Auditoría, diseño, dominio puro (`domain/*`) y pruebas unitarias, esquemas y rutas, ADR 0025, contrato | Orquestador | ✅ 🧪 |
| 10B | Backend: migración `0010_reputation`, fachadas, procesamiento, servicio, CLI, pruebas ([informe A](contracts/10-report-A.md)) | Subagente A | ✅ 🧪 |
| 10C | Móvil: tarjeta en Perfil, pantallas, feedback, repositorios, pruebas ([informe B](contracts/10-report-B.md)) | Subagente B | ✅ 🧪 |
| 10D | Integración, E2E en Chromium emulado, revisión independiente ([informe C](contracts/10-report-C.md)) y correcciones, documentación | Orquestador + subagente C (solo lectura) | ✅ 🧪 |

## Qué se ha construido

**Backend (`apps/api/src/cupid_api/modules/reputation/`)**
- `domain/`: `vocabulary`, `policy` (`rep-1`), `scoring` (clasificación de resultados, reglas antiabuso, puntuación conservadora), `levels` (histéresis, progreso en pasos del 5 %), `badges` (`badges-1`, 11 insignias), `ranking` (bandas, empates, elegibilidad, variación), `messages`. Puro y reprocesable.
- `application/`: `store` (bloqueo consultivo por Cupido, cola, ledger), `recompute` (recalcular un Cupido: estadísticas → nivel → insignias → anomalías → instantánea), `processing` (captura por cursores del outbox de conexiones, del chat y de las invalidaciones; cola `reputation_dirty`; barrido diario; ranking cada hora), `ranking` (ejecuciones materializadas, retención), `service` (lecturas de la API), `lifecycle` (eliminación de cuenta; oyente de restricciones de `safety`), `operator` (CLI), `context`, `errors`.
- `infrastructure/models.py` y migración **`0010_reputation`**: `cupid_reputation`, `reputation_badges`, `reputation_feedback`, `reputation_anomalies`, `reputation_dirty`, `reputation_cursors`, `reputation_snapshots`, `reputation_ledger` (solo inserción, trigger), `reputation_ranking_runs`, `reputation_ranking_entries`; índices parciales para los cursores en `chat_conversations.last_message_at` y `evaluations.invalidated_at`.
- Fachadas de solo lectura en otros módulos: `connections`, `chat` (conversación recíproca como `EXISTS` por lado; nunca lee `body`), `evaluations`, `profiles` → `application/reputation_facts.py`.
- Bucle en proceso (`REPUTATION_INTERVAL_SECONDS`, 60 por defecto; 0 lo desactiva) y CLI `make reputation-{process,reprocess,ranking,stats,anomalies,dismiss-anomaly,revoke-badge,purge}`.

**Endpoints (`/api/v1`, OpenAPI y tipos TS generados)**

| Método y ruta | Uso |
|---|---|
| `GET /cupid/reputation` | Nivel, progreso (fracción en pasos del 5 %), requisitos del siguiente nivel (ocultos solo como cumplido/pendiente), estadísticas visibles, insignias recientes, estado en el ranking, mensaje |
| `GET /cupid/reputation/history` | Evolución mensual (nivel y sello), sin puntuación |
| `PUT /cupid/reputation/ranking-participation` | Alta/baja voluntaria (idempotente; el alta rota el handle) |
| `GET /cupid/badges` | Catálogo con conseguidas (fecha) y progreso solo de métricas visibles |
| `GET /cupid/ranking?cursor&limit` | Clasificación paginada (cursor ligado a su ejecución), `me`, variación, «Nuevo» |
| `GET /cupid/ranking/{handle}` | Perfil público de un participante (404 uniforme) |
| `GET`/`PUT /matches/{id}/recommendation-feedback` | «¿Te pareció una buena recomendación?» (privado, uno por match y lado; capacidad `contact`, con límite por minuto de la política) |

**Móvil (`apps/mobile/src/`)**: `domain/reputation.ts`, `data/api/apiReputationRepository.ts`, `features/reputation/` (tarjeta en Perfil, «Mi reputación» con evolución, Insignias, Clasificación con podio y posición propia fija, Perfil público de Cupido sin fotos, pregunta de feedback en el detalle de la conexión), rutas `app/reputation/{index,badges,ranking}.tsx` y `app/cupid/[handle].tsx`. Sin repositorio mock: en la demo la sección no aparece.

## Revisión independiente (subagente C) y correcciones

| Hallazgo | Gravedad | Resolución |
|---|---|---|
| C-01 La barra de progreso incluía la fracción continua de los requisitos ocultos (conversaciones, calidad) | Alta | **Corregido**: los ocultos aportan 0 o 1. Prueba `test_hidden_requirements_do_not_move_the_progress_bar` |
| C-02 Si una persona recomendada elimina su cuenta, desaparecen chat, feedback y la oportunidad, y el valor cambia | Media | **Aceptado y documentado**: la eliminación de datos prevalece; el cambio es pequeño, diferido y no identifica a nadie |
| C-03 El cursor del ranking no estaba ligado a la ejecución | Media | **Corregido**: el cursor lleva el id de la ejecución; se conservan las ejecuciones de las últimas 24 h; ejecución purgada ⇒ 422 y se reinicia. Prueba `test_cursor_pins_its_run_across_a_rebuild` |
| C-04 Cursores por id o fecha pueden saltarse cambios confirmados fuera de orden | Media | **Mitigado y documentado**: el barrido diario los recoge (≤ 24 h). El ADR §7 se matiza: no se pierde ninguno *tras el barrido* |
| C-05 Un voto invalidado por fraude sin relación permitía revocar insignias perdidas por otras causas | Media | **Corregido**: solo se revoca si, contando esos votos, la insignia seguiría cumpliéndose (el fraude es la causa). Prueba `test_unrelated_fraud_does_not_revoke_a_badge_lost_for_other_reasons` |
| C-06 El recálculo en línea al leer hacía visible al instante chat y feedback | Media | **Corregido**: al leer solo se recalcula si no hay fila, cambia la congelación o la versión de política/catálogo; lo encolado espera al proceso asíncrono. Prueba `test_a_queued_change_is_not_applied_on_read` |
| C-07 Un match nuevo no reevalúa al momento las reglas antiabuso de la contraparte | Baja | Documentado (barrido diario) |
| C-08 La eliminación de cuenta no toma el bloqueo del Cupido | Baja | Documentado: las FK con `ON DELETE CASCADE` impiden filas huérfanas (la escritura concurrente falla y se reintenta); tomar el bloqueo dentro de la eliminación arriesgaba interbloqueos |
| C-09 Poner o quitar una restricción no marcaba al Cupido | Baja | **Corregido**: oyente `ReputationSafetyListener` encola al Cupido. Prueba `test_a_restriction_change_queues_the_cupid` |
| C-10 El barrido fallaba por el límite de parámetros con > ~21 800 Cupidos | Baja | **Corregido**: inserción por lotes de 5000 |
| C-11 Consultas completas cada 60 s sin índices | Baja | **Corregido**: índices parciales en `last_message_at` e `invalidated_at` (migración 0010; `alembic check` sin deriva) |
| C-12 Dentro de un empate, la lectura ordena por handle | Baja | Documentado: la posición es compartida; el orden interno de un empate es solo de presentación |
| C-13 La etiqueta accesible de una fila omitía variación, «Nuevo» e insignias | Baja | **Corregido** (prueba en `reputation.test.tsx`) |
| C-14 Un error de red oculta la pregunta de feedback sin reintento | Info | Documentado (vuelve al reabrir el detalle) |
| C-15 Ocultar bloqueos dejaba huecos en `total` | Info | **Corregido**: `total` no descuenta los bloqueos de quien mira (prueba actualizada) |
| C-16 `feedback_rate_per_minute` no se usaba | Info | **Corregido**: la ruta lee el límite de la política |

## Resultados reales (2026-12-24)

**Automatizado (entorno cloud, PostgreSQL 16 + PostGIS reales)**
- `ruff check`, `ruff format --check` (577 ficheros) y `mypy --strict` (564 ficheros): limpios.
- pytest de la API, suite completa con el código final: **2199 passed, 0 failed** (39 min 32 s).
- `tests/reputation/`: 103 pruebas (49 de dominio puro + 54 con PostgreSQL), todas en verde.
- `make contracts-check`: contratos y tipos TS al día.
- Móvil: ESLint, Prettier, `tsc` limpios; Jest **1167/1167** (101 suites); tras la pestaña «Ranking», **1170/1170**.
- `npx expo-doctor`: 19/20; el aviso es de parches de Expo publicados después del lockfile (`expo`, `expo-router`, `expo-linking`, `react-native-worklets`, `jest-expo`). **Preexistente**: esta fase no cambia dependencias; no se actualizan sin aprobación.

**Emulado (Chromium de escritorio con ventana/UA de móvil; no es Safari ni un iPhone)**
- `infra/e2e/phase10_app_browser.js` contra la API real sobre `cupid_e2e10` recién creada: **29/29**, repetido tras las correcciones. Match nacido de la segunda aceptación real, chat por ambos lados, procesamiento por la CLI, tarjeta, «Mi reputación», insignias, alta y baja, estado vacío honesto, feedback desde la app, 404 a terceros, ranking con 6 participantes y paginación, 422/404, 320×568 (podio, posición propia fija, perfil público sin fotos), iPad. El registro de la API no contiene el texto de los mensajes ni errores 500.
- Capturas en `docs/phases/screenshots/10/`.

**Dispositivo físico**: ⏳ pendiente (batería G1–G16 del README).

## Ajuste tras la primera revisión del propietario (2026-12-24)

A petición del propietario («que el ranking esté al nivel de lo demás en la barra de abajo; si eres Cupido es el aliciente»):
- Pestaña nueva **«Ranking»** (`app/(tabs)/reputation.tsx`, `TabName` `reputation`, icono trofeo) entre «Mensajes» y «Perfil», solo para cuentas con Cupido y nunca en la demo (`href: null` sin repositorio de reputación). Sustituye a la ruta apilada `app/reputation/index.tsx`; «Insignias», «Clasificación» y el perfil público siguen apilados.
- La pantalla es la raíz de la pestaña (sin «Atrás»), titulada «Ranking»: arriba «Tu posición» (si participa y tiene puesto, con la variación semanal) y la sección de clasificación sube justo después del nivel.
- La tarjeta del Perfil se mantiene; «Mi reputación» abre la pestaña.
- Pruebas: Jest 1170/1170 (nuevas: raíz de pestaña, posición destacada, cinco pestañas a 320 px); E2E emulada 30/30 (nueva comprobación de la pestaña a 320×568). Capturas `app-tab-ranking-320.png`, `app-tab-five-320.png`, `app-tab-ranking-iphone.png`.

## Limitaciones y deuda técnica

- Sin benchmark de volumen del recálculo ni del ranking (pendiente de la fase de rendimiento).
- Cambios confirmados fuera de orden: hasta 24 h de retraso (barrido diario); un alta en el ranking aparece en la siguiente ejecución (≤ 60 min).
- El recálculo diferido es del orden del intervalo del bucle (60 s): la mitigación principal frente a inferencias sigue siendo el umbral ≥ 3 y la ausencia de contadores.
- Una persona que elimina su cuenta cambia el valor de lo que se le recomendó (C-02, aceptado).
- Anomalías: solo CLI (`make reputation-anomalies` / `reputation-dismiss-anomaly`); sin panel administrativo.
- Coeficientes y umbrales sin calibrar con datos reales; cambiarlos exige una nueva versión de la política.
- Textos de motivación y nombres de niveles/insignias pendientes de revisión de producto.

## Cómo validar

1. Automatizado: `make check` (requiere `make services`).
2. Emulado: crear `cupid_e2e10` (PostGIS), `alembic upgrade head`, `python -m cupid_api.devtools.connections.scenario setup --yes --pre-accept Lucía`, levantar la API con `REPUTATION_INTERVAL_SECONDS=0` y la web exportada (`EXPO_PUBLIC_API_URL=http://localhost:8000 npx expo export --platform web`, servida en `:8081`), y `SYNTHETIC_PASSWORD=… node infra/e2e/phase10_app_browser.js`. El script usa `infra/e2e/phase10_seed.py` (solo acepta una BD local `cupid_e2e*`).
3. Dispositivo: batería G1–G16 del README.

## Registro

- **2026-12-23 · 10A.** Dominio puro y pruebas (48 en verde, ruff y mypy limpios); esquemas, rutas y esbozos de servicio; `make contracts` regenera los tipos TS. ADR 0025 y contrato 10. Subagentes A y B lanzados en paralelo con archivos exclusivos.
- **2026-12-23/24 · 10B y 10C.** Backend y móvil integrados (informes A y B); desviaciones del contrato revisadas y aceptadas.
- **2026-12-24 · 10D.** E2E emulado 29/29; revisión independiente C (16 hallazgos): 10 corregidos con prueba, 6 documentados o aceptados; E2E repetido 29/29; documentación cerrada. Commit `1495890` y push autorizados por el propietario. Pendiente: validación del propietario; no se empieza la Fase 11.
