# Contrato de trabajo — Fase 11 (recompensas y visibilidad)

Orquestador: diseño, dominio puro, esquemas, rutas, ADR [0026](../../decisions/0026-recompensas-y-visibilidad-de-cupidos.md), integración, E2E, revisión y documentación. Subagentes Sonnet con **archivos exclusivos**. Nadie hace commit/push. Ya hechos por el orquestador (no reescribir; ampliar solo si hace falta y decirlo en el informe):

- `apps/api/src/cupid_api/modules/reputation/domain/rewards.py` (catálogo `rewards-1`, estados, `grants_due`, `revocations_due`, `state_of`, `public_marks`, `public_reason`).
- `apps/api/src/cupid_api/modules/reputation/domain/spotlight.py` (política `rwd-1`, `select`, `viewer_order`).
- `domain/vocabulary.py`: `LedgerKind` + `reward_granted`, `reward_expired`, `reward_revoked`, `spotlight_joined`, `spotlight_left`.
- `presentation/schemas.py` (esquemas de §5), `presentation/routers.py` (rutas de §5), `application/errors.py` (`reward_not_found`), `application/rewards_service.py` (esbozo con `NotImplementedError`), `tests/reputation/domain/test_rewards.py` (24 pruebas en verde).
- `make contracts` ya ejecutado: `apps/mobile/src/contracts/api.generated.ts` contiene los tipos nuevos.

## 1. Reglas comunes

Las de CLAUDE.md (Fases 8–10 incluidas). En particular: identidad solo del token; nunca ids de cuenta en respuestas (alias `handle`); nunca la puntuación interna; sin fotos de Cupidos; bloqueos y restricciones solo por `safety.application.policy`; PostgreSQL real en pruebas (`cupid_test`); UI en español con `@/design`, `@/components`, `AppText`, `Screen footer`, 320×568, foco solo con teclado, `aria-*`. Sin dependencias nuevas.

## 2. Subagente A — backend (`apps/api/**`, `Makefile`, `infra/e2e/phase11_seed.py`)

Archivos exclusivos: `apps/api/migrations/versions/0011_rewards.py`, `modules/reputation/infrastructure/models.py`, `modules/reputation/application/{rewards.py, spotlight.py, rewards_service.py, recompute.py, processing.py, store.py, operator.py, service.py, ranking.py, lifecycle.py}`, `modules/reputation/cli.py`, `Makefile` (solo objetivos nuevos), `apps/api/tests/reputation/db/**` (nuevos: `test_rewards.py`, `test_spotlight.py`, `test_rewards_api.py`; actualizar `test_migration.py`), `infra/e2e/phase11_seed.py` (opcional).

### 2.1 Modelo de datos (migración `0011_rewards`, reversible, sin borrar datos al subir)

- `reputation_rewards`: `id uuid PK` · `account_id uuid FK accounts ON DELETE CASCADE` · `reward_id text` · `occurrence text DEFAULT 'once'` · `unlocked_at` · `starts_at` · `ends_at` · `expired_at` (lo marca el bucle; el estado se calcula con `ends_at`) · `seen_at` · `revoked_at` · `revoke_reason` (`fraud_confirmed|technical_error|badge_revoked`) · `revoked_by` (texto de operador, sin PII) · `catalog_version` · `policy_version` · `created_at`. Restricciones: `UNIQUE (account_id, reward_id, occurrence)`; `(revoked_at IS NULL) = (revoke_reason IS NULL)`; `ends_at IS NULL OR (starts_at IS NOT NULL AND ends_at > starts_at)`. Índices: `(account_id, unlocked_at DESC, id)`; parcial `(reward_id, ends_at) WHERE revoked_at IS NULL AND ends_at IS NOT NULL`; parcial para caducar `(ends_at) WHERE expired_at IS NULL AND revoked_at IS NULL AND ends_at IS NOT NULL`.
- `cupid_reputation` + `spotlight_opt_in boolean NOT NULL DEFAULT false` + `spotlight_opted_in_at timestamptz`.
- `reputation_spotlight_runs`: `id bigint identity` · `generated_at` · `policy_version` · `catalog_version` · `candidates int` · `featured int`; índice por `generated_at`.
- `reputation_spotlight_entries`: `run_id FK ON DELETE CASCADE` · `account_id FK accounts ON DELETE CASCADE` · `section text CHECK IN ('featured','rising')` · `slot int ≥ 1` · `handle uuid` · `level smallint` · PK `(run_id, account_id)`; índices `(run_id, section, slot)` y `(account_id, run_id)`.
- Ampliar los CHECK de `reputation_ledger.kind` (5 tipos nuevos) y de `reputation_cursors.source` (`'spotlight'`, `'reward_expiry'`).
- Datos: `INSERT INTO reputation_dirty … SELECT account_id FROM cupid_reputation ON CONFLICT DO NOTHING` (los Cupidos existentes reciben sus recompensas en el siguiente recálculo; no se toca nada más).
- `downgrade`: borra las tablas y columnas nuevas, las filas del ledger y cursores de los tipos nuevos (solo datos de la Fase 11) y restaura los CHECK. `alembic check` sin deriva.
- `test_migration.py`: subir desde `0010` con datos de la Fase 10 (filas de reputación, insignias, ledger) y comprobar que se conservan y quedan en la cola; bajar y volver a subir.

