# Informe del subagente B (Fase 5): persistencia, integración y API

Sin commits. Resultados reales abajo (PostgreSQL local, `cupid_test`).

## Validación ejecutada
- `ruff check .` OK · `ruff format --check .` OK (225 ficheros) · `mypy src tests` OK (217 ficheros).
- `pytest -q` (suite completa): **1126 passed**, 6 warnings, 401 s (926 previas + 200 nuevas).
- `alembic check`: sin drift. `make contracts-check`: "Contratos al día" (no hizo falta `make contracts`:
  el esquema OpenAPI no cambia; el docstring de la ruta de media se pasó a comentario para no alterarlo).
- Por fichero (`tests/matchmaking/`): index 12, equivalence 4, migration 4, generation 10, invalidation 11,
  assignment 17, api 13, media 19, hub 4, cases 5, ops 7 (no incluye `domain/` de A).

## Ficheros (bajo `apps/api`)
- Núcleo: `core/account_changes.py` (hub), `core/config.py` (intervalo del generador, `matchmaking_preview_navigation`,
  `matchmaking_config_path`, `assignment_media_signing_key()` HMAC derivada; guarda de producción), `main.py`.
- Otros módulos: `identity/application/facts.py` (`account_facts_many`), `photos/application/{queries,service,container}.py`,
  `photos/bootstrap.py` (publican `photo` en `_finalize`/`delete`), `profiles/application/{service,matchmaking_facts}.py`
  (publica `profile`/`roles`/`preferences` antes del commit), `profiles/presentation/routers.py`.
- Migración `migrations/versions/0005_matchmaking.py` + `migrations/env.py`.
- `modules/matchmaking/`: `infrastructure/{models,search}.py`; `application/{errors,context,media,pairs,sync,generation,
  assignment,serving,queries}.py`; `bootstrap.py`; `cli.py` (`generate`, `stats`, `reconcile`, `expire`);
  `presentation/{errors,mapping,routers}.py`.
- Tests: `tests/matchmaking/{conftest,helpers,test_*}.py` (reusa el Harness de identity, reloj falso).

## Decisiones
- Hub síncrono en la transacción del productor (publica tras escribir y antes del commit); matchmaking es oyente
  y también `AccountLifecycleListener` (registrado tras perfiles y fotos).
- Un único constructor SQL del predicado recíproco (`reciprocal_predicate`) para búsqueda e invalidación;
  equivalencia con `check_pair` del dominio probada con datos aleatorios con semilla (ratio compatible 2%-98%).
- Distancia exacta inclusiva (`ST_Distance/1000`) + `ST_DWithin` (+1 m) como prefiltro indexable.
- `active_pair_count` siempre RECONTADO, nunca incrementado.
- Orden de bloqueo: candidatos (por id) -> exposición (ordenada) -> pares (por id) -> asignaciones; advisory lock por Cupido
  (`50002`) y del generador (`50001`, sesión guarda dedicada mientras corren las transacciones por semilla).
- Topes estrictos con `UPDATE ... WHERE contador < tope RETURNING` / `ON CONFLICT DO UPDATE ... WHERE` en savepoints por par.
- Revalidación en vivo (hechos actuales + distancia + `check_pair`) al listar, obtener, ver y completar.
- Media ligada a la asignación: clave HMAC derivada distinta de `/media/photos`, `exp` alineado a medio TTL y acotado a la
  caducidad de la asignación; 404 uniforme ante cualquier fallo; mapeo hueco->miembro por `slot_order` (sha256).
- Bucle en segundo plano `matchmaking_lifespan`: desactivado con intervalo 0 o `app_env == "test"`.
- Rate limits (limitador de identity): POST 20/min, GET 60, view 120, skip 60.

## Desviaciones respecto al contrato
- `run_generation(sessionmaker, ctx, now, ...)` recibe `ctx` (que contiene la config), no `config`.
- `authorize_assignment` recibe `ctx` y `top_up` el sessionmaker (reintentos de interbloqueo, 3 intentos).
- `GET /cupid/assignments` también revalida y descarta pares inválidos; `exhausted=false`.
- La reactivación (`revision+1`) ocurre también en el refresco (`revalidate_pairs`), no solo en la generación.
- Quien desactiva y reactiva "busco pareja" obtiene nuevo `joined_at` (cuenta como "nuevo").
- `identity-disable` no publica en el hub: lo cubren la revalidación en vivo y `reconcile`.
- Reconcile usa un cursor en memoria (`ReconcileState`); sin tabla de configuración.
- Reintento por interbloqueo solo en top-up; la expiración en segundo plano confía en la siguiente iteración.
- El hueco `assigned` de exposición se devuelve al expirar/retirar una asignación nunca vista y en `released` (preview-skip)
  solo si no se vio.

## Casos A-E (interpretación mía, a confirmar)
A compatible; B edad no recíproca; C distancia = mínimo de los dos límites; D género unilateral / lista vacía no es "cualquiera";
E cambio tras emparejar -> invalidación y revalidación en la entrega.

## EXPLAIN (ANALYZE, BUFFERS), 5000 candidatos sintéticos (60 municipios, distribución zipf), 15000 pares, tras ANALYZE
Script temporal fuera del repo (scratchpad). Datos ficticios; tablas truncadas después.
- Búsqueda (`search_statement`, presupuesto 400, tope 30):
  - Semilla en municipio pequeño (50 km): Index Scan `ix_matchmaking_candidates_location` (GiST, `&& _st_expand`),
    25 filas devueltas, 133 descartadas por filtro, Nested Loop Anti Join contra `uq_matchmaking_pairs_members`
    (Index Only Scan, Heap Fetches 0, 25 loops). 212 buffers, **6,1 ms** (frío), planificación 0,8 ms.
  - Semilla en Barcelona (50 km): mismo plan, 132 filas, 677 descartadas, 655 buffers, **1,15 ms**.
  - Sin escaneo secuencial ni all-against-all; el coste crece con la densidad local, acotado por `LIMIT budget`.
- Selección de ventana (pares activos por `assigned_count, score DESC`, NOT EXISTS de asignaciones, LIMIT 60):
  Index Scan `ix_matchmaking_pairs_selection` + Incremental Sort (clave presorted) + Anti Join; 69 filas leídas,
  70 buffers, **0,22 ms**.
- Aviso: el planificador estima 1 fila en candidatos (estadísticas de PostGIS/`&&` con expansión calculada); el plan es
  correcto pero la estimación es baja. Con 5000 filas no hay problema; a escala real conviene re-medir.

## Pendiente / a revisar
- Medir con volúmenes mayores (50k+) y concurrencia real; la cifra de 6 ms incluye caché fría.
- Confirmar la interpretación de los casos A-E con el orquestador.
- Interbloqueos: solo se reintenta en top-up; la expiración/generación dependen de la siguiente iteración.
- `tests/matchmaking/domain/` (A) no se ha tocado; su resultado cuenta dentro de las 1126.
- Documentación (README/ROADMAP/CHANGELOG/QUALITY/PROJECT_TREE/ADR) no actualizada: corresponde al orquestador.
