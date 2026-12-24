# Contrato de trabajo — Fase 10: reputación, niveles, insignias y ranking de Cupidos

Orquestador: agente principal (dominio, ADR 0025, integración, documentación). Subagentes Sonnet con **archivos exclusivos**. Decisiones: [ADR 0025](../../decisions/0025-reputacion-niveles-insignias-y-ranking.md). Fase: [10-ranking-levels-badges.md](../10-ranking-levels-badges.md).

## 0. Reglas comunes

- Lee `CLAUDE.md` (reglas permanentes) antes de tocar nada. No hagas commit, push ni PR.
- No cambies el dominio (`modules/reputation/domain/**`) ni `presentation/schemas.py` sin pedirlo al orquestador: son el contrato. Si algo no encaja, **dilo en tu informe** en lugar de improvisar.
- Nunca contenido de mensajes, ni contadores de mensajes, ni ids de cuenta en respuestas, logs, eventos o ledger con datos personales.
- PostgreSQL real (`cupid_test`) en las pruebas (ya configurado; `uv run pytest` en `apps/api`).
- Informe final conciso: archivos tocados, decisiones, resultados reales de pruebas (comando y salida resumida).

## 1. Ya hecho por el orquestador (no reescribir)

- `apps/api/src/cupid_api/modules/reputation/domain/`: `vocabulary.py`, `policy.py` (`rep-1`), `scoring.py` (hechos → resultados → estadísticas, reglas antiabuso), `levels.py` (histéresis), `badges.py` (catálogo `badges-1`), `ranking.py`, `messages.py`. Pruebas en `tests/reputation/domain/` (48).
- `presentation/schemas.py`, `presentation/errors.py`, `presentation/routers.py` (rutas definitivas), `application/errors.py`, `application/context.py`, `application/service.py` (**esbozos** con `NotImplementedError` que A implementa), `bootstrap.py` (mínimo), registro en `main.py` y `api/v1/router.py`. Contratos TS ya regenerados (`MyReputation`, `RankingPage`, …).

## 2. Subagente A — backend (exclusivo)

Archivos: `apps/api/src/cupid_api/modules/reputation/{application,infrastructure,presentation/mapping.py,cli.py,bootstrap.py}` (salvo `context.py`/`errors.py`, ampliables), `apps/api/migrations/versions/0010_reputation.py`, `apps/api/tests/reputation/**` (salvo `domain/`), y **ficheros nuevos** de fachada: `modules/connections/application/reputation_facts.py`, `modules/chat/application/reputation_facts.py`, `modules/evaluations/application/reputation_facts.py`, `modules/profiles/application/reputation_facts.py`. Además, solo para añadir líneas: `core/config.py` (`reputation_interval_seconds: int = 60`, 0 lo desactiva), `main.py` (lifespan), `Makefile` (objetivos `reputation-*`), `tests/test_migrations.py` si lo exige la lista de migraciones, `apps/api/.env.example` si añades variable.

### 2.1 Modelo de datos (`0010_reputation`, prefijo `reputation_`, solo `reputation` escribe)

