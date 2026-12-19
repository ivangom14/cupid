# Informe del subagente A — Motor de recomendaciones (7B)

## Archivos
- Implementados: `connections/application/{generation,expiry,feed,stats,reconcile}.py`, `connections/cli.py`.
- Editados fuera de `connections` (solo lo acordado): `matchmaking/application/assignment.py::_selection_filter` (+`recommendation_lock IS NULL`); `evaluations/application/cycles.py` (`sweep_cycles` excluye parejas con bloqueo; `open_cycle` lo revisa de nuevo con la fila de la pareja bloqueada).
- Simulación: `devtools/connections/{__init__,simulate}.py`, `docs/connections/simulations.md`. Makefile: `connections-{generate,expire,stats,reconcile,purge,simulate}`.
- Pruebas: `tests/connections/test_engine_{helpers,generation,caps,expiry,feed,stats}.py`, `tests/connections/domain/{test_rules,test_policy}.py`, `tests/devtools/test_connections_simulate.py`.

## Decisiones
- `generate_one` (compartida por el bucle, la generación perezosa y `reconcile --fix`) respeta el orden oportunidad → participaciones → pareja: inserta primero la oportunidad dentro de un savepoint (las restricciones únicas arbitran a los generadores concurrentes), después bloquea la fila de la pareja y la revalida bajo bloqueo (activa, ciclo, `recommendation_lock IS NULL`) y solo entonces escribe evidencia, bloqueo y eventos. Cualquier fallo revierte el savepoint (`IntegrityError` ⇒ `conflict`, no-op idempotente).
- `plan_batch` es un prefiltro por lotes (sin N+1): pareja activa/ciclo/bloqueo, oportunidad previa o rechazo, match, `validate_members`, `can_connect_many`, y ordena por equilibrio de exposición. Los topes se comprueban dentro de la transacción de cada pareja (aplazar ⇒ `deferred_caps`).
- `generate_for_account` hace commit tras cada oportunidad (libera el bloqueo de pareja antes de bloquear nada más en el feed, evitando inversión de orden).
- `expire_due` usa `FOR UPDATE SKIP LOCKED` (nunca espera a una decisión en curso) y `close_opportunity`.
- Feed: elegibilidad con `load_profiles` + `account_facts_many` + `account_state` + `compute_completeness/compute_eligibility` (reglas puras ya existentes; no se creó función nueva). Revalidación: lectura sin bloqueo, y las que fallan se bloquean (por id), se recomprueban y se cierran. Orden: `rank_key` + id de participación como desempate (no depende de la otra persona). 410: `expired` solo para caducidad pura (`invalid_reason` NULL/`expired`); cualquier otro cierre ⇒ `unavailable`, de modo que la respuesta no revela un rechazo ajeno.
- `pending_celebrations` se llama como `matches_app.pending_celebrations(...)` (módulo importado); mis pruebas lo parchean a 0 con un fixture autouse.

## Desviaciones / pendientes (para el orquestador)
- `run_generation` añade el argumento opcional `max_batches` (el CLI lo usa); `generate_one`, `plan_batch`, `person_loads` son públicos en `generation.py`.
- `evaluations.application.evaluation_hooks.PAIRS_VIEW` no tiene la columna `recommendation_lock`: en `cycles.py` uso una vista local de solo lectura (`_PAIR_LOCKS`). Sugerencia: añadir la columna a `PAIRS_VIEW` (archivo de matchmaking, no mío).
- Rendimiento: `run_generation` recorre **todas** las parejas respaldadas en cada pasada (`supported_pairs` no filtra las que ya tienen oportunidad/bloqueo). Para cientos de miles conviene un filtro `only_unlocked` en `supported_pairs` (evaluations; lo medirá D).
- Los topes pueden sobrepasarse en 1 si el bucle y la generación perezosa crean a la vez para la misma persona (blandos por diseño).
- **Pruebas en BD propia**: la `cupid_test` compartida se corrompe si dos subagentes ejecutan a la vez (TRUNCATE concurrentes → fallos aleatorios). Usé `TEST_DATABASE_URL=…/cupid_test_a` (ya existía). `ruff format src tests` reformateó 18 ficheros, algunos de B (solo formato).
- Ruff sigue marcando 7 avisos en ficheros de B (`factory.py`, `test_decisions.py`, `test_lifecycle.py`); no los toqué.

## Pruebas reales
- `uv run pytest -q tests/connections/test_engine_*.py tests/connections/domain tests/devtools/test_connections_simulate.py tests/matchmaking/test_assignment.py tests/evaluations/test_cycles.py` → **134 passed** (77 s).
- `uv run ruff check src tests` → sin avisos en mis ficheros; `ruff format --check` limpio; `uv run mypy src` → sin errores (211 ficheros).
- CLI (`generate|expire|stats --json|reconcile|purge`) ejecutado contra `cupid_test_a`: correcto.

## Simulación (hipótesis sintéticas, ver `docs/connections/simulations.md`)
84 días, 300 personas, 60 Cupidos, 3 semillas: 327 de 1.544 parejas respaldadas → 327 oportunidades → 53 matches (16,3 % de las oportunidades; 17,6 matches/100 personas; 28,8 % de personas con match). TTL 7/14/30 d → 35/53/75 matches. Topes 5/10/20 casi no cambian el resultado (solo actúan en comunidad densa). 15 Cupidos con `sup-1` no respaldan nada; con `small-community` sí (261 parejas). Recomendaciones por persona: p90 4, máx. 7, Gini 0,36.
