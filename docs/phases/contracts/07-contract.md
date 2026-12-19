# Contrato de trabajo — Fase 7 (recomendaciones comunitarias, aceptación mutua y matches)

Orquestador: escribe este contrato y el esqueleto (migración `0007`, modelos, dominio, esquemas, rutas, puertas entre módulos y revalidación); después integra y valida. Decisiones: [ADR 0019](../../decisions/0019-oportunidades-de-conexion-y-recomendaciones.md) y [ADR 0020](../../decisions/0020-decisiones-matches-y-conexiones.md). **Léelos antes de empezar.**

## 0. Reglas comunes

- Lee CLAUDE.md, este contrato y los ADR 0016–0020. **Solo** tocas tus archivos exclusivos (§8). Si necesitas un cambio fuera, explícalo en tu informe (no lo hagas).
- Python: Ruff + `mypy --strict` + pytest contra PostgreSQL real (`cupid_test` en `localhost:5432`, ya migrada a `0007`; nunca SQLite). Ejecuta solo tus pruebas y las relacionadas (`uv run pytest -q tests/connections/...`); la suite completa la ejecuta el orquestador. TS: ESLint + Prettier + `tsc` + Jest.
- No inventes resultados: informa de lo que ejecutaste de verdad (comando y resultado). No hagas commit ni push. No borres volúmenes ni bases.
- Identidad solo del token (`require_ready_account`). Nunca `X-Dev-User-Id` ni ids de cuenta enviados por el cliente.
- Las firmas del esqueleto son el contrato: impleméntalas sin cambiarlas (si es imprescindible, justifícalo en el informe).
- Informe final **breve** en `docs/phases/contracts/07-report-<X>.md`: archivos, decisiones, desviaciones, pruebas reales, pendientes. Devuelve al orquestador un resumen de ≤ 25 líneas.

## 1. Vocabulario y reglas de producto (no negociables)

- **Tres decisiones**: algoritmo (pareja compatible, Fase 5) → comunidad (respaldo, Fase 6) → **cada persona** (Fase 7). Solo la aceptación de ambas crea un match. Una recomendación, una aceptación individual o un Flechazo **no** son un match. Ningún proceso automático acepta por nadie.
- **Oportunidad** = recomendación compartida de una pareja en un ciclo respaldado (`connection_opportunities`). **Participación** = la recomendación de una persona (`connection_participants`); su `id` es el identificador público.
- Estados: oportunidad `open` → `matched` | `closed(expired|declined|invalidated)`; participación `pending` → `interested` | `declined` (vuelta a `pending` solo por `undo`/`withdraw`/`recover`). Reglas puras en `connections/domain/rules.py` (ya implementadas).
- **Privacidad**:
  - Nunca se devuelve ni se usa para ordenar la decisión de la otra persona, si la vio, ni nada derivado.
  - Un rechazo no cierra la oportunidad antes de tiempo.
  - Nada de «le gustas», «te han rechazado» ni contadores de interesados.
  - Errores y respuestas idénticos con independencia de lo que haya hecho la otra persona.
- Sin porcentajes, sin número de Flechazos ni de Cupidos en la app, sin intenciones sentimentales, sin distancias. Vocabulario: «Me interesa» / «Descartar»; match = «¡Habéis conectado!».
- La celebración de match solo existe si el servidor creó el match.

## 2. Esqueleto existente (orquestador; no lo cambies salvo §8)

