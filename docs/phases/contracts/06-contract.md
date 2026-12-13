# Contrato de trabajo — Fase 6 (evaluaciones comunitarias, votaciones y respaldo de parejas)

Orquestador: define este contrato, escribe el esqueleto (esquemas, rutas, firmas de dominio), integra y valida. Decisiones: [ADR 0017](../../decisions/0017-evaluaciones-comunitarias-y-respaldo.md) y [ADR 0018](../../decisions/0018-ciclos-de-evaluacion.md).

## 0. Reglas comunes

- Lee CLAUDE.md, este contrato y los ADR 0016–0018. **Solo** tocas tus archivos exclusivos (§9). Si necesitas un cambio fuera, pídelo en tu informe.
- Python: Ruff + `mypy --strict` + pytest contra PostgreSQL real (`cupid_test`, ya en marcha en `localhost:5432`; nunca SQLite). TS: ESLint + Prettier + `tsc` + Jest.
- No inventes resultados: informa de lo ejecutado de verdad. No hagas commit ni push.
- Identidad solo del token (`require_ready_account`). Nunca `X-Dev-User-Id`, nunca ids de Cupido enviados por el cliente.
- Textos de UI en español; «¡Flechazo!» nunca es un match; sin deshacer, saltos, dudas ni motivos en Cupido.
- Informe final en `docs/phases/contracts/06-report-<X>.md`: archivos tocados, decisiones, desviaciones, pruebas reales (comando y resultado).

## 1. Vocabulario

- **Decisión** `fit` («¡Flechazo!») | `no_fit` («No encajan»).
- **Ciclo**: periodo de evaluación de una pareja (ADR 0018). `matchmaking_pairs.evaluation_cycle`.
- **Estado de respaldo** (`SupportState`): `pending`, `collecting`, `supported`, `not_supported`, `inconclusive`. **Estado del ciclo** (`CycleStatus`): `open`, `superseded`, `expired`. **Estado efectivo** para la Fase 7: `invalidated` si la pareja no está `active`.
- **Recogida abierta** (`evaluation_open`): la pareja pide más evaluaciones (ciclo `open` y estado `pending`/`collecting`).

## 2. Dominio (B) — `modules/evaluations/domain/` (funciones puras, sin BD)

Firmas fijadas por el orquestador en `domain/model.py`, `domain/policy.py`, `domain/support.py` y `domain/cycles.py` (esqueleto con `NotImplementedError`). B las implementa sin cambiar las firmas (si hace falta, lo justifica en su informe).

