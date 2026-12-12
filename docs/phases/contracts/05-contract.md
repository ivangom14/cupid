# Contrato de trabajo — Fase 5 (motor de emparejamiento y asignación a Cupidos)

Escrito por el orquestador (2026-12-11). Fuente de verdad para los subagentes **A** (dominio y algoritmo), **B** (persistencia, integración entre módulos y API), **C** (móvil) y **D** (datos sintéticos, simulaciones, rendimiento y seguridad). Decisión: [ADR 0016](../../decisions/0016-motor-de-emparejamiento-hibrido-acotado.md). Si algo no encaja con el código, **no improvisar en silencio**: aplicar la variante mínima y anotarla en el informe.

## 0. Reglas comunes

- Leer solo lo necesario: este contrato, CLAUDE.md y los archivos que se tocan. No repetir investigaciones (contexto de la Fase 4 en [phases/04](../04-profile-persistence-and-storage.md) §«Impacto sobre fases posteriores»).
- **Archivos exclusivos** (§9). Si hace falta tocar un archivo de otro, se anota en el informe y lo integra el orquestador.
- Python: Ruff + `mypy --strict` + pytest con PostgreSQL real (`cupid_test` con PostGIS; servicio local ya arrancado en `127.0.0.1:5432`). TS: ESLint + Prettier + tsc + Jest. Nada de SQLite.
- No commits. No borrar volúmenes ni datos que no sean sintéticos propios. Ningún dato personal real (nombres ficticios, correos `@example.com`).
- Sin dependencias nuevas salvo justificación en el informe (no se esperan).
- Informe final en `docs/phases/contracts/05-report-<X>.md` (≤ 120 líneas): archivos, decisiones, desviaciones, pruebas **ejecutadas** con resultado real, pendientes. Respuesta al orquestador: ≤ 25 líneas.
- Producto (no negociable): Cupido binario sin deshacer; sin intenciones/«qué buscas»; edad, género y distancia son **límites estrictos** y **recíprocos**; lista de géneros vacía ≠ cualquiera (`anyGender` explícito); nunca se relaja una restricción para tener más parejas; sin porcentajes de compatibilidad en la interfaz; sin distancias ni apellidos en Cupido; sin IA; nada se infiere de fotos.

## 1. Arquitectura (resumen del ADR 0016)

Nuevo módulo `modules/matchmaking/{domain,application,infrastructure,presentation}`. Etapas desacopladas, cada una idempotente:

1. **Elegibilidad** (centralizada en `profiles.domain.rules.compute_eligibility`; `visible` = rol Busco pareja ∧ perfil completo ∧ consentimiento `sensitive_profile_data` vigente ∧ cuenta activa ∧ edad declarada 18–99). Se expone a matchmaking solo por `profiles.application.matchmaking_facts` (§3).
2. **Índice de candidatos** `matchmaking_candidates`: proyección interna (una fila por persona **visible**) con lo mínimo para buscar: género, fecha de nacimiento, preferencias, municipio + `geography`, ids de intereses/estilo/rasgos, versiones, contadores. Se sincroniza **en la misma transacción** que el cambio de origen (hub de cambios, §3.3) y se reconcilia periódicamente por lotes.
3. **Búsqueda acotada** por persona «semilla»: una consulta SQL sobre el índice con filtros recíprocos indexables + presupuesto de filas examinadas + cursor rotatorio (nunca todos contra todos).
4. **Generación**: la semilla elige K parejas mezclando cubos (afinidad, moderada, exploración, exposición) y las persiste en `matchmaking_pairs` (par canónico único).
5. **Afinidad** interna versionada (0–1000; solo prioriza).
6. **Exposición** por persona y periodo (`matchmaking_exposure`).
7. **Asignación** a Cupidos (`matchmaking_assignments`): reserva temporal, revalidación en vivo antes de entregar, límites por Cupido/pareja/persona.
8. **Invalidación/reevaluación** dirigida (solo las parejas de la persona que cambia).