### 2.2 Concesión, caducidad y revocación (`application/rewards.py`)

- `sync_rewards(session, ctx, row, now, actor)` se llama desde `recompute_cupid` **después de `_badges`** y solo si no está congelado (si lo está, el `return` anticipado actual ya impide conceder). Lee las concesiones existentes (todas, revocadas incluidas), las insignias no revocadas y las revocadas por fraude (`fraud_confirmed`, `fraud_recalculation`); aplica `revocations_due` (motivo `badge_revoked`) y `grants_due` con `in_fraud_cooldown` = alguna insignia o recompensa revocada por fraude (`fraud_confirmed|fraud_recalculation|badge_revoked`) en los últimos `fraud_cooldown_days`. Inserta con `ON CONFLICT DO NOTHING RETURNING` y registra `reward_granted` / `reward_revoked` en el ledger (detalle: `reward`, `occurrence`, `reason`; nunca nada más).
- `ReputationContext` gana `rewards: RewardsPolicy` (por defecto `load_rewards_policy()`), sin romper a quien lo construye.
- `operator.revoke_badge` con confirmación: dentro de la misma transacción revoca también las recompensas dependientes (o llama a `sync_rewards`).
- `expire_rewards(session, ctx, now)`: marca `expired_at` en las ventanas vencidas (índice parcial, por lotes) y registra `reward_expired`.
- `operator.revoke_reward(sm, ctx, cupid, reward, occurrence|None, reason, actor, now, confirm)` (simulacro sin `--confirm`), motivo `fraud_confirmed|technical_error`.
- `store.purge_cupid` borra también `reputation_rewards` y `reputation_spotlight_entries`.
- `_current` de `service.py`: recalcular también si el Cupido no tiene ninguna fila de recompensas pero cumple alguna (o, más simple, si `row.catalog_version` de recompensas difiere: decide y justifica) — sin aplicar en lectura lo que está en cola (regla C-06).

### 2.3 «Descubrir Cupidos» (`application/spotlight.py`)

- `rebuild_spotlight(session, ctx, now, force=False)`: bloqueo consultivo propio; nueva ejecución si la última tiene más de `refresh_hours`. Candidatos: `spotlight_opt_in`, no congelado ni `on_hold`, `computed_at` no nulo, sin restricción `evaluate` (`restricted_accounts`), con nombre de pila de Cupido activo (`cupid_first_names`) y con alguna recompensa de visibilidad activa no revocada (sección según su beneficio). `last_featured_at`, `runs_last_week` e `in_previous_run` salen de las ejecuciones conservadas. Selección con `spotlight.select(candidates, policy, seed=now.isoformat())`. Purga de ejecuciones > `run_retention_days` (conservar siempre la última).
- `live_spotlight_entries(run_id, now, viewer)`: como `ranking.live_entries`: mismo alias, `spotlight_opt_in`, no congelado ni en revisión, sin `evaluate` denegado, recompensa de visibilidad de esa sección aún activa (`ends_at > now`, no revocada) y sin bloqueo en ningún sentido con `viewer`; excluir al propio `viewer`.
- Alias: al activar `spotlight_opt_in` (o `ranking_opt_in`) desde **ninguna** presencia pública, rotar `handle`; si ya participa en la otra, conservarlo. Ajusta `service.set_participation` en consecuencia.
- `processing.run_once`: tras el ranking, `expire_rewards` y `refresh_spotlight` (una transacción cada uno; contadores en el informe).

### 2.4 Servicio de rutas (`application/rewards_service.py`, contrato de §5)