```python
# policy.py
@dataclass(frozen=True, slots=True)
class SupportPolicy:
    version: str = "sup-1"
    min_evaluations: int        # n mínimo para decidir
    min_fits: int               # Flechazos mínimos para `supported`
    support_threshold: float    # p mínima (0–1) que debe superar el límite inferior de Wilson
    confidence_z: float         # z de Wilson (p. ej. 1.0, 1.28, 1.64)
    max_evaluations_per_cycle: int  # objetivo/máximo por ciclo ⇒ `inconclusive`
    near_decision_margin: int   # votos que faltan para considerar «cerca de decidir» (prioridad)
@dataclass(frozen=True, slots=True)
class CyclePolicy:
    version: str = "cyc-1"
    min_cycle_interval_days: int = 14; max_cycles: int = 3; max_cycle_age_days: int = 180
    photo_jaccard_min: float = 0.5; bio_jaccard_min: float = 0.5
    tags_jaccard_min: float = 0.5; prompts_jaccard_min: float = 0.5
@dataclass(frozen=True, slots=True)
class AbusePolicy:
    version: str = "abu-1"
    votes_per_minute: int = 30; daily_cap: int = 300
    fast_vote_seconds: float = 1.5; burst_window_seconds: int = 60; burst_votes: int = 20
    new_account_days: int = 2; extreme_ratio_min_votes: int = 30; extreme_ratio: float = 0.95
@dataclass(frozen=True, slots=True)
class EvaluationsPolicy: support, cycle, abuse
PRESETS: dict[str, EvaluationsPolicy]  # al menos "default" y "small-community" (explícitos, versionados)
def load_policy(path: Path | None, preset: str = "default") -> EvaluationsPolicy  # JSON {preset?, support?, cycle?, abuse?}; claves desconocidas ⇒ ValueError
def validate_policy(p) -> EvaluationsPolicy
def policy_fingerprint(p) -> tuple[str, dict[str, Any]]  # (sha256 hex del JSON canónico, JSON)

# support.py
def wilson_bounds(fits: int, n: int, z: float) -> tuple[float, float]   # (0,1) con n=0 ⇒ (0.0, 1.0)
def decide(counts: SupportCounts, policy: SupportPolicy) -> SupportDecision  # determinista
def collecting_open(decision: SupportDecision, policy: SupportPolicy) -> bool
def assignment_priority(counts: SupportCounts, decision, policy) -> int     # 0..3 (ver §5.3)
def replay(votes: Sequence[VoteEvent], policy: SupportPolicy) -> CycleAggregate  # reconstrucción (orden: at, id)
def apply_vote(agg: CycleAggregate, vote: VoteEvent, policy) -> CycleAggregate   # incremental ≡ replay

# cycles.py
def fingerprint(raw: PresentationFacts) -> Fingerprint                      # hashes, sin texto
def material_change(baseline: Fingerprint, current: Fingerprint, policy: CyclePolicy) -> tuple[str, ...]  # motivos; vacío = menor
def new_cycle_due(cycle: CycleInfo, now: datetime, policy: CyclePolicy) -> NewCycleVerdict  # (due: bool, reason: 'material_change'|'expired'|None, close_status)
```

Tipos en `model.py`: `Decision` (StrEnum fit/no_fit), `SupportState`, `CycleStatus`, `SupportCounts(fits, no_fits)` (+ `n`), `SupportDecision(state, confidence: int 0–1000, lower: float, upper: float)`, `VoteEvent(id, at, decision, valid)`, `CycleAggregate(counts, state, confidence, first_vote_at, last_vote_at, supported_at, decided_at)`, `PresentationFacts(photo_ids, bio, tags, prompts, locality_id)`, `Fingerprint(photo_ids: tuple[str,...], bio: frozenset[str], tags: frozenset[str], prompts: frozenset[str], locality_id: str | None)` (+ `to_json`/`from_json`), `CycleInfo(cycle, opened_at, votes, material_change_at, status)`.

Reglas de `decide` (ADR 0017): `pending` con n=0; `supported` si `n ≥ min_evaluations ∧ f ≥ min_fits ∧ lower ≥ threshold`; `not_supported` si `n ≥ min_evaluations ∧ upper < threshold`; `inconclusive` si `n ≥ max_evaluations_per_cycle`; si no, `collecting`. `supported_at` = instante del voto que llevó por primera vez el ciclo a `supported` y que se conserva mientras siga respaldado (si sale, se borra; si vuelve, toma el nuevo instante). `decided_at` igual para cualquier estado final. Solo cuentan votos `valid`.