| Tabla | Contenido |
|---|---|
| `cupid_reputation` | PK `account_id` (FK `accounts` CASCADE); `handle` uuid único aleatorio (se **rota** en cada alta en el ranking); `level` smallint 1–6, `level_since`, `below_since`, `sustained_since`; `score`, `mean` numeric (internos, nunca salen); `tier`; `band` int + `band_since`; contadores `recommendations, resolved, connections, reciprocal, mutual_feedback, months, early_connections`; `last_connection_at`; `frozen`, `on_hold`, `ranking_opt_in` (false por defecto), `opted_in_at`; `policy_version`, `catalog_version`, `computed_at`, `created_at`, `updated_at`. CHECKs de rangos. |
| `reputation_badges` | PK (`account_id`, `badge_id`); `granted_at`, `catalog_version`, `policy_version`, `revoked_at`, `revoke_reason` (`fraud_confirmed|technical_error|fraud_recalculation`), `revoked_by` (texto de operador, nunca PII). CHECK revocado ⇔ motivo. **Una fila revocada nunca se vuelve a conceder automáticamente** (`ON CONFLICT DO NOTHING`). |
| `reputation_feedback` | PK (`match_id`, `side` `low|high`), FK `matches` CASCADE; `value` `positive|negative`; `created_at`, `updated_at`. Sin ids de cuenta. |
| `reputation_anomalies` | `id` identity; `account_id` (Cupid, CASCADE); `kind` (AnomalyKind); `opportunity_id` (sin FK); `status` `open|dismissed`; `detected_at`, `dismissed_at`, `dismissed_by`; UNIQUE (`account_id`, `kind`, `opportunity_id`). |
| `reputation_dirty` | PK `account_id` (CASCADE); `reason`; `marked_at`. Cola de recálculo idempotente. |
| `reputation_cursors` | PK `source` (`connection_events`, `chat_activity`, `evaluation_invalidations`, `sweep`, `purge`); `position` bigint, `position_at`; `updated_at`. |
| `reputation_snapshots` | PK (`account_id`, `day`); `level`, `tier`, `band`. Uno por día (el último del día). Retención 400 días. |
| `reputation_ledger` | `id` identity; `account_id` (CASCADE); `kind` (LedgerKind); `detail` jsonb (solo códigos, niveles, ids de insignia, bandas; **nunca** score exacto, nombres ni ids de otras personas); `actor` (`system` o `cli:<texto>`); `policy_version`; `occurred_at`. Trigger que **prohíbe UPDATE** (DELETE solo por purga de retención, 730 días). |
| `reputation_ranking_runs` | `id` identity; `generated_at`; `policy_version`; `eligible` int; `available` bool. |
| `reputation_ranking_entries` | PK (`run_id`, `account_id`); `position`, `handle`, `band`, `band_since`, `level`, `tier`, `featured` (text[]), `previous_position`; índice (`run_id`, `position`, `handle`). Se conserva la última ejecución y una por día durante 35 días. |

Prueba de migración: subida, bajada y sin deriva (`alembic check` / patrón de `tests/*/test_migration.py`).

### 2.2 Fachadas de lectura en otros módulos (ficheros nuevos; consultas set-based, sin N+1)

- `connections/application/reputation_facts.py`: `contributions_of(session, cupid_id) -> list[ContributionFact]` (evidencia `fit` con evaluación `valid` + oportunidad + `nobody_decided` = ambas participaciones `pending` + `match_id`, `resolved_at` = `matched_at` o `closed_at`); `contacts_of(cupid_id)` (cuentas con las que tuvo match, cualquier estado); `crediting_back(cupid_id, members)` (miembros que como Cupidos tienen evidencia `fit` válida en una oportunidad `matched` que incluye al Cupid); `cupids_for_opportunities(ids)`, `cupids_for_matches(ids)`; `opportunity_events_after(after_id, limit)` (id, opportunity_id, match_id de `connection_events`) y `latest_event_id`; `feedback_side(session, account_id, match_id, now) -> Literal['low','high']` que autoriza con `authorize_match` (no miembro o desconocido ⇒ `None` → 404; miembro sin acceso ⇒ distinguible → 410); `matches_of(account_id)` → (match_id, side) para la eliminación de cuenta; `cupids_affected_by_account(account_id)` (Cupids con evidencia en oportunidades de esa persona, para marcarlos antes de que connections las borre).
- `chat/application/reputation_facts.py`: `reciprocal_matches(match_ids) -> set[UUID]` (EXISTS mensaje de `low` y de `high`; **no lee `body`**); `matches_with_messages_since(at, limit) -> list[(match_id, last_message_at)]`.
- `evaluations/application/reputation_facts.py`: `cupids_invalidated_since(at, limit)`; `fraud_invalidations(cupid_id) -> int` (`invalid_reason = 'fraud_confirmed'`).
- `profiles/application/reputation_facts.py`: `cupid_first_names(ids, today) -> dict[UUID, str]` (solo cuentas activas con rol Cupido y perfil Cupido listo; solo nombre de pila).
- Seguridad: `safety.application.policy.safety_of_many` / `restricted_accounts` (ya existen). Congelado ⇔ `evaluate` denegado (restricción `evaluate` o suspensión).

### 2.3 Procesamiento (`application/processing.py`, `recompute.py`, `ranking.py`)