- Todas exigen rol Cupido (`_require_cupid`, 403 `cupid_role_required`); la suspensión ya la corta `member()`.
- `overview`: `_current` → nivel, `paused = row.frozen`, insignias no revocadas, concesiones del Cupido → `RewardView` por recompensa del catálogo (estado con `state_of` sobre la concesión más relevante: la activa/más reciente; `times_unlocked` = concesiones no revocadas), `active_count` (`active`), `unlocked_count` (concedidas no revocadas), `next_reward` (primera bloqueada en orden de catálogo cuyos requisitos de nivel estén más cerca; documenta la regla), `celebrate` (no vistas, no revocadas, `unlocked`/`active`, de los últimos `celebrate_days`), `spotlight` (`SpotlightStatus`: secciones elegibles, `featured_now` por `live_spotlight_entries` de la última ejecución, `missing` ⊂ `reward|participation|paused|review|profile`).
- `detail`: 404 `reward_not_found` si el id no está en el catálogo; concesiones de esa recompensa, más recientes primero.
- `history`: cursor opaco (base64 de `unlocked_at` + `id`; 422 `invalid_cursor` si no se decodifica), `limit ≤ 50`.
- `mark_seen`: `UPDATE … SET seen_at = now WHERE id IN (:ids) AND account_id = :me AND seen_at IS NULL` → `acknowledged`; ids ajenos o desconocidos se ignoran (sin IDOR ni oráculo).
- `set_spotlight_participation`: idempotente, ledger `spotlight_joined/left` solo si cambia; al darse de baja desaparece al momento (filtro en vivo).
- `discover`: última ejecución → secciones con `SpotlightCupid` en `viewer_order`; `available=false` sin ejecución o sin entradas visibles; `next_refresh_at = generated_at + refresh_hours`.
- `public_card`: visible si el alias está **en vivo** en la última ejecución del ranking o en la de «Descubrir» (con las reglas de cada una y bloqueo con quien mira); `position` solo si está en el ranking, `spotlight` si está destacado, `recognitions = public_marks(...)`; 404 `cupid_not_found` uniforme. `service.public_cupid` (ruta del ranking) añade también `recognitions`.

### 2.5 CLI y Makefile

`python -m cupid_api.modules.reputation.cli` gana: `rewards-stats [--json]` (concesiones por recompensa y estado, ventanas activas, ejecuciones de «Descubrir» y distribución de apariciones por Cupido en 7 días como histograma, sin ids), `rewards-revoke --cupid --reward [--occurrence] --reason --actor [--confirm]`, `spotlight` (reconstruir ya). Makefile: `rewards-stats`, `rewards-revoke CUPID= REWARD= [OCCURRENCE=] REASON= ACTOR= CONFIRM=yes`, `spotlight-rebuild`. `process` ya incluye caducidad y «Descubrir».

### 2.6 Pruebas mínimas (PostgreSQL real)

Concesión al subir de nivel (marco + ventana `level-3`), idempotencia (recálculo repetido, reprocesar todos, dos recálculos concurrentes ⇒ una fila), condicionada `inactive` al bajar tras la histéresis y `active` al recuperar, permanente conservada al bajar, oscilación sin ventana nueva, salto de nivel con una sola ventana, `rising_spotlight` con «Buen ojo», caducidad sin abrir la app (`expire_rewards` + estado `expired` y ledger), revocación por CLI (simulacro y confirmación; nunca reconcedida), revocación automática al revocar «Buen ojo»/«Cupido certero» por fraude, enfriamiento de 90 días, congelación por restricción `evaluate` y suspensión (`paused`, fuera de «Descubrir», sin concesiones nuevas; al levantar vuelve), eliminación de cuenta (filas borradas, fuera de «Descubrir»), «Descubrir»: solo con consentimiento, rotación entre ejecuciones, tope semanal, sin dos seguidas, diversidad, una sección, bloqueo en ambos sentidos, restricción, perfil incompleto, recompensa revocada o caducada ⇒ fuera al momento, sin verse a sí mismo; API: 401/403 sin rol Cupido, 404 recompensa desconocida, cursor inválido 422, paginación del historial, `seen` con ids ajenos (0, sin error), ningún campo de puntuación ni id de cuenta en las respuestas, tarjeta pública por ranking o por «Descubrir» y 404 uniforme, ninguna ruta permite concederse nada (métodos no permitidos), migración (§2.1).