| Archivo | Contenido |
|---|---|
| `migrations/versions/0007_connections.py` | Tablas `connection_opportunities`, `connection_participants`, `matches`, `connection_evidence`, `connection_operations`, `connection_events` + `matchmaking_pairs.recommendation_lock` |
| `connections/infrastructure/models.py` | Modelos (restricciones e índices: ver el fichero) |
| `connections/domain/policy.py` | `RecommendationPolicy` (`rec-1`), presets `default` / `small-community` |
| `connections/domain/rules.py` | Enums, `decide`, `can_revert`, `both_interested`, `close_reason`, `lock_after_close`, `expires_at`, `rank_key` |
| `connections/application/context.py`, `errors.py`, `events.py` (`emit`), `safety.py` (`can_connect[_many]`), `views.py`, `media.py` (`ConnectionMediaSigner`) | Base común |
| `connections/application/revalidation.py` | `lock_opportunities`, `participants_of`, `check_opportunities`, `close_opportunity`, `close_failed` |
| `matchmaking/application/connection_hooks.py` | `pair_states`, `validate_members`, `validate_pairs`, `shared_sparks`, `lock_pair_rows`, `set_recommendation_lock` |
| `evaluations/application/support_queries.py` | + `cycle_support`, `supported_pairs_of` |
| `connections/presentation/schemas.py`, `routers.py`, `errors.py` | API completa (rutas ya llaman a las funciones de A y B) |
| `connections/bootstrap.py`, `main.py`, `api/v1/router.py` | Cableado; bucle periódico `run_generation` + `expire_due` |
| `tests/connections/conftest.py` | Banco de pruebas (`bed`, `make_bed`) |

**Orden de bloqueo** (evita interbloqueos): fila de oportunidad (`FOR UPDATE`, por id) → participaciones → match → fila de `matchmaking_pairs` (solo vía `connection_hooks`). Nunca bloquees candidatos de `matchmaking` desde `connections`. Los ayudantes de pruebas existentes: `tests/evaluations/helpers.py` (`one_pair`, `cupids`, `vote_new`…), `tests/matchmaking/helpers.py`.

## 3. API (ya en `routers.py`; `/api/v1`)

| Método y ruta | Función | Notas |
|---|---|---|
| `GET /recommendations?limit=1..10` | `feed.build_feed` → `mapping.to_feed` | `eligibility` + `items` (pendientes ordenadas) + `reviewed` + `hasMore` + `pendingCelebrations` |
| `GET /recommendations/{id}` | `feed.get_recommendation` | 404 ajena o desconocida; 410 `recommendation_expired` / `recommendation_unavailable` |
| `POST /recommendations/{id}/view` | `feed.confirm_view` | `viewed_at` idempotente (solo métricas) |
| `POST /recommendations/{id}/decision` `{decision, operationId}` | `decisions.decide` | 201 / 200 `replayed`; 409 `decision_conflict` / `operation_id_reused` / `already_matched`; 410 |
| `POST /recommendations/{id}/undo\|withdraw\|recover` `{operationId}` | `decisions.revert` | 409 `undo_not_allowed` / `already_matched`; 410 |
| `GET /connections/operations/{operationId}` | `decisions.receipt_of_operation` | 404 `operation_not_found` (para decisiones y finalización de match) |
| `GET /matches?cursor&limit` | `matches.list_matches` | Solo activos y accesibles; `celebrate` |
| `GET /matches/{id}` | `matches.get_match` | `person` solo si accesible; `status` `active\|ended\|unavailable`; `chat.available=false` |
| `POST /matches/{id}/celebrated` | `matches.mark_celebrated` | 204 idempotente |
| `POST /matches/{id}/end` `{operationId}` | `matches.end_match` | Idempotente; nunca dice quién |
| `GET /cupid/impact` | `impact.cupid_impact` | 403 `cupid_role_required` |
| `GET /media/connections/{kind}/{handle}/{side}/{pos}/{variant}?exp&sig` | `serving.serve_connection_photo` | Sin autenticación; misma 404 para todo fallo |

Límites por minuto ya puestos en las rutas.

## 4. Subagente A — Motor de recomendaciones (7B)