Modelo de generación **híbrido acotado** (ADR 0016): un bucle en la API (cada `MATCHMAKING_GENERATION_INTERVAL_SECONDS`, por defecto 60; 0 lo desactiva) + `make matchmaking-generate` + reposición bajo demanda acotada cuando un Cupido se queda sin parejas. Un único generador a la vez (`pg_try_advisory_xact_lock(50_001, 1)`), y la unicidad del par protege igualmente frente a carreras. Sin Redis, colas ni workers.

## 2. Dominio (A) — `modules/matchmaking/domain/`

Tipos compartidos ya escritos por el orquestador en `domain/model.py` (no cambiar firmas sin anotarlo). A implementa funciones **puras y deterministas**:

- `config.py`: `EngineConfig` (dataclass congelada) con `version` (p. ej. `"mm-1"`), `affinity_formula_version`, pesos, límites, parámetros de generación, exploración y exposición (§2.4); `load_engine_config(path: Path | None) -> EngineConfig` (JSON opcional validado; claves desconocidas ⇒ error) y `DEFAULT_CONFIG`.
- `compatibility.py`:
  - `age_on(birth_date, today) -> int` (reutiliza `profiles.domain.rules.declared_age`: un 29-feb cumple el 1-mar en años no bisiestos).
  - `birth_date_window(age_min, age_max, today) -> tuple[date, date]` = `(born_after_exclusive, born_on_or_before)` tal que `age_min <= age_on(b, today) <= age_max ⟺ after < b <= on_or_before`. **Lo usa B en SQL**: misma semántica en Python y SQL (prueba de equivalencia con fechas bisiestas).
  - `accepts_gender(viewer, other_gender) -> bool` (`any_gender` ⇒ True; si no, pertenencia; vacío ⇒ False).
  - `check_pair(a, b, distance_km, today) -> Compatibility`: recíproco y simétrico en el resultado `ok`; acumula **todas** las razones (`IncompatibilityReason`). Distancia: `distance_km <= min(a.max_distance_km, b.max_distance_km)` (límite inclusivo). Mismo `account_id` ⇒ `SAME_PERSON`. Sin `locality_id` ⇒ `LOCATION_UNKNOWN`.
- `affinity.py`: `signals(a, b, distance_km) -> AffinitySignals` y `score(signals, config) -> AffinityScore` (0–1000, entero). Fórmula `affinity_formula_version="aff-1"`: media ponderada **solo sobre los componentes conocidos para ambas personas** (lista no vacía en los dos lados), para no penalizar perfiles con menos campos opcionales; sin componentes conocidos ⇒ solo proximidad. Componentes: intereses, estilo de vida, rasgos (solapamiento normalizado por el tamaño de la lista menor con suavizado) y proximidad (`1 - d / min(maxA, maxB)`). Nada de género, edad, nombres, fotos ni atractivo como señal de calidad.
- `selection.py`: `choose_partners(seed, options, config, salt) -> list[PartnerChoice]`: reparte hasta `pairs_per_seed` entre cubos según `bucket_mix`; el cubo «exploración» usa un orden pseudoaleatorio **determinista** (`sha256(salt|seed|partner)`), el de «exposición» prioriza `exposure`/`active_pairs` bajos y perfiles nuevos; un cubo vacío cede su cupo a los demás; nunca repite pareja; todas las opciones recibidas ya son compatibles (A no relaja nada). `rank_for_cupid(candidates, config, cupid_id, salt) -> list` (§5.2) ordena parejas para un Cupido.
- `exposure.py`: `period_start(now, period_days) -> date` (periodos alineados a lunes UTC si `period_days=7`), `exposure_ok(count, config)`, y la prioridad de exposición usada por `rank_for_cupid`.
- `sparks.py`: `sparks_for(a_lists, b_lists, distance_km, labels) -> list[Spark]`: intereses compartidos (máx. 2) → estilo de vida (1) → rasgo (1) → `nearby` («Viven cerca», si `distance_km <= nearby_km`, 10 por defecto); máx. 4; etiquetas del catálogo (`INTEREST_LABELS`, …); sin coincidencias ⇒ lista vacía (la app muestra el estado natural).