- **Captura** (cada tick; transacción por fuente): lee `connection_events` desde el cursor, `chat_conversations.last_message_at` y `evaluations.invalidated_at` desde su marca de tiempo; mapea a Cupids y hace `INSERT … ON CONFLICT DO NOTHING` en `reputation_dirty` **y avanza el cursor en la misma transacción** (efecto exactamente una vez; duplicados y reintentos inocuos).
- **Recálculo** `recompute_cupid(session, ctx, account_id, now, actor='system')`: `pg_advisory_xact_lock` por Cupid; si `evaluate` está denegado ⇒ `frozen=True` (ledger `frozen` si cambia) y **no** se tocan estadísticas, nivel ni insignias; si no, `compute_stats` → `levels.next_state` → tier/banda (`band_since` solo cambia con la banda) → anomalías (insertar abiertas nuevas + ledger; `on_hold` = abiertas ≥ `hold_open_anomalies`, ledger `ranking_hold/released`) → insignias (`earned_now` no concedidas ⇒ insertar + ledger; revocación automática `fraud_recalculation` solo si la condición ya no se cumple **y** `fraud_invalidations > 0`) → snapshot del día → ledger `level_changed` / `score_changed` (solo si cambia tier o banda). Re-ejecutar sin cambios no escribe nada en el ledger. Borra la fila de `reputation_dirty`.
- **Lote**: `process_dirty(sessionmaker, ctx, now, limit)` con `FOR UPDATE SKIP LOCKED`; un fallo en un Cupid no bloquea a los demás (se registra sin datos personales y queda en la cola).
- **Barrido** cada `sweep_hours`: marca sucios todos los Cupidos con fila o con evidencia (red de seguridad: plazos de histéresis, «Trayectoria», bloqueos, eliminaciones).
- **Ranking** `rebuild_ranking(session, ctx, now)` si la última ejecución tiene más de `ranking_refresh_minutes` (con `pg_try_advisory_xact_lock` global): candidatos = `ranking_opt_in` ∧ `domain.ranking.eligible` ∧ cuenta activa con rol Cupido (`cupid_first_names`) ∧ sin restricción que niegue `evaluate`; `domain.ranking.rank`; `previous_position` de la ejecución más cercana a `now - ranking_delta_days`; destacadas con `badges.featured`. Purga de ejecuciones antiguas.
- **Bucle** en `bootstrap.reputation_lifespan` (intervalo `reputation_interval_seconds`; desactivado si 0 o `app_env == 'test'`), con el patrón de `connections_lifespan`.
- **Oyente de identidad** insertado en `identity.listeners` en la posición 0 (corre antes que connections): en `on_account_deleted` marca sucios los Cupidos afectados (`cupids_affected_by_account`) y borra todo lo del Cupid eliminado (reputación, insignias, anomalías, cola, snapshots, entradas de ranking) y su feedback (`matches_of`). El ledger se conserva (solo ids, purga por retención).

### 2.4 Servicio (`application/service.py`) — sustituir los esbozos

- `my_reputation`: rol Cupido obligatorio (`profiles.application.matchmaking_facts.cupid_enabled`, si no 403 `cupid_role_required`). Si no hay fila **o** está en `reputation_dirty`, recalcula en línea para el propio usuario. Devuelve `MyReputation` (requisitos del siguiente nivel con `levels.progress_to_next`, mensaje con `messages.message_for`, tendencia con el snapshot de hace `trend_window_days` por **banda**, `ranking` con `missing` = `level|results` del dominio + `paused` (congelado) + `review` (en espera antiabuso), posición y delta de la última ejecución).
- `my_history`: último snapshot de cada mes (12 meses) + cambios de nivel del ledger (10).
- `my_badges`: catálogo completo con `earned/earnedAt` (no revocadas) y `progress` = `visible_progress` (solo no conseguidas).
- `set_participation`: alta ⇒ `ranking_opt_in=true`, **handle nuevo**, ledger `ranking_joined`; baja ⇒ false, se borra su entrada de las ejecuciones vigentes al momento, ledger `ranking_left`. Idempotente.
- `ranking_page`: última ejecución; si no existe o `available=false` ⇒ `available=false`, `items=[]`. Filtro en vivo (sigue opt-in, no congelado, sin restricción `evaluate`, cuenta activa). Cursor opaco base64 (posición + handle); inválido ⇒ 422 `invalid_cursor`. `isMe`, `me`.
- `public_cupid`: el handle debe estar en la última ejecución y pasar el filtro en vivo; si no ⇒ 404 `cupid_not_found` (idéntico para desconocido o retirado).
- `get_feedback`/`put_feedback`: `feedback_side`; desconocido o ajeno ⇒ 404 `match_not_found`; miembro sin acceso ⇒ 410 `match_unavailable`. Upsert por (match, lado) y marcar sucios los Cupidos de la oportunidad **en la misma transacción**. Cambiar de opinión se permite (una fila por persona y conexión: no se acumula).