1. **`generation.py`**:
   - `run_generation`: candado consultivo `GENERATION_LOCK_NAMESPACE`; recorre `supported_pairs()` por cursor en lotes de `policy.generation_batch`; ordena cada lote por equilibrio de exposición (`max(abiertas de A, abiertas de B)` asc); **una transacción corta por pareja**.
   - `generate_for_account` (perezosa, con `supported_pairs_of`, tope `lazy_generation_limit`, savepoints).
   - Una función interna común `_generate_one` aplica los requisitos del ADR 0019 §3 en vivo:
     - `pair_states` (activa, `recommendation_lock IS NULL`, ciclo vigente igual al respaldado);
     - sin match entre las dos cuentas; sin oportunidad abierta; sin oportunidad previa con un rechazo vigente (`close_reason='declined'`);
     - `validate_members`, `can_connect` y topes (`max_pending_per_person`, `max_open_per_person`; aplazar ⇒ `deferred_caps`).
   - Crea en una transacción: la oportunidad (instantánea del respaldo desde `cycle_support`, versiones, `available_at=now`, `expires_at`), las 2 participaciones, la evidencia (`contributing_evaluations` del ciclo, una fila por Cupido, solo votos válidos), `set_recommendation_lock('recommended')` y los eventos `recommendation_created` y `contribution_recorded`.
   - `IntegrityError` por las restricciones únicas ⇒ se omite sin romper (idempotente y concurrente).
2. **`expiry.py` `expire_due`**: bloquea las vencidas en orden y llama a `close_opportunity(…, CloseReason.EXPIRED)`.
3. **`feed.py`**:
   - `build_feed`:
     - elegibilidad de quien pide, desde `profiles.application` (`ready` / `not_seeking` / `consent_required` / `profile_incomplete`); si no es `ready`, sin generación y listas vacías;
     - `generate_for_account`, `expire_due(account_id=…)`;
     - bloquea y revalida las oportunidades abiertas de la persona (`check_opportunities` + `close_failed`);
     - `items` = participaciones `pending` ordenadas con `rank_key` (`RankInput` con las chispas de `shared_sparks`) hasta `limit`, con `delivered_at`; `reviewed` = decididas en oportunidades abiertas;
     - `can_undo`/`can_withdraw`/`can_recover` con `can_revert`; `pending_celebrations` con `matches.pending_celebrations` (de B; hasta entonces, 0 en tus pruebas, mediante un parche).
   - `get_recommendation` y `confirm_view` sobre la participación propia (ajena ⇒ `recommendation_not_found`; caducada ⇒ `recommendation_expired`; invalidada o cerrada ⇒ `recommendation_unavailable`, en `matched` también `unavailable`).
4. **Bloqueo de la pareja en otros módulos**: excluye `recommendation_lock IS NOT NULL` en `matchmaking/application/assignment.py::_selection_filter` y en la apertura de ciclos de `evaluations/application/cycles.py` (`sweep_cycles`: no abre ciclo en parejas bloqueadas).
5. **`stats.py`, `reconcile.py` y `cli.py`** (`python -m cupid_api.modules.connections.cli generate|expire|stats|reconcile [--fix]|purge`):
   - `stats`: el embudo de §7 con denominadores separados;
   - `reconcile`: parejas respaldadas y válidas sin oportunidad, bloqueos huérfanos, oportunidades `matched` sin match, participaciones ≠ 2, evidencias de votos inválidos (informativo); con `--fix`, crea las que faltan por `_generate_one` y libera bloqueos huérfanos;
   - `purge`: operaciones y eventos más viejos que la retención.
   - Objetivos `make connections-{generate,expire,stats,reconcile,purge}` en el Makefile.
6. **Simulación** `devtools/connections/simulate.py` (pura, sintética, sin BD), con su informe en `docs/connections/simulations.md`:
   - modela todo el ciclo: candidatos → parejas → Cupidos → votos (política `sup-1`) → respaldo → oportunidades con topes y TTL → decisiones (tasas de aceptación, rechazo y no respuesta, actividad semanal) → matches → atribución;
   - escenarios: pocos Cupidos, pocos candidatos, preferencias restrictivas, usuarios semanales, topes 5/10/20 y TTL 7/14/30;
   - métricas del §36 del enunciado (incluida la distribución de oportunidades por persona: Gini/p90);
   - deja claro que son hipótesis sintéticas, no previsiones;
   - objetivo `make connections-simulate`.