**Simulaciones (B, 6C)** — `apps/api/src/cupid_api/devtools/evaluations/simulate.py` (solo desarrollo; sin BD; reutiliza `decide`/`replay` y, para la asignación, `matchmaking.domain.selection.rank_for_cupid`) e informe `docs/evaluations/simulations.md`:
- reglas A, B, C (Beta-Binomial con previa Beta(2,2), sólo para comparar) y D; mínimos 3/5/10; umbrales 0,6/0,7/0,8; z 1,0/1,28/1,64; máximos 10/15/20;
- comunidades 10×3, 30×10, 100×20, 100×100, muchos candidatos/pocos Cupidos y al revés; participación regular/ocasional;
- Cupidos aleatorios, muy positivos, muy negativos, heterogéneos, coordinados (grupo que siempre vota `fit` a ciertas parejas); afinidad latente **artificial** (decirlo);
- métricas: parejas generadas, evaluadas, `supported`/`not_supported`/`inconclusive`/pendientes, evaluaciones por pareja hasta decidir (en asignaciones), variabilidad (varias semillas), falsos positivos respecto a la afinidad artificial, efecto de la manipulación, Gini de evaluaciones entre parejas y entre candidatos;
- escenarios del enunciado: 5/5, 4/1, 3/3, 1/9, 15/15 bajo cada configuración;
- recomendación de **≥ 3 configuraciones** comparadas y una inicial (+ preset de comunidad pequeña), con ventajas e inconvenientes. Fija los valores por defecto en `PRESETS`.
- CLI: `python -m cupid_api.devtools.evaluations.simulate [--quick]` (reproducible con semillas). Pruebas en `tests/evaluations/domain/` y `tests/devtools/test_evaluations_simulate.py`.

## 3. API (A) — esqueleto ya escrito por el orquestador

Esquemas en `modules/evaluations/presentation/schemas.py`; códigos de error añadidos a `MatchmakingErrorCode` (un único enum para `/cupid/*`). Rutas (`modules/evaluations/presentation/routers.py`, prefijo `/cupid`, identidad solo del token, rol de Cupido activo):

| Método y ruta | Respuesta | Errores |
|---|---|---|
| `POST /cupid/assignments/{assignmentId}/evaluation` `{decision, operationId}` | 201 `EvaluationReceipt` (nuevo) · 200 (repetición: `replayed: true`) | 403 `cupid_role_required`; 404 `assignment_not_found` (ajena/desconocida, idéntico); 410 `assignment_expired`/`assignment_unavailable`; 409 `evaluation_conflict`/`operation_id_reused`; 422; 429 `rate_limited`/`daily_limit_reached` (+ `retryAfterSeconds`) |
| `GET /cupid/evaluations/operations/{operationId}` | 200 `EvaluationReceipt` (`replayed: true`) | 404 `operation_not_found` (también de otro Cupido) |
| `GET /cupid/activity` | 200 `CupidActivity` | 403 |
| `GET /cupid/evaluations?cursor&limit` | 200 `EvaluationHistoryPage` (solo decisión y fecha; nunca perfiles ni fotos) | 403, 422 (cursor inválido) |

- El recibo incluye **solo** la actividad del propio Cupido (`activity`), nunca contadores ni estado de la pareja ni nada de otros Cupidos.
- `POST /cupid/assignments/{id}/preview-skip` y el ajuste `MATCHMAKING_PREVIEW_NAVIGATION` **se retiran** (era un salto de prueba). `CupidAssignmentBatch.previewNavigation` se elimina.
- Límite por minuto con el limitador de identidad (`evaluations:vote:<cuenta>`, `AbusePolicy.votes_per_minute`); límite diario en BD (`evaluation_cupid_daily`, bajo el bloqueo del Cupido).

## 4. Modelo de datos — migración `0006_evaluations` (A)