Al terminar: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src tests`, `uv run pytest tests/reputation` (y `make contracts-check` si cambias esquemas; avisa al orquestador). Informe en `docs/phases/contracts/11-report-A.md` (archivos, decisiones, desviaciones, resultados reales).

## 3. Subagente B — móvil (`apps/mobile/**`)

Archivos exclusivos: `src/domain/rewards.ts`, `src/data/api/apiRewardsRepository.ts`, `src/data/repositories.ts` (interfaz `RewardsRepository`), `src/data/createRepositories.ts`, `src/data/api/index.ts`, `src/features/rewards/**` (nuevo), `src/app/rewards/{index,[rewardId],history}.tsx`, `src/features/reputation/{RankingScreen,ReputationPage,ReputationScreen,ReputationCard,PublicCupidScreen,parts,hooks,testKit,reputation.test}.tsx|ts` (integración), `src/components/Icon.tsx` (iconos nuevos si faltan), `src/app/_layout.tsx` si hay que registrar rutas.

Tipos **solo** de `src/contracts/api.generated.ts` (`RewardsOverview`, `RewardView`, `RewardGrantView`, `RewardDetail`, `RewardHistoryPage`, `RewardsSeenIn/Out`, `SpotlightStatus`, `SpotlightParticipationIn`, `DiscoverPage`, `DiscoverSection`, `SpotlightCupid`, `PublicCupidReputation` — ahora con `position` nullable, `recognitions` y `spotlight`).

Endpoints: `GET /cupid/rewards`, `GET /cupid/rewards/{rewardId}`, `GET /cupid/rewards/history?cursor&limit`, `PUT /cupid/rewards/seen {grantIds}`, `PUT /cupid/spotlight-participation {participate}`, `GET /cupid/discover`, `GET /cupid/public/{handle}` (el perfil público pasa a usar esta ruta).

Pantallas y textos:
- **Centro de recompensas** `app/rewards/index.tsx`: cabecera con resumen («N beneficios activos», «Te falta…» para `nextReward`), aviso si `paused` («Tus recompensas están en pausa mientras tu cuenta tenga una medida activa»), secciones «Activas» (`active`, con «Hasta el …» en temporales), «Obtenidas» (`unlocked`, `inactive` con «Vuelve si recuperas el nivel …»), «Por conseguir» (`locked`/`available`; `available` = «Se activará en unos minutos»), y enlace «Historial». Interruptor «Aparecer en Descubrir Cupidos» (`ToggleRow`) con qué se muestra (nombre de pila, nivel, insignias y marcas; nunca fotos ni cifras), que solo apareces si tienes una recompensa de visibilidad activa y por turnos, y el estado (`featuredNow`: «Ahora apareces en Cupidos destacados»; `missing`). Estado vacío (ninguna obtenida): explicar cómo se consiguen sin presionar a votar más.
- **Detalle** `app/rewards/[rewardId].tsx`: icono, nombre, categoría, estado, descripción, beneficio concreto (`benefitText`), condiciones (requisitos con nivel/insignia en palabras y ✓/pendiente), duración y si es permanente/condicionada/temporal, repetible, «No se acumula», fechas (obtenida, inicio, fin, revocada) y motivo general de revocación (`integrity_review` «Retirada tras una revisión de integridad», `technical_error` «Retirada por un error técnico»), concesiones anteriores.
- **Historial** `app/rewards/history.tsx`: `useInfiniteQuery` por cursor.
- **Celebración** `features/rewards/RewardCelebration.tsx`: tarjeta/modal sobrio con el icono y «Has desbloqueado …» + «Ver recompensa»/«Entendido»; una por vez; al cerrar llama a `PUT /seen` (tolerante a errores: no reaparece en esta sesión); solo en la pestaña «Ranking» y el centro de recompensas; animación mínima (respeta *reduce motion*).
- **Descubrir Cupidos**: sección en la pestaña «Ranking» (`RankingScreen`/`ReputationPage`) con «Cupidos destacados» y «Nuevos Cupidos con potencial», tarjetas sobrias (monograma con marco si `public_frame`, nombre, nivel, sello «De confianza» si `public_seal`, cinta si `public_ribbon`, insignias destacadas), etiqueta «Destacado por su trayectoria»; oculta si `available=false`; error con reintento silencioso. Tocar ⇒ perfil público.
- **Perfil público**: `position` puede ser null (mostrar posición solo si existe), marcas de reconocimiento, «Destacado en …» si `spotlight`.
- **Tarjeta de reputación** (Perfil) y pestaña «Ranking»: enlace «Recompensas» con el número de beneficios activos.
- Estados probados (Jest/RNTL): sin recompensas, primera obtenida (celebración), varias, temporal activa, caducada, revocada, nivel insuficiente, en pausa (cuenta con medida), error de carga con reintento, sin conexión, carga inicial; «Descubrir» con datos/vacío; interruptor (envío, error); detalle (404 ⇒ «Esta recompensa no existe»); historial paginado; repositorio API (rutas y cuerpos); accesibilidad (roles, `aria-*`, etiquetas de estado) y 320×568.
- Demo sin cuenta: sin repositorio de recompensas (la sección no aparece), como la reputación de la Fase 10.

Al terminar: `npm run lint`, `npx tsc --noEmit`, `npx prettier --check .`, `npx jest` en `apps/mobile`. Informe en `docs/phases/contracts/11-report-B.md`.

## 4. Integración (orquestador)

`make contracts-check`, `make check`, E2E en Chromium emulado contra la API real (320×568 y grande), revisión independiente (subagente C, solo lectura) y documentación (README, CLAUDE, ROADMAP, ARCHITECTURE, PRODUCT, PROJECT_TREE, QUALITY, DESIGN_SYSTEM, CHANGELOG, INDEX, fase 11).