7. **Pruebas** (`tests/connections/test_engine_*.py`, `tests/connections/domain/test_rules.py` y `test_policy.py`):
   - pareja respaldada / sin respaldo / invalidada; consentimiento retirado; preferencias recíprocas rotas; ciclo distinto;
   - duplicados e idempotencia (dos generaciones concurrentes ⇒ 1 oportunidad); bilateralidad (2 participaciones, ids distintos);
   - topes y aplazamiento; memoria de rechazo; nada tras un match; caducidad (`declined` frente a `expired`, bloqueo de la pareja);
   - orden sin dependencia de la otra persona (misma posición si la otra aceptó o rechazó);
   - recuperación tras fallos (respaldo existente sin oportunidad ⇒ `run_generation` la crea);
   - exclusión de parejas bloqueadas en asignaciones y ciclos.

## 5. Subagente B — Decisiones, matches, atribución y ciclo de vida (7C)

1. **`decisions.py`**:
   - `decide`:
     - operación idempotente (`connection_operations`: mismo `operationId` con la misma petición ⇒ resultado guardado y `replayed`; con otra ⇒ `operation_id_reused`);
     - bloquea la oportunidad de la participación propia (ajena ⇒ 404), revalida (`check_opportunities`; si falla, `close_failed` + commit + 410) y aplica `rules.decide` (`REPLAYED` ⇒ 200 sin cambios; `CONFLICT` ⇒ `decision_conflict`);
     - registra `decided_at` y el evento `decision_recorded`;
     - si `both_interested` ⇒ crea el match en la misma transacción (`UNIQUE` como red; `ON CONFLICT DO NOTHING` + relectura), pone la oportunidad en `matched`, el bloqueo en `matched` y emite `match_created`;
     - todo en una transacción, con el resultado guardado en la operación.
   - `revert`: `can_revert` con `is_latest_decision` (la decisión más reciente de esa cuenta entre sus oportunidades abiertas); con match ⇒ `already_matched` (+`matchId`); suma `reversals` y, si toca, `recoveries`.
   - `receipt_of_operation`.
2. **`matches.py`, `authorization.py` y `impact.py`**:
   - `authorize_match(session, account_id, match_id, now) -> AuthorizedMatch` es el punto central para el futuro chat: miembro (si no, 404), estado y accesibilidad en vivo (`active` + `can_connect`) y estado público (`restricted` ⇒ `unavailable`).
   - `list_matches` (solo accesibles; cursor por `(created_at, id)`), `get_match`, `end_match` (unilateral e idempotente, `ended_by` interno, evento `match_ended`), `mark_celebrated`, `pending_celebrations`.
   - `cupid_impact`:
     - evaluadas y Flechazos de `evaluations.application.activity.totals`;
     - parejas respaldadas con Flechazo propio (consulta nueva en `evaluations` permitida: añade `cupid_supported_pairs(session, cupid_id)` a `evaluations/application/support_queries.py` **al final del fichero**);
     - recomendaciones y conexiones desde `connection_evidence` (decisión `fit` + `JOIN evaluations status='valid'`; conexiones = oportunidad `matched` con match existente, en cualquier estado).
3. **`lifecycle.py`** (ADR 0020 §9):
   - cuenta eliminada:
     - oportunidades abiertas ⇒ cerrar y **borrar** las no emparejadas (con participaciones y evidencias);
     - matches ⇒ `unavailable` (`account_deleted`) y evento;
     - borrar participaciones de la persona, su evidencia como Cupido y sus operaciones;
   - consentimiento `sensitive_profile_data` retirado ⇒ cerrar sus oportunidades abiertas (`invalidated`) y finalizar sus matches activos (`consent_withdrawn`).
4. **`serving.py`**: comprueba firma y ventana primero (sin BD); después, en BD:
   - recomendación: participación existente, oportunidad abierta y sin caducar, ambas cuentas activas, foto `ready` del **otro** en esa posición;
   - match: `active`, ambas cuentas activas, foto del miembro `side`;
   - `max_age` = mínimo del tiempo restante.
