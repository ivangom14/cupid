# Fase 8 — Informe del subagente A (resolvers, listeners, comprobaciones, API `/safety`, CLI, pruebas)

## Archivos
- **safety**: `domain/content.py`, `presentation/{schemas,dependencies,mapping,routers}.py`, `application/{stats,locks}.py` (+`lock_scope`), `cli.py` (`safety stats|reconcile [--fix] [--blocks N]`).
- **matchmaking**: `application/{safety_hooks,safety_locks}.py` (nuevos), `assignment, sync, generation, serving, connection_hooks`, `infrastructure/search.py`, `bootstrap.py`, `presentation/routers.py`.
- **evaluations**: `application/record.py` (bloqueos de seguridad antes de bloqueos de fila), `presentation/routers.py`.
- **connections**: `application/safety_hooks.py` (nuevo), `safety, revalidation, decisions, authorization, matches, generation, feed, serving, bootstrap`, `presentation/{schemas,routers}.py` (`RESTRICTED` en elegibilidad y estado de match).
- **profiles/photos**: `profiles/application/matchmaking_facts.py` (`now` opcional ⇒ filtra cuentas sin DISCOVER), `profiles/presentation/routers.py`, `photos/presentation/routers.py`.
- **tests**: `tests/safety/` (7 módulos, 46 pruebas).
- Sin cambios de migración ni de modelos (el CHECK existente ya admite `released`).

## Decisiones / desviaciones
- `can_connect(_many)`, `candidate_facts*`, `validate_*` ganan `now` (y `context`) opcionales; los llamadores sin `now` (p. ej. `devtools/matchmaking/scenario.py`) no aplican filtro de seguridad.
- Bloqueo ⇒ match `ended`/`end_reason=safety` y oportunidad cerrada `invalidated` (motivo "safety"), sin recuperación. Restricción `contact` ⇒ match `restricted` solo para la persona restringida (la otra ve `unavailable`); restricciones/inactividad pausan (no cierran) la oportunidad.
- Asignación propia del Cupido bloqueador ⇒ `released`/`safety_exit`; la de la persona bloqueada ⇒ `invalidated`/`blocked`.
- Orden de bloqueos: advisory de seguridad compartidos, ordenados en una pasada (`lock_scope`, `lock_assignment_scope`), antes de bloqueos de fila.
- Rutas: `member(capability)`; suspensión ⇒ solo cuenta/seguridad; borrar foto permitido con restricción de publicación.
- `operationId` de `POST /safety/blocks` se acepta pero no se persiste (idempotencia por bloqueo activo único); reintento ×3 ante deadlock.
- Riesgo residual: posible deadlock raro del top-up (bloqueos de fila de `_apply_invalid`) con bloqueos de seguridad compartidos.
- Efecto colateral: ejecuté `ruff format/--fix` sobre carpetas amplias en el arranque; pudo reformatear/ordenar imports en archivos de B (sin cambio de contenido).
- BD adicionales creadas: `cupid_test_a`, `cupid_test_a2`, `cupid_test_a3` (plantilla de a).

## Resultados REALES (PostgreSQL real, `cupid_test_a*`)
- Base previa (solo esqueleto): connections+matchmaking+evaluations+phase5/6/7 → 791 passed.
- Final: `tests/safety tests/matchmaking/test_assignment.py tests/evaluations` → 314 passed. `tests/connections` → 185 passed. `tests/matchmaking` (resto) + `security/phase5,6,7` → todo pasa (500 passed en la tanda f2; sus 15 fallos y 8 errores fueron solo de `tests/connections` por deadlocks en TRUNCATE al compartir BD con una ejecución previa; repetidos limpios arriba en a3: 185 passed).
- `ruff check`/`format --check` limpios en mis rutas; `mypy src tests` → sin errores (447 ficheros).
- Fuera de mi alcance (tanda profiles/photos/openapi): `tests/profiles/test_contracts.py` (2) falla por **contratos obsoletos** → ejecutar `make contracts` (nuevas rutas/esquemas); `tests/test_openapi.py::test_docs_disabled_in_production` falla por la guarda de B (`PHOTO_PUBLICATION_POLICY=pre_review` en producción) — el test debe fijar esa variable.

## Pendiente
- Regenerar contratos (orquestador). Ajustar test de openapi/config (B). Revisión de deadlock top-up. Limitar `reconcile --fix` a los últimos N bloqueos (diseño actual).