- `matchmaking_pairs`: `evaluation_cycle int NOT NULL DEFAULT 1 CHECK ≥ 1`, `evaluation_open bool NOT NULL DEFAULT true`, `evaluation_priority smallint NOT NULL DEFAULT 0 CHECK 0..3`. Índice de selección `ix_matchmaking_pairs_selection` pasa a `WHERE status='active' AND evaluation_open`. `UNIQUE (id, account_low, account_high)` (destino de la FK compuesta).
- `matchmaking_assignments`: `evaluation_cycle int NOT NULL DEFAULT 1`; `uq_matchmaking_assignments_pair_cupid` pasa a `(pair_id, cupid_account_id, evaluation_cycle)`; `UNIQUE (id, pair_id, cupid_account_id, evaluation_cycle)`.
- `matchmaking_exposure`: `evaluated int NOT NULL DEFAULT 0` (+ `last_evaluated_at`).
- `evaluations`: `id uuid PK`, `operation_id uuid NOT NULL`, `cupid_account_id uuid NULL → accounts ON DELETE SET NULL`, `pair_id`, `member_low`, `member_high`, `assignment_id` (NULL solo si desligado), `cycle int NOT NULL`, `decision text CHECK IN ('fit','no_fit')`, `created_at timestamptz DEFAULT now()`, `assignment_delivered_at timestamptz NULL` (para la señal de voto rápido), `policy_version`, `cycle_policy_version`, `engine_version`, `status text CHECK IN ('valid','invalidated') DEFAULT 'valid'`, `invalid_reason`, `invalidated_at`, `invalidated_by`, `detached_at`. Restricciones: §ADR 0017 punto 3 + `CHECK (status='valid') = (invalid_reason IS NULL)`, `CHECK ((pair_id IS NULL) = (assignment_id IS NULL))`, `CHECK (cupid_account_id IS NOT NULL OR status='invalidated')`, `UNIQUE (cupid_account_id, operation_id)`, `UNIQUE (assignment_id)`, `UNIQUE (pair_id, cupid_account_id, cycle)`, FK compuestas con `ON DELETE SET NULL (assignment_id, pair_id, member_low, member_high)`. Índices: `(cupid_account_id, created_at DESC, id DESC)` (historial y actividad), `(pair_id, cycle) WHERE status='valid'`.
- `evaluation_pair_cycles`: PK `(pair_id, cycle)` → pairs `ON DELETE CASCADE`; `status` (`open`/`superseded`/`expired`), `support_state`, `fits`, `no_fits`, `valid_count` (CHECK = fits+no_fits), `distinct_cupids`, `confidence smallint 0..1000`, `first_vote_at`, `last_vote_at`, `supported_at`, `decided_at`, `policy_version`, `cycle_policy_version`, `opened_at`, `closed_at`, `close_reason`, `baseline_low jsonb`, `baseline_high jsonb`, `material_change_at`, `material_change_reasons text[]`. Índice parcial `(support_state) WHERE status='open'` y `(material_change_at) WHERE material_change_at IS NOT NULL AND status='open'`.
- `evaluation_cupid_daily`: PK `(cupid_account_id, day)` → accounts CASCADE; `fits`, `no_fits` (≥ 0), `last_at`.
- `evaluation_policies`: PK `version`; `kind` (`support`/`cycle`/`abuse`), `policy jsonb`, `sha256`, `first_activated_at`, `last_activated_at`.
- `evaluation_signals`: `id`, `cupid_account_id` → accounts CASCADE, `kind` (`fast_vote`, `burst`, `new_account`, `extreme_ratio`, `daily_cap_hit`, `conflict_attempt`, `op_reuse_attempt`), `created_at`, `evaluation_id NULL → evaluations ON DELETE SET NULL`, `detail jsonb` (sin datos personales; solo cifras). Índice `(cupid_account_id, created_at)`.
- `evaluation_audit`: `id`, `at`, `actor` (texto de operador o `system`), `action` (`invalidate`, `reconcile_fix`, `policy_activated`, `new_cycle`), `detail jsonb`.
- Migración reversible (`downgrade` restaura la Fase 5 si no hay votos; con votos, el downgrade los borra solo en bases locales: documentar). `alembic check` sin deriva. Ningún dato de la Fase 5 se pierde (pareja → ciclo 1, asignaciones → ciclo 1; las `completed` no existían).

## 5. Aplicación (A) — `modules/evaluations/application/`