5. **`presentation/mapping.py`**:
   - proyección en vivo con `profiles.application.matchmaking_facts.public_views_many` y `photos.application.queries.ready_photo_refs_many`;
   - URL con `ctx.signer` (`exp` limitado por `opportunity.expires_at`);
   - chispas con la etiqueta `nearby` reescrita a «Vivís cerca» (la ve uno de los dos);
   - `MatchSummary.person.photo` = foto principal; en recomendaciones `side=other`, en matches `low`/`high` según quién sea la otra persona.
6. **Pruebas** (`tests/connections/test_decisions*.py`, `test_matches*.py`, `test_impact.py`, `test_lifecycle.py`, `test_media.py`, `test_api_*.py`), con PostgreSQL real; para crear oportunidades usa una fábrica propia `tests/connections/factory.py` que pase por `generation._generate_one` cuando A lo tenga (mientras tanto puede insertar filas equivalentes, marcadas como fixture de prueba):
   - aceptación sola (sin match), dos aceptaciones (1 match), simultáneas con `asyncio.gather` en sesiones distintas (1 match), aceptación + rechazo (0);
   - retirada concurrente con aceptación (orden transaccional); doble petición, reintento y respuesta perdida (operación);
   - `decision_conflict`, undo/withdraw/recover con sus límites, recomendación ajena (404 idéntica);
   - cuenta deshabilitada durante la creación (match no accesible), eliminada, consentimiento retirado;
   - finalización (la otra persona no ve quién), celebración única;
   - impacto (Cupido positivo, votos posteriores fuera, sin duplicados, invalidación por fraude que lo baja);
   - fotos (caducada, finalizada, deshabilitada, otra firma o superficie ⇒ 404);
   - forma del JSON sin campos prohibidos (`gender`, `email`, `birthDate`, `distance`, `fits`, `validCount`, ids de cuenta).

## 6. Subagente C — App móvil (7D)

Contratos TS ya generados en `apps/mobile/src/contracts/api.generated.ts` (`Recommendation`, `RecommendationFeed`, `ConnectionReceipt`, `MatchSummary`, `MatchDetail`, `CupidImpact`…).

1. **Repositorio `api`** (`data/api/apiConnectionsRepository.ts` + mapeadores): feed, get, view, decide/undo/withdraw/recover con `operationId` (cola en memoria por ámbito como `features/cupid/evaluationQueue.ts`: un `operationId` por acción, reintento solo con red/5xx, consulta de `/connections/operations/{id}` tras perder la respuesta), matches, end, celebrated e impact. Nunca recurre al mock. `dispose`.
2. **«Para ti» real** sin reconstruir la pantalla (`features/recommendations/*`):
   - mismas tarjetas, galería, hoja de perfil, gesto y botones, Nuevas/Revisadas y deshacer controlado (botón solo si `canUndo`; «Retirar interés» y «Recuperar» en Revisadas según `canWithdraw`/`canRecover`);
   - estados: cargando, error + reintentar, vacío natural («Los Cupidos están descubriendo nuevas conexiones para ti» solo si `eligibility=ready`), `not_seeking`, `profile_incomplete`, `consent_required`, caducada y no disponible (aviso y siguiente);
   - avance optimista, pero «Me interesa» solo se confirma con el recibo («Te interesa X · Le avisaremos si también le interesas»), sin celebrar;
   - origen comunitario en la tarjeta: «Los Cupidos creen que podríais encajar» (sin números), con `FlechazoMark`;
   - precarga de 2 fotos.
3. **Pantalla de match** (`features/connections/MatchMoment.tsx`):
   - solo si el recibo trae `matchId` o hay `celebrate` en `/matches` (al abrir la app o volver a «Para ti»); una vez por match (`POST …/celebrated`);
   - ambas fotos, logo y `FlechazoMark`, «¡Habéis conectado!», «La comunidad os vio encajar», «Ver conexión» y «Seguir descubriendo»;
   - sin «Enviar mensaje»; animación breve y `useReducedMotion`.