### 2.4 Parámetros iniciales (A los propone; D los valida con simulaciones y propone la configuración recomendada)

`pairs_per_seed=6`, `max_active_pairs_per_person=30`, `scan_budget_rows=400`, `seeds_per_run=200`, `bucket_mix={affinity:0.35, moderate:0.15, explore:0.25, exposure:0.25}`, `new_profile_days=7`, `nearby_km=10`, `exposure_period_days=7`, `max_assignments_per_person_per_period=150`, `min_views_target_per_period=5` (objetivo blando: prioriza, nunca garantiza ni relaja), `max_assignments_per_pair=12`, `assignment_ttl_minutes=30`, `max_open_per_cupid=3`, `selection_window=60` (→ **200** tras la simulación de D1), `on_demand_seeds=10`, `reconcile_batch=500`, `reconcile_stale_hours=24`, `media_url_ttl_seconds=900`.

## 3. Integración entre módulos (B)

### 3.1 `profiles.application.matchmaking_facts` (interfaz pública de profiles para matchmaking)
- `candidate_facts(session, account_id, today) -> CandidateFacts | None` y `candidate_facts_many(session, ids, today) -> dict[UUID, CandidateFacts]`: `None`/ausente si la persona **no es visible** (usa `compute_eligibility`; nunca duplica la regla).
- `seeking_account_ids(session, after: UUID | None, limit) -> list[UUID]` (reconciliación/arranque del índice).
- `locality_distances_km(session, pairs: list[tuple[str, str]]) -> dict[tuple[str, str], float]` (`ST_Distance` sobre `geography`, la misma función que la búsqueda).
- `cupid_enabled(session, account_id, today) -> bool` (fila con `is_cupid` ∧ `cupid_ready`).
- `public_views_many(session, ids, today) -> dict[UUID, PublicProfile]` (`to_cupid_view`, sin fotos; una consulta por lista, sin N+1).
- Identidad en lote: `identity.application.facts.account_facts_many(session, ids)`.
- Fotos: `photos.application.queries.ready_photo_refs_many(session, ids) -> dict[UUID, list[PhotoRefLite]]` (id, posición, tamaño, encuadre; **sin** clave de almacenamiento) y `read_ready_variant(session, storage, account_id, position, variant) -> tuple[UUID, bytes] | None`.

### 3.2 Índice `matchmaking_candidates`
Se escribe **solo** desde matchmaking (`application/sync.py`: `refresh_candidate(session, account_id, now)`): lee `candidate_facts`; visible ⇒ upsert; no visible ⇒ borra la fila e invalida sus parejas (§3.4). Cambia algo relevante ⇒ revalida sus parejas activas.

### 3.3 Hub de cambios (sin dependencias circulares)
`core/account_changes.py`: `AccountChangeHub` con `listeners` y `async publish(session, account_id, reason)`; vive en `app.state.account_changes`. Lo llaman, **después de escribir y antes del commit**: `ProfileService` (perfil, roles, preferencias), `PhotoService` (foto lista, borrada, sustituida) y la creación de ese contenedor en las CLI. Matchmaking se registra como oyente (y también como `AccountLifecycleListener` de identity para eliminación de cuenta y consentimiento). La deshabilitación por CLI (`identity-disable`) no publica: la cubren la revalidación en vivo al entregar y la reconciliación (anotarlo).