### 5.1 Registrar (`record.py`)
`record_evaluation(session, ctx, cupid_id, assignment_id, decision, operation_id, now) -> Receipt` siguiendo ADR 0017 §4–5. Pasos: bloqueo del Cupido → ¿op ya existe? → ¿asignación ya votada? → límite diario → `matchmaking.application.assignment.authorize_assignment` (no duplicar reglas) → `matchmaking.application.evaluation_hooks.complete_assignment(...)` (asignación `completed`, `close_reason='evaluated'`, exposición `evaluated += 1` para ambos miembros; la plaza de la pareja se mantiene) → insertar voto → `apply_vote` sobre la fila del ciclo (`SELECT … FOR UPDATE`, crearla si no existe con `opened_at`) → huella base si es el primer voto del ciclo → `set_pair_evaluation_state(pair_id, cycle, open, priority)` → actividad diaria (`INSERT … ON CONFLICT DO UPDATE`) → señales → commit. Reintento ante `DeadlockDetected`/`SerializationFailure` (3) con el mismo `operation_id`. Una `IntegrityError` de unicidad se resuelve releyendo (replay/409).

### 5.2 Matchmaking (A edita `matchmaking`; nadie más)
- Nuevo `matchmaking/application/evaluation_hooks.py`: `complete_assignment`, `set_pair_evaluation_state`, `open_new_cycle(session, pair_id, new_cycle, now)` (cierra asignaciones abiertas del ciclo anterior con `new_cycle`, pone `assigned_count=0`), `pair_members(session, ids)`, `active_pairs_of(session, account_id)`.
- `close_with_slots`: la plaza de la **pareja** se devuelve siempre que una asignación se cierra sin voto (vista o no); la de **exposición** solo si no se vio (como antes).
- Selección (`_assign_new`): `PairModel.evaluation_open`, ciclo vigente en la asignación (`evaluation_cycle`), excluir parejas ya **votadas o vistas** por ese Cupido **en el ciclo vigente**, y pasar `evaluation_priority` a `PairCandidate` (campo nuevo, por defecto 0). `rank_for_cupid` lo usa **después** de «personas por debajo del objetivo de vistas» y **antes** de «menor exposición», sin tocar la mezcla de cubetas (exploración y equilibrio se conservan). Asignación por debajo del tope `max_assignments_per_pair` (por ciclo; al arrancar se exige `max_assignments_per_pair == max_evaluations_per_cycle`, una sola fuente: la política).
- `authorize_assignment`/`_validate`: la asignación de un ciclo anterior ya no es válida (`unavailable`).
- Retirar `preview_skip` (ruta, servicio, ajuste, esquema) y sus pruebas; adaptar `infra/e2e/phase5_matchmaking.py` (D lo hace en la 6E si A no llega).

### 5.3 Prioridad (dominio B, persistida por A)
`assignment_priority`: 0 si la recogida está cerrada o sin votos; 1 «en curso»; 2 si faltan ≤ `near_decision_margin` votos para alcanzar `min_evaluations` o para que Wilson pueda decidir; 3 reservado (sin uso en sup-1). Nunca supera las restricciones ni las cubetas.

### 5.4 Ciclos (`cycles.py`)
Oyente del hub `core.account_changes` (registrado en `evaluations/bootstrap.py` **después** de matchmaking) y barrido periódico (bucle de la API, mismo intervalo que la generación; CLI `cycles`). Usa `profiles.application.evaluation_facts.presentation_facts_many(session, ids)` (A crea este fichero nuevo en `profiles`; reutiliza consultas existentes de `profiles`/`photos`, sin texto en la salida que no sea necesario para el *hash*).

### 5.5 Actividad (`activity.py`) y consultas para la Fase 7 (`support_queries.py`)
- Actividad: totales, hoy, 7 y 30 días, últimos 14 días (con ceros), última evaluación, `dailyLimit`, `remainingToday`, todo desde `evaluation_cupid_daily` (UTC). Historial por cursor opaco (`created_at`, `id`) solo con decisión y fecha.
- `supported_pairs(session, *, cursor, limit) -> SupportedPairsPage` (`pair_id`, `account_low`, `account_high`, `cycle`, `support_state`, `valid_count`, `fits`, `confidence`, `policy_version`, `supported_at`, `pair_status`) y `contributing_evaluations(session, pair_id, cycle) -> list[(evaluation_id, cupid_account_id, decision, created_at)]`. Sin ruta HTTP. Docstring: la Fase 7 **debe** revalidar con `authorize`/`compute_eligibility` antes de proponer.