### 2.5 CLI (`cli.py`) y Makefile

`reputation-process` (captura + cola + ranking, una pasada), `reputation-reprocess CUPID=<id>|ALL=yes` (marca sucio y recalcula; ledger `reprocessed`), `reputation-ranking` (reconstruye ya), `reputation-stats` (agregados por nivel, elegibles, anomalías abiertas; **sin** datos de personas; `--json`), `reputation-anomalies` (ids) y `reputation-dismiss-anomaly ID= ACTOR=`, `reputation-revoke-badge CUPID= BADGE= REASON= ACTOR= CONFIRM=yes` (sin CONFIRM, simulacro), `reputation-purge`. Patrón de `connections/cli.py` y del Makefile existente.

### 2.6 Pruebas mínimas (PostgreSQL real)

Migración; fachadas (sin leer `body`); recálculo con datos reales construidos con las fábricas existentes (`tests/connections/factory.py`, `tests/chat`): Cupid nuevo, muestras pequeñas, coincidencia, fallo, neutral (invalidada/nadie decidió), conversación recíproca, sin conversación, feedback, reversión (voto invalidado ⇒ deja de contar), cambios de estado; eventos duplicados y reintentos (captura dos veces = misma cola), reproceso idempotente (ledger sin duplicados); insignias una sola vez, históricas al cambiar umbrales, revocación manual y automática, sin reconcesión; ascensos y descensos con reloj; empates y paginación estable; elegibilidad (opt-in, nivel, resultados, congelado, en espera, restricción en vivo, cuenta eliminada); concurrencia (dos recálculos simultáneos ⇒ una insignia, estado coherente); antiabuso con datos reales (multicuenta: match con el recomendado; crédito recíproco; concentración); API: 401, 403 rol, 403 suspendido, ningún id de cuenta ni `score` en las respuestas, 404 idéntico, 410, cursor inválido, el cliente no puede escribir nivel/insignias (campos extra ignorados y sin efecto), límite de frecuencia del feedback; eliminación de cuenta (Cupid y persona recomendada).

## 3. Subagente B — móvil (exclusivo)

Archivos: `apps/mobile/src/features/reputation/**` (nuevo), `apps/mobile/src/app/reputation/**` (nuevo), `apps/mobile/src/domain/reputation.ts` (nuevo) + su export en `domain/index.ts`, `apps/mobile/src/data/api/apiReputationRepository.ts` (+ test), `apps/mobile/src/data/mock/reputation*` (demo, etiquetado), y solo para añadir: `data/repositories.ts` (interfaz `ReputationRepository`), `data/createRepositories.ts`, `data/api/index.ts`, `components/Icon.tsx` (iconos nuevos), `features/profile/ProfileScreen.tsx` (insertar `ReputationCard` en «Mi actividad como Cupido», debajo del bloque de impacto), `features/connections/ConnectionDetailScreen.tsx` (insertar `RecommendationFeedback`), `src/app/_layout.tsx` si hace falta registrar rutas.

Tipos: **solo** los generados en `src/contracts/api.generated.ts` (`MyReputation`, `ReputationHistory`, `BadgeCatalog`, `RankingPage`, `PublicCupidReputation`, `RankingStatus`, `RecommendationFeedbackView`, …). No duplicar tipos de la API.

Endpoints: `GET /cupid/reputation`, `GET /cupid/reputation/history`, `PUT /cupid/reputation/ranking-participation {participate}`, `GET /cupid/badges`, `GET /cupid/ranking?cursor&limit`, `GET /cupid/ranking/{handle}`, `GET|PUT /matches/{matchId}/recommendation-feedback {value: positive|negative}`.