### 3.4 Invalidación
Por persona X (bajo el bloqueo de su fila del índice): las parejas activas de X cuya compatibilidad recíproca ya no se cumple (o en las que X ya no es visible) pasan a `invalidated` con `invalid_reason`; sus asignaciones abiertas pasan a `invalidated`; se ajustan contadores. Coste O(parejas de X) ≤ `max_active_pairs_per_person`. Una pareja invalidada que vuelve a ser compatible se **reactiva** (misma fila, `revision + 1`); nunca se borra por regenerar.

## 4. API (B) — firmas ya escritas por el orquestador (`presentation/{schemas,routers}.py`, OpenAPI regenerado)

| Método y ruta | Respuesta | Notas |
|---|---|---|
| `GET /cupid/assignments` | `CupidAssignmentBatch` | Asignaciones abiertas del Cupido (expira las suyas vencidas). Sin efectos más allá. |
| `POST /cupid/assignments` `{want}` | `CupidAssignmentBatch` | Repone hasta `min(want, max_open_per_cupid)` abiertas; reposición bajo demanda acotada si no hay; `exhausted=true` si no quedan. Idempotente: repetir no crea más que el tope. |
| `GET /cupid/assignments/{id}` | `CupidAssignment` | Revalida en vivo. Ajena o desconocida ⇒ 404 `assignment_not_found` (misma respuesta). Vencida ⇒ 410 `assignment_expired`. Pareja ya no autorizada ⇒ 410 `assignment_unavailable` (y se invalida). |
| `POST /cupid/assignments/{id}/view` | `CupidAssignment` | Visualización real (idempotente; cuenta `viewed` en la exposición una sola vez). |
| `POST /cupid/assignments/{id}/preview-skip` | 204 | **Solo prueba** (`MATCHMAKING_PREVIEW_NAVIGATION`, por defecto activo en development/test e **imposible en producción**: validador de configuración). Cierra como `released`; nunca es un voto ni cuenta como evaluación. |
| `GET /media/assignments/{id}/{slot}/{position}/{variant}?exp&sig` | `image/webp` | Firma HMAC (clave derivada distinta de la de `/media/photos`) sobre `assignmentId|slot|position|variant|exp|photoId`; además, en cada petición: asignación abierta y vigente, pareja activa, cuenta activa y foto `ready` en esa posición. Cualquier fallo ⇒ el mismo 404. TTL = `min(media_url_ttl_seconds, expiración de la asignación)`; `Cache-Control: private, max-age` ≤ lo que quede. |

Todas con `require_ready_account`; además `cupid_enabled` (403 `cupid_role_required`). Límites de frecuencia por cuenta con el `RateLimiter` de identity (POST asignaciones 20/min; GET 60/min; view 120/min; preview-skip 60/min) ⇒ 429 `rate_limited` con `retryAfterSeconds`. No hay rutas para listar candidatos, consultar perfiles arbitrarios, preferencias, puntuaciones, exposición ni asignaciones de otros.

## 5. Modelo de datos — migración `0005_matchmaking` (B)

