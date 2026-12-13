# Informe D2 — Fase 6: datos sintéticos, escenario, E2E y rendimiento

**Autoría:** el subagente D2 escribió el código de esta tarea y se detuvo dos veces por límites de uso: primero el de 5 horas y después el semanal, sin llegar a ejecutar nada ni a redactar este informe. El **orquestador** revisó lo que dejó, lo ejecutó, corrigió lo necesario, completó el benchmark y escribió este informe y [performance.md](../../evaluations/performance.md).

## Archivos

| Archivo | Qué es |
|---|---|
| `apps/api/src/cupid_api/devtools/evaluations/seed.py` | Votos sintéticos reproducibles con los **servicios reales** (`top_up` + `record_evaluation`). Solo cuentas marcadas en `dev_synthetic_accounts`. Tiene `--dry-run` |
| `apps/api/src/cupid_api/devtools/evaluations/clean.py` | Borra **solo** los votos, la actividad y las señales de un dataset sintético, y después reconcilia. Es un simulacro salvo con `--yes` (en Make, `CONFIRM=yes`). Cuenta los votos de otras cuentas para demostrar que no los toca |
| `apps/api/src/cupid_api/devtools/evaluations/scenario.py` | Escenario del iPhone sobre el dataset `escenario` de la Fase 5: Cupidos extra, votos previos e instrucciones (`setup`, `show`, `reset`, `clean`) |
| `apps/api/src/cupid_api/devtools/evaluations/bench.py` | Benchmark con PostgreSQL real (ver performance.md) |
| `apps/api/tests/devtools/test_evaluations_tools.py` | Guardas de entorno y base de datos, simulacro, limpieza selectiva y semilla |
| `infra/e2e/phase6_evaluations.py` | E2E real (uvicorn + PostgreSQL `cupid_e2e6`) |
| `infra/e2e/phase5_matchmaking.py` | Sin `preview-skip`: vota la asignación o la deja caducar |
| `infra/postgres/init/02-create-bench-db.sql` | Crea también `cupid_e2e6` |
| `Makefile` | `evaluations-seed`, `-scenario`, `-scenario-show`, `-scenario-reset`, `-clean`, `-bench-db`, `-bench`, `-e2e` |

Las guardas de las herramientas reutilizan `devtools/matchmaking/common.py`. Se niegan a ejecutarse en staging o producción y con bases que no sean locales `cupid*`. El benchmark exige además una base cuyo nombre contenga `bench`.

## Resultados reales (orquestador, 2026-12-13)

| Comprobación | Resultado |
|---|---|
| `make evaluations-e2e` (uvicorn + `cupid_e2e6`) | ✅ **61/61** en 30 s |
| `make matchmaking-e2e` (Fase 5, sin `preview-skip`) | ✅ **34/34** en 25 s |
| `scenario setup` en una base aparte (`cupid_scen6`) | ✅ 22 parejas, 32 votos previos e instrucciones impresas |
| CLI `stats` y `reconcile` | ✅ `reconcile` limpio (13 ciclos) |
| `clean` | ✅ El simulacro no borra nada. Con `--yes` borra solo los 32 votos, 4 filas diarias y 36 señales del dataset, y reconcilia los 13 ciclos afectados (`votesOfOthersKept` = 0, porque no había otros votos) |
| `tests/devtools/test_evaluations_tools.py` | ✅ dentro de `make check` |
| Benchmark | ✅ de 1.000 a 1.000.000 de evaluaciones; ver [performance.md](../../evaluations/performance.md) |

## Hallazgos del benchmark

1. **Reconstrucción no exacta con relojes desordenados (corregido).** Tras las pruebas concurrentes, la reconciliación final encontró 2 ciclos con `decided_at` o `supported_at` distintos en microsegundos. Contadores y estados coincidían.
   - **Causa:** el instante del voto era el `now` de la petición. Dos peticiones concurrentes sobre la misma pareja pueden llegar al bloqueo del ciclo en orden distinto al de sus `now`, así que `replay` en orden `(created_at, id)` no reproducía el orden real.
   - **Corrección (`record.py`):** se bloquea la fila del ciclo **antes** de escribir el voto, y el instante del voto es `max(now, último voto del ciclo + 1 µs)`.
   - **Regresión:** `test_out_of_order_request_clocks_still_rebuild_exactly`, que falla sin la corrección.
2. **Selección de la siguiente pareja con *Seq Scan* sobre `matchmaking_assignments`** con volúmenes intermedios (8–31 ms, exclusión «ya vista o votada por este Cupido en el ciclo»). La restricción única `(pair_id, cupid_account_id, evaluation_cycle)` ya sirve al anti-join y con 1M filas el planificador la usa (3–7 ms). **No se añade índice:** no aportaría y encarecería cada asignación. El coste de `top_up` (~160 ms, ~52 SQL) queda como deuda; ver [performance.md](../../evaluations/performance.md) §«Optimización evaluada y descartada».
