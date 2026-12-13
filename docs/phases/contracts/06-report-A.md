# Informe del subagente A (Fase 6: persistencia, API e integración)

## Archivos
Nuevos: `apps/api/migrations/versions/0006_evaluations.py`; `modules/evaluations/{bootstrap,cli}.py`; `evaluations/infrastructure/models.py`; `evaluations/application/{context,errors,aggregates,activity,record,cycles,lifecycle,policy,invalidation,reconcile,queries,support_queries}.py`; `evaluations/presentation/routers.py` (real); `matchmaking/application/evaluation_hooks.py`; `profiles/application/evaluation_facts.py`; `tests/evaluations/{conftest,helpers,test_record,test_concurrency,test_aggregates,test_integration,test_cycles,test_lifecycle,test_api,test_policy,test_migration,test_ops}.py`.
Modificados: `core/config.py`, `.env.example`, `main.py`, `Makefile` (`evaluations-*`), `migrations/env.py`, matchmaking (`models`, `pairs`, `assignment`, `domain/{model,selection,config}`, `presentation/{routers,schemas}`), `devtools/matchmaking/bench.py`, y pruebas adaptadas (`tests/matchmaking/{test_api,test_assignment,test_media,test_ops}`, `tests/security/phase5/test_matchmaking_security.py`, `domain/test_affinity_selection.py`). Contratos regenerados (`contracts/openapi.json`, `api.generated.ts`).
No toqué los ficheros de B ni `infra/e2e/phase5_matchmaking.py`.

## Decisiones
- El listener del hub solo anota `material_change_at`; el barrido abre ciclos (evita inversión del orden de bloqueos).
- `EvaluationsLifecycle` se ejecuta antes que `MatchmakingLifecycle`. Una cuenta Cupid borrada: votos invalidados (`account_deleted`) y anonimizados; candidato borrado: votos desvinculados (FK `SET NULL`), `detached_at` lo sella el listener/barrido/reconcile.
- Tope por pareja: la política es la fuente única; al arrancar `apply_policy_cap` sustituye `max_assignments_per_pair` del motor por `support.max_evaluations_per_cycle` (default 15; small-community 10), sin fallar (ajuste del orquestador).
- `evaluation_priority` solo desempata DENTRO del mismo nivel de exposición (después de «menor exposición»), ajuste del orquestador; pruebas adaptadas.
- Una voto sobre una asignación no vista la cuenta como vista; la plaza de la pareja se devuelve siempre al cerrar.

## Desviaciones
- Índice extra `ix_matchmaking_pairs_priority` y carril de ventana (media ventana con priority > 0).
- Eliminado el CHECK `pair_with_assignment` (contrato §4): en el borrado de una pareja la FK2 pone `pair_id` a NULL antes de que se anule `assignment_id` y el CHECK inmediato lo rechazaba. La asignación puede sobrevivir sin pareja (no apunta a nadie).
- `new_account` lee `accounts.created_at` con SQL directo (`AccountFacts` no lo expone): pendiente en identity.
- Retirado el código de error `preview_navigation_disabled` (afecta a tipos TS: avisar a C). Retirado preview-skip entero (ruta, servicio, ajuste, campo `previewNavigation`).
- Edité fuera de mi lista: `migrations/env.py`, `devtools/matchmaking/bench.py`, `tests/security/phase5/...`, `core/config.py`.
- El downgrade 0006→0005 borra asignaciones de ciclos no vigentes (documentado en la migración).
- Reproducir una operación cuya asignación se desvinculó devuelve `operation_not_found` (caso raro).
- La política se registra en `evaluations_lifespan`; las pruebas con ASGITransport llaman a `register_policy` directamente.

## Comandos y resultados REALES (BD `cupid_test_a`, PostgreSQL real)
- `alembic upgrade head` / `check` / `downgrade 0005` / `upgrade head`: OK, sin deriva.
- `uv run ruff check . && ruff format --check . && mypy src tests`: limpio (284 ficheros formateados, 275 revisados por mypy).
- Suite completa antes de los ajustes del orquestador: **1421 passed** (8m08s).
- Tras los ajustes: `tests/evaluations tests/matchmaking tests/security tests/devtools` 823 passed + 1 corregido (reejecutado dentro de `tests/evaluations tests/matchmaking/domain`: 336 passed). No se reejecutó la suite completa tras los ajustes (identity/profiles/photos no se ven afectadas).
- `make contracts` y `make contracts-check`: OK.
- Solo automatizado; no hay pruebas en dispositivo.

## Pendiente
- D: `infra/e2e/phase5_matchmaking.py` aún usa preview-skip (líneas ~147, 185-193, 236).
- C: regenerar/consumir tipos sin `previewNavigation` ni `preview_navigation_disabled`.
- identity: exponer `created_at` en `AccountFacts`.
- Ejecutar la suite completa final tras integrar A+B+C+D.