- `matchmaking_candidates(account_id PK FK accounts ON DELETE CASCADE, gender, birth_date, any_gender, accepted_genders text[], age_min, age_max, max_distance_km, locality_id, location geography(Point,4326), interests text[], lifestyle text[], traits text[], profile_version, preferences_version, active_pair_count int ≥ 0, last_found_count int NULL, scan_cursor uuid NULL, joined_at, last_seeded_at NULL, refreshed_at)`. Índices: GiST `location`; btree `(gender, birth_date)`; GIN `accepted_genders`; `(active_pair_count, last_seeded_at NULLS FIRST)`; `(refreshed_at)`. CHECK de géneros, edades (18 ≤ min ≤ max ≤ 99), distancia, `NOT (any_gender AND cardinality(accepted_genders) > 0)`.
- `matchmaking_pairs(id uuid PK, account_low, account_high FK accounts ON DELETE CASCADE, status ∈ {active, invalidated}, invalid_reason NULL, bucket, score smallint 0–1000, score_components jsonb pequeño, engine_version, revision int ≥ 1, low/high_profile_version, low/high_preferences_version, assigned_count int ≥ 0, viewed_count int ≥ 0, last_assigned_at NULL, created_at, updated_at, invalidated_at NULL, last_validated_at)`. `CHECK (account_low < account_high)` (orden canónico, sin autoemparejamiento); `UNIQUE (account_low, account_high)`; índice `(account_high)`; índice parcial de selección `(assigned_count, score DESC) WHERE status = 'active'`. **Preparado para la Fase 7:** el par canónico único es la base de «un solo match por pareja».
- `matchmaking_assignments(id uuid PK, pair_id FK pairs ON DELETE CASCADE, cupid_account_id FK accounts ON DELETE CASCADE, status ∈ {assigned, viewed, expired, invalidated, released, withdrawn, completed}, pair_revision, engine_version, assigned_at, expires_at, delivered_at NULL, viewed_at NULL, closed_at NULL, close_reason NULL)`. `UNIQUE (pair_id, cupid_account_id)` (un Cupido nunca recibe dos veces la misma pareja; una asignación **vencida sin verse** puede reabrirse en la misma fila). Índices parciales `(cupid_account_id, assigned_at) WHERE status IN ('assigned','viewed')`, `(pair_id) WHERE status IN (...)`, `(expires_at) WHERE status IN (...)`. `completed` queda **reservado para la Fase 6** (voto real); en la Fase 5 nada lo escribe.
- `matchmaking_exposure(account_id FK accounts ON DELETE CASCADE, period_start date, assigned int, viewed int, last_assigned_at, last_viewed_at, PK (account_id, period_start))`.
- `dev_synthetic_accounts(account_id PK FK accounts ON DELETE CASCADE, dataset text, seed int, created_at)`: marca las cuentas del generador sintético (D). En producción el índice de candidatos **excluye** cualquier cuenta marcada.
- Configuración del motor: en código y versionada (`EngineConfig.version` en cada pareja y asignación) + JSON opcional (`MATCHMAKING_CONFIG_PATH`). **Sin tabla** (no hay panel de administración; anotarlo).
- Downgrade: elimina solo estas tablas. Subida desde 0004 conserva todo.

### 5.1 Generación (B, `application/generation.py`)
`run_generation(sessionmaker, config, now, *, max_seeds, reconcile=True) -> GenerationReport`: (1) `pg_try_advisory_xact_lock` o sale; (2) reconcilia un lote de filas del índice no refrescadas en `reconcile_stale_hours` y siembra el índice con personas visibles que faltan; (3) semillas por `(active_pair_count, last_seeded_at NULLS FIRST)` con `active_pair_count < max_active_pairs_per_person`; (4) por semilla, **una** consulta acotada (`scan_budget_rows` filas desde `scan_cursor`, con vuelta al principio) que aplica TODOS los filtros recíprocos (géneros en ambos sentidos, ventanas de nacimiento en ambos sentidos con `birth_date_window` calculado en Python y pasado como parámetro —nunca `now()` en SQL—, `ST_DWithin` con la distancia de la semilla + comprobación con la del otro, sin pareja existente, `active_pair_count < tope`), y devuelve las opciones con su distancia; (5) `choose_partners` (A); (6) `INSERT … ON CONFLICT (account_low, account_high) DO UPDATE` que solo reactiva invalidadas; (7) actualiza contadores, `scan_cursor`, `last_found_count`, `last_seeded_at`. Transacción corta por semilla. **Comprobar con `EXPLAIN (ANALYZE, BUFFERS)`** filas examinadas y uso de índices (no fiarse de `LIMIT`).