4. **Mis conexiones**:
   - rutas `app/connections/index.tsx` y `app/connections/[id].tsx` (detalle con perfil autorizado y «Finalizar conexión» con confirmación); la sección de Perfil enlaza ahí con datos reales;
   - sin mensajes, última conexión ni estado en línea; espacio preparado para el chat («El chat llegará pronto» discreto, sin botón falso).
5. **Mi impacto**: tarjeta en «Mi actividad como Cupido» (cuentas) con `GET /cupid/impact`: «Has contribuido a N conexiones», recomendaciones y parejas respaldadas; sin rankings ni porcentajes.
6. **Demo**: «Para ti» local intacto, etiquetado Demo. Opcional: una propuesta de la demo marcada como «conexión de demostración» que muestre `MatchMoment` con la marca Demo. Nada de la demo llama a la API.
7. **Caché y ámbito**: claves de TanStack Query por ámbito; al cerrar sesión o cambiar de cuenta se vacía todo (ya existe; añade pruebas). Sin estado de match en AsyncStorage.
8. Reglas de UI de CLAUDE.md:
   - tokens `@/design`, `AppText`, `Screen footer` visible a 320×568;
   - `ProfilePhoto`/`PhotoGallery`, foco solo con teclado, `aria-*`;
   - textos en español.
9. **Pruebas Jest/RNTL**:
   - repositorio (mapeo, idempotencia, reintentos, `dispose`);
   - Para ti (estados, gesto, botones, doble toque, deshacer, recuperar, caducada);
   - MatchMoment (una vez, movimiento reducido);
   - Mis conexiones (lista, detalle, finalizar);
   - Mi impacto; cambio de cuenta; demo sin llamadas a la API.

## 7. Métricas (embudo, sin mezclar denominadores)

| Unidad | Métricas |
|---|---|
| Pareja | Generadas, evaluadas, respaldadas, con oportunidad, con match |
| Oportunidad | Abiertas, `matched`, cerradas por motivo |
| Participación (recomendación individual) | Entregadas, vistas, `interested`, `declined`, sin respuesta al cerrar |
| Persona | Candidatos elegibles, con ≥ 1 recomendación, con ≥ 1 match |
| Periodo | Por día UTC de creación |

Solo consultas agregadas locales (CLI); nada se envía a servicios externos.

## 8. Archivos exclusivos

| Subagente | Archivos |
|---|---|
| **A** | `connections/application/{generation,expiry,feed,stats,reconcile}.py`, `connections/cli.py`, `matchmaking/application/assignment.py` (solo el filtro de selección), `evaluations/application/cycles.py` (solo omitir parejas bloqueadas), `devtools/connections/simulate.py` (+`__init__.py`), `docs/connections/simulations.md`, `tests/connections/test_engine_*.py`, `tests/connections/domain/**`, `tests/devtools/test_connections_simulate.py`, Makefile (solo objetivos `connections-*` nuevos) |
| **B** | `connections/application/{decisions,operations,matches,authorization,impact,lifecycle,serving}.py`, `connections/presentation/mapping.py`, `evaluations/application/support_queries.py` (solo añadir al final `cupid_supported_pairs`), `tests/connections/{factory.py,test_decisions*.py,test_matches*.py,test_impact.py,test_lifecycle.py,test_media.py,test_api_*.py}` |
| **C** | `apps/mobile/**` salvo `src/contracts/*.generated.ts` y `tsconfig.json` |
| **D** (después) | `tests/security/phase7/**`, `infra/e2e/phase7_*.py`, `devtools/connections/{scenario,seed,clean,bench}.py`, `docs/connections/performance.md`, Makefile (objetivos de escenario, e2e y bench) |
| Orquestador | Todo lo demás (esqueleto, documentación, integración) |