### 5.6 Ciclo de vida
Oyente de `identity`: al eliminar la cuenta de un Cupido, invalidar (`account_deleted`) y anonimizar sus votos, recalcular los agregados afectados y borrar su actividad diaria y señales. Al eliminar a un candidato, `matchmaking` borra sus parejas ⇒ los votos quedan desligados (`detached_at` lo pone el oyente **antes** del borrado de matchmaking o una consulta posterior; elige y documenta).

### 5.7 CLI y operación (`modules/evaluations/cli.py`, Makefile)
`stats` (agregados, distribución de estados, señales recientes, sin datos personales), `reconcile [--fix]`, `cycles`, `invalidate --evaluation <id>|--cupid <id> --reason <fraud_confirmed|technical_error> --actor <texto> [--confirm]` (dry-run por defecto; auditado), `policy` (muestra la política activa y su historial). Make: `evaluations-stats`, `evaluations-reconcile` (`FIX=yes`), `evaluations-cycles`, `evaluations-invalidate`, `evaluations-policy`.

## 6. Privacidad (todos)

- El Cupido nunca ve votos, contadores, estado ni confianza de una pareja; ni identidad, número o reputación de otros Cupidos. Los candidatos tampoco (no hay ruta).
- Ni rankings de atractivo ni porcentajes de rechazo por persona: no se calculan agregados por candidato salvo los de exposición existentes.
- Historial: sin perfiles ni fotos (la autorización de fotos sigue ligada a una asignación **abierta**; una `completed` ya no sirve fotos).
- Logs sin ids de operación en claro junto a datos personales; errores sin datos del usuario.

## 7. Móvil (C) — `apps/mobile/**`

- Repositorio `apiCupidRepository`: `evaluate(assignmentId, decision, operationId)`, `getOperation(operationId)`, `getActivity()`, `listHistory(cursor)`. Errores traducidos (`evaluation_conflict` y `operation_id_reused` ⇒ «ya registrada» sin reintento; `daily_limit_reached`; 410 ⇒ no disponible). Retirar `previewSkip`.
- `useAssignmentDeck`: `evaluate(decision)` con `operationId` generado una vez por tarjeta (`expo-crypto` `randomUUID` si ya está instalado; si no, la utilidad existente del proyecto); avance optimista a la siguiente pareja precargada; envío con reintentos acotados (red o 5xx: 3 intentos con espera 0,5/1,5/4 s y el **mismo** `operationId`; 401 lo resuelve el transporte con la renovación de la Fase 3); estados `pending → sending → confirmed | rejected | failed`; cola en **memoria**, por ámbito de cuenta, como mucho `maxOpen` operaciones; al cerrar sesión o cambiar de cuenta se descarta (sin peticiones de la cuenta anterior: `ScopeDisposedError`). Si falla del todo: aviso «No se ha podido guardar tu evaluación» con «Reintentar» (mismo `operationId`); la pareja vuelve a estar disponible si su asignación sigue abierta. Nada de votación offline ilimitada.
- Contadores: solo con la confirmación del servidor (`receipt.activity` ⇒ `setQueryData` de la actividad). Nunca se incrementan de forma optimista.
- `AssignmentScreen`: `PairCard voting`, `ActionBar` (Flechazo / No encajan), gesto, `FlechazoMoment` (rápido, no bloqueante, respeta movimiento reducido), háptica si existe. Estados: cargando, disponible, evaluación pendiente (indicador discreto «Guardando…»), registrada («¡Flechazo enviado!» / «Evaluación guardada»), error + reintentar, asignación caducada / «Esta pareja ya no está disponible», sin parejas («Has evaluado todas las parejas disponibles por ahora» + «Vuelve más tarde para descubrir nuevas parejas»), sin rol, límite diario. Fuera el aviso «Las valoraciones llegarán pronto…» y el botón de prueba.
- «Mi actividad como Cupido» en Perfil: en cuentas, datos de `GET /cupid/activity` (parejas evaluadas, Flechazos, No encajan, hoy / 7 días / 30 días, actividad reciente de 14 días en barras sencillas con tokens); en la demo, lo local de siempre. Sin «parejas unidas», matches, aciertos, rankings ni reputación; hueco preparado («Cuando haya parejas que se conozcan gracias a la comunidad, lo verás aquí»).
- Demo intacta y sin peticiones reales; cuentas nunca caen al mock. Caché por ámbito (`cupii.scope.*`), vaciada al cambiar de cuenta.
- Pruebas Jest/RNTL: gesto y botones, animación, contadores solo tras confirmar, precarga, reintentos con el mismo `operationId`, 409/410/429, cambio de cuenta y cierre de sesión durante un envío, Mi actividad, regresión de la demo.