### 5.2 Asignación (B, `application/assignment.py`)
Bajo `pg_advisory_xact_lock(50_002, hashtext(cupid))`: expira las vencidas del Cupido; si tiene menos de `want` abiertas: toma una ventana de `selection_window` parejas activas (índice parcial) que no contengan al Cupido, que no estén en su historial (`NOT EXISTS` sobre el UNIQUE) y con `assigned_count < max_assignments_per_pair`; obtiene exposición de sus miembros en lote; `rank_for_cupid` (A); **revalida en vivo** cada elegida (`candidate_facts_many` + `locality_distances_km` + `check_pair`; si falla ⇒ invalida y sigue); comprueba el tope de exposición por persona; evita repetir persona entre las abiertas del Cupido (diversidad); `UPDATE … SET assigned_count = assigned_count + 1 WHERE assigned_count < cap RETURNING` (tope estricto con concurrencia); crea/reabre la asignación; suma `assigned` a la exposición de ambos. Si no hay ⇒ reposición bajo demanda (`on_demand_seeds`, con *try-lock*: si otro proceso genera, no espera) y un segundo intento; si sigue sin haber ⇒ `exhausted=true`. Una asignación vencida sin `viewed` devuelve su plaza (`assigned_count - 1`). Retirar el rol Cupido o eliminar/deshabilitar la cuenta ⇒ sus abiertas pasan a `withdrawn`. Autorización para la Fase 6: `authorize_assignment(session, cupid_id, assignment_id, now) -> AuthorizedAssignment` (revalida todo; la usará el registro de votos).

## 6. Privacidad (todos)

Respuesta de una pareja: solo nombre de pila, edad, ciudad (nombre del municipio), profesión, bio, intereses, estilo de vida, rasgos, preguntas, fotos por URL ligadas a la asignación y chispas. Nunca: correo, fecha de nacimiento, género, preferencias, coordenadas, distancia, ids de cuenta o de foto, puntuación, cubo, exposición, otros Cupidos. Pruebas de proyección que lo comprueben (claves del JSON). Nunca registrar en logs ids de pareja junto a datos del perfil.

## 7. Móvil (C) — `apps/mobile/**`

- Tipos generados ya disponibles (`CupidAssignment`, `CupidAssignmentBatch`, `PairMember`, `Spark`, `AssignmentRequest`, `MatchmakingErrorCode`). Nunca editar `*.generated.ts`.
- `data/api/apiCupidRepository.ts`: repositorio de asignaciones (listar, pedir, obtener, confirmar visualización, `previewSkip`) sobre `ApiTransport`; `dispose()` incluido; errores tipados (`cupid_role_required`, `assignment_expired`, `assignment_unavailable`, `assignment_not_found`, `rate_limited`, red). Mapeo a `CandidatePair` de dominio (ids de persona opacos derivados de la asignación, URL absolutas, etiquetas desde el catálogo, chispas del servidor). La interfaz de repositorios gana un `CupidAssignmentsRepository` (solo fuente `api`); la demo conserva `CupidRepository` intacto.
- `features/cupid`: en cuentas, una baraja de asignaciones (`useAssignmentDeck`) separada de la demo. Estados: cargando, pareja disponible, sin parejas (`exhausted`), error con reintentar, asignación vencida (pide otra sin ruido), pareja ya no disponible (aviso breve y siguiente), sin rol Cupido. Confirmar `view` solo cuando la tarjeta actual se muestra realmente (pestaña activa); la siguiente se **precarga** (datos + `Image.prefetch` de la foto principal de cada persona), nunca más de `max_open`. **Sin votos en cuentas:** los botones «¡Flechazo!»/«No encajan» y el gesto no registran nada; se muestra un aviso claro («Las valoraciones llegarán pronto») y, si `previewNavigation`, un control **etiquetado como prueba** («Ver otra pareja · prueba, no cuenta») que llama a `preview-skip`. Chispas del servidor; sin chispas ⇒ «Dos formas diferentes de ver la vida. ¿Crees que podrían encajar?». Apertura del perfil individual con `ProfileDetailSheet`/`PhotoGallery`.
- Aislamiento: claves de consulta por ámbito, caché vaciada al cambiar de cuenta (ya existe), nada de la sesión anterior tras cerrar sesión; pruebas con `fakeApi`.
- La demo sigue igual (gestos y evaluaciones locales). Sin colores/tamaños literales; textos en español; foco visible solo con teclado; acciones en `Screen footer` visibles a 320×568.