Pantallas y textos (UI en español; tokens de `@/design`, `@/components`, `AppText`; acciones en `Screen footer`; visibles a 320×568; foco solo con teclado; `aria-*`):
- **`ReputationCard`** en Perfil (solo cuentas con Cupido y servidor): nivel, barra de progreso (`progress.fraction`), hasta 3 insignias recientes, próximo objetivo (primer requisito no cumplido), mensaje, enlaces «Mi reputación», «Insignias», «Clasificación». Discreta: no desplaza la actividad.
- **`app/reputation/index.tsx`**: nivel + descripción, requisitos del siguiente nivel (checklist; los ocultos solo «Cumplido/Pendiente»), evolución (12 meses, gráfico sencillo de niveles accesible con texto alternativo; cambios de nivel), interruptor «Aparecer en la clasificación» (`ToggleRow`, con explicación de qué se muestra: nombre de pila, nivel e insignias; nunca fotos ni cifras) y «Cómo funciona» (calidad antes que cantidad; no cuentan votos ni mensajes; nunca se muestra quién dijo que no).
- **`app/reputation/badges.tsx`**: por categoría (Calidad, Constancia, Experiencia); conseguidas con fecha; pendientes bloqueadas con `howTo` y barra solo si `progress` no es null.
- **`app/reputation/ranking.tsx`**: tres primeras posiciones destacadas (sin estética de videojuego: tarjetas sobrias con monograma de la inicial, nivel e insignias), lista paginada (`useInfiniteQuery`, cursor), mi posición fijada si aparezco, estados vacío/insuficiente («Aún no hay suficientes Cupidos para una clasificación justa»), carga, error con reintento, *pull to refresh*. Posiciones compartidas se muestran igual. Delta solo si no es null.
- **`app/reputation/cupid/[handle].tsx`**: perfil público (nombre de pila, monograma, nivel, sello, posición, insignias). Sin fotos.
- **`RecommendationFeedback`** en el detalle de la conexión: «¿Te pareció una buena recomendación?» → «Sí, tenía sentido» / «No mucho»; «Es privado: no se lo contamos a nadie y no afecta a la otra persona.»; editable; oculto si 404/410.
- Nombres de nivel: 1 Nuevo Cupido, 2 Cupido en prácticas, 3 Cupido destacado, 4 Cupido experto, 5 Cupido de confianza, 6 Cupido referente (descripciones breves en `domain/reputation.ts`). Sello (`tier`): En construcción, Buena, Alta, Muy alta, Excelente. Mensajes (`message`): `getting_started` «Tus primeras recomendaciones cuidadas abrirán tu camino.», `connections_growing` «Tus recomendaciones están generando conexiones.», `near_badge` «Estás cerca de conseguir una nueva insignia.», `keep_quality` «Mantén la calidad de tus recomendaciones para avanzar.», `paused` «Tu reputación está en pausa mientras tu cuenta tenga una medida activa.». Requisitos: recomendaciones, conexiones (aceptación mutua), meses distintos con conexiones, calidad de tus recomendaciones, conexiones que van a más. Ranking `missing`: level, results, paused, review.
- Iconos del catálogo (`icon`): link, people, ribbon, eye, locate, chatbubbles, thumbs-up, diamond, calendar, shield-checkmark, trending-up → mapear a Ionicons existentes o añadidos a `IconName`; desconocido ⇒ icono genérico.
- Demo sin cuenta: repositorio mock etiquetado «Demo» (o tarjeta oculta en demo si es más honesto: decide y justifica).
- Pruebas Jest/RNTL: tarjeta (nivel, progreso, sin historial, en pausa, error), insignias, ranking (insuficiente, lista, paginación, mi posición, error/reintento), perfil público, feedback (envío, cambio, oculto), repositorio API (rutas y cuerpos), accesibilidad (roles, `aria-*`) y 320×568 (patrón existente).
- Al terminar: `npm run lint`, `npx tsc --noEmit`, `npx prettier --check .`, `npx jest` en `apps/mobile`.

## 4. Integración (orquestador)

`make contracts`, `make check`, Chromium emulado contra la API real (320×568 y grande), documentación (README, CLAUDE, ROADMAP, ARCHITECTURE, PRODUCT, PROJECT_TREE, QUALITY, DESIGN_SYSTEM, CHANGELOG, INDEX, fase 10) y revisión independiente.