## 8. Calidad, seguridad y rendimiento (D, 6E; tras integrar A)

- Revisión de seguridad independiente (lista del enunciado §32) con pruebas en `tests/security/phase6/` e informe `06-report-D-security.md`.
- Datos sintéticos de evaluaciones (`devtools/evaluations/seed.py`, `clean.py`; solo bases locales `cupid*` y entorno de desarrollo; solo votos de cuentas sintéticas marcadas; dry-run + `CONFIRM=yes`) y escenario del iPhone (`make evaluations-scenario`).
- Benchmark con PostgreSQL real (1.000 → 1.000.000 evaluaciones si cabe): registro, agregados, actividad, siguiente asignación, p50/p95/p99, RPS, SQL por operación, EXPLAIN, esperas por bloqueo, CPU, memoria, tamaños; pareja caliente con votos concurrentes. Informe `docs/evaluations/performance.md` con hardware y cómo repetir en Ubuntu.
- E2E real (uvicorn + PostgreSQL): `infra/e2e/phase6_evaluations.py` con el escenario de aceptación (§34 del enunciado).

## 9. Archivos exclusivos

| Subagente | Archivos |
|---|---|
| **A** (persistencia, API, integración) | `apps/api/src/cupid_api/modules/evaluations/**` **salvo** `domain/{policy,support,cycles}.py`; `modules/matchmaking/**`; `modules/profiles/application/evaluation_facts.py` (nuevo); `core/config.py`; `main.py`; `api/v1/router.py`; `migrations/versions/0006_evaluations.py`; `tests/evaluations/**` salvo `tests/evaluations/domain/**`; `tests/matchmaking/**`; `apps/api/.env.example`; `Makefile` (solo objetivos `evaluations-*` y retirada de preview); `contracts/**` y `apps/mobile/src/contracts/*.generated.ts` (solo vía `make contracts`) |
| **B** (dominio de respaldo y simulaciones) | `modules/evaluations/domain/{policy,support,cycles}.py`; `tests/evaluations/domain/**`; `devtools/evaluations/simulate.py` (+ `__init__.py`); `tests/devtools/test_evaluations_simulate.py`; `docs/evaluations/simulations.md` |
| **C** (móvil) | `apps/mobile/**` salvo `src/contracts/*.generated.ts` |
| **D** (6E) | `tests/security/phase6/**`; `devtools/evaluations/{seed,clean,scenario,bench}.py`; `tests/devtools/test_evaluations_*` (salvo simulate); `infra/e2e/phase6_evaluations.py`; `infra/e2e/phase5_matchmaking.py`; `docs/evaluations/performance.md`; objetivos `evaluations-{seed,scenario,clean,bench,e2e}` del Makefile |
| **Orquestador** | `model.py` de dominio y esqueleto; documentación (README, phases, ADR, ROADMAP, PROJECT_TREE, ARCHITECTURE, PRODUCT, QUALITY, CHANGELOG, CLAUDE.md); integración final |