## 8. Datos sintéticos, simulaciones, rendimiento y seguridad (D)

- `src/cupid_api/devtools/matchmaking/` (herramienta de desarrollo; puede escribir en tablas de varios módulos **solo** porque no es código de producto; documentarlo): `seed` (N cuentas, proporción de roles, ciudades, edades, géneros, preferencias, intereses, densidad, semilla, `--dataset`, `--with-photos` con las fotos sintéticas autorizadas de `apps/mobile/assets/demo-photos` procesadas por el pipeline real, `--dry-run`), `clean --dataset` (solo cuentas de `dev_synthetic_accounts`; ficheros incluidos; confirmación), `scenario` (escenario de aceptación del iPhone, §31 del encargo), `simulate` (en memoria con el dominio de A: estrategias A/B/C y barrido de parámetros), `bench` (PostgreSQL real; 100/1.000/10.000/100.000 si cabe). Guardas: se niega con `APP_ENV` staging/production, exige `--yes` para escribir, nombre de BD visible, idempotencia por `(dataset, seed)`; contraseña de las cuentas sintéticas aleatoria y mostrada una vez (o `SYNTHETIC_PASSWORD`), nunca en Git.
- Makefile (D): `matchmaking-seed`, `matchmaking-generate`, `matchmaking-stats`, `matchmaking-clean`, `matchmaking-simulate`, `matchmaking-bench`, `matchmaking-scenario` (nombres finales en el informe). La CLI de producto de B es `python -m cupid_api.modules.matchmaking.cli {generate,stats,reconcile,expire}`.
- Revisión de seguridad independiente (segunda pasada, tras A+B+C): hallazgos reproducidos con pruebas en `tests/security/phase5/`.

## 9. Archivos exclusivos

| Sub | Archivos |
|---|---|
| A | `apps/api/src/cupid_api/modules/matchmaking/domain/**` (salvo `model.py`, que puede ampliar sin romper firmas) · `apps/api/tests/matchmaking/domain/**` · `docs/phases/contracts/05-report-A.md` |
| B | resto de `modules/matchmaking/**` (incl. `presentation/**`, `cli.py`, `bootstrap.py`) · `apps/api/migrations/versions/0005_matchmaking.py` · `core/{account_changes,config}.py` · `main.py` · `api/v1/router.py` · `modules/profiles/application/{matchmaking_facts,service}.py` · `modules/profiles/presentation/routers.py` · `modules/photos/application/{queries,service,container}.py` · `modules/photos/bootstrap.py` · `modules/identity/application/facts.py` · `apps/api/tests/matchmaking/{conftest.py,helpers.py,test_*.py}` · `contracts/*` y `apps/mobile/src/contracts/*` (solo con `make contracts`) · `docs/phases/contracts/05-report-B.md` |
| C | `apps/mobile/**` (salvo `src/contracts/*`) · `docs/phases/contracts/05-report-C.md` |
| D | `apps/api/src/cupid_api/devtools/**` · `apps/api/tests/devtools/**` · `apps/api/tests/security/phase5/**` · `infra/e2e/phase5_*.py` · `infra/postgres/init/02-*.sql` · `Makefile` (solo objetivos `matchmaking-*`) · `docs/matchmaking/**` (informes de simulación y rendimiento) · `docs/phases/contracts/05-report-D.md` |
| Orquestador | este contrato, ADR, documentación general (README, CLAUDE, PROJECT_TREE, INDEX, PRODUCT, ARCHITECTURE, ROADMAP, CHANGELOG, QUALITY, phases/05) e integración final |
