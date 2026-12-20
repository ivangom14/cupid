# Rendimiento de seguridad y moderación (Fase 8)

Medición **real** con PostgreSQL 16.16 (configuración por defecto, `shared_buffers=128MB`) en la BD dedicada `cupid_bench8`, ejecutada el 2026-12-20 por el subagente D2. Mide el coste **por operación a nivel de aplicación** (funciones reales, sin HTTP, JSON ni verificación de token); no es la capacidad en usuarios concurrentes. Las latencias HTTP de extremo a extremo salen del E2E (`infra/e2e/phase8_trust_safety.py`, ~35 s para 69 comprobaciones sobre 6 oportunidades).

## Hardware y método

- **Máquina:** `nproc` = 4 (Intel Xeon @ 2,10 GHz), memoria 16.473.128 kB (≈ 15,7 GiB), Python 3.13.18. PostgreSQL, la aplicación y el generador de carga comparten la máquina; el cliente es **un único proceso Python**. La máquina se compartía con otras ejecuciones del proyecto (carga media ≈ 2-3 durante las mediciones): las cifras absolutas llevan ruido; las comparaciones entre tamaños son fiables, las comparaciones con la Fase 7 solo orientativas (ver «Comparación»).
- **Script propio:** `infra/e2e/phase8_bench.py --sizes 1000,10000,100000` (no edita `devtools/moderation/bench.py`, que solo lee lo que haya en la BD). Para cada tamaño reconstruye con SQL por lotes:
  - 2N cuentas (mín. 2.000) y **N bloqueos** (1 por bloqueador; 12 % levantados, la mitad dentro del enfriamiento de 90 días);
  - restricciones en el 5 % de las cuentas (los 5 tipos, un tercio caducadas, un tercio con fin y un tercio indefinidas);
  - N/10 casos (mín. 200; 2 % restringidos, 4 prioridades y varios estados), 2 denuncias por caso, medidas (casos de prioridad 0) y N/10 entradas de auditoría.
- **Funciones medidas (reales):** `authorize_pairs`, `blocked_pairs`, `is_blocked`, `safety_of_many`, `authorize_cupid_members`, la exclusión SQL de la búsqueda (`not_blocked` + `restricted_accounts`), `blocks.block_account`, y del panel `cases.list_cases`, `cases.overview` y `cases.case_detail` (incluye el alta encadenada en la auditoría y el `commit`).
- **EXPLAIN:** se capturan las SELECT reales de la primera ejecución de cada operación y se ejecutan con `EXPLAIN (ANALYZE, BUFFERS)`; se marca todo `Seq Scan` de más de 1.000 filas.
- **Feed, decisión, lista de matches:** `devtools.connections.bench --sizes 1000,10000,100000` sobre la misma BD (con la Fase 8 integrada). **Siguiente asignación (`top_up`) y voto:** `devtools.evaluations.bench` (ver límites abajo).
- Datos sintéticos de volumen, solo en BD de pruebas; no demuestran corrección funcional (eso lo hacen las pruebas y el E2E).

## Resultados — seguridad y panel (p50 / p95 / p99 en ms)

| Operación (muestras) | 1.000 bloqueos | 10.000 | 100.000 |
|---|---|---|---|
| `authorize_pairs`, 50 pares, contexto recomendación (200) | 9,74 / 11,71 / 18,33 | 10,73 / 12,01 / 14,63 | 10,12 / 11,39 / 34,42 |
| `authorize_pairs`, 2 pares, contexto decisión (300) | 4,92 / 6,18 / 11,53 | 4,93 / 6,03 / 7,69 | 5,18 / 6,33 / 8,04 |
| `blocked_pairs`, 50 pares, generación con enfriamiento (200) | 2,97 / 3,98 / 4,41 | 4,08 / 4,94 / 5,96 | 3,29 / 4,07 / 6,21 |
| `is_blocked`, 1 par (300) | 1,52 / 2,05 / 2,50 | 1,45 / 1,97 / 2,32 | 1,43 / 2,01 / 2,47 |
| `safety_of_many`, 50 cuentas (300) | 2,11 / 2,55 / 3,11 | 2,33 / 3,09 / 3,49 | 2,40 / 2,95 / 3,47 |
| `authorize_cupid_members`, Cupido + 20 (200) | 6,05 / 7,15 / 8,83 | 5,86 / 6,84 / 7,39 | 6,16 / 7,00 / 7,33 |
| Búsqueda: `not_blocked` + sin DISCOVER, 200 candidatas (100) | 2,51 / 3,33 / 5,38 | 2,67 / 3,23 / 3,66 | 3,85 / 4,81 / 5,77 |
| `block_account` (alta, sin oyentes; 100) | 5,12 / 6,76 / 10,30 | 5,26 / 8,59 / 35,16 | 5,06 / 6,54 / 10,35 |
| Panel: cola de casos, 50, sin filtros (100) | 2,65 / 3,13 / 6,63 | 3,07 / 3,95 / 6,46 | **9,22 / 10,82 / 13,99** |
| Panel: cola filtrada (abierta + prioridad 0 + categoría) (100) | 2,20 / 2,86 / 4,13 | 2,30 / 2,97 / 4,21 | 2,64 / 3,20 / 5,12 |
| Panel: resumen `overview` (60) | 5,80 / 7,56 / 11,89 | 5,92 / 7,30 / 8,65 | 8,67 / 10,33 / 14,24 |
| Panel: detalle de caso + auditoría + commit (60) | 12,45 / 17,86 / 33,11 | 12,33 / 16,18 / 29,35 | 13,50 / 18,62 / 29,90 |

Filas por tamaño (100.000): 200.000 cuentas, 100.000 bloqueos, 10.000 restricciones, 10.000 casos, 20.000 denuncias, 2.500 medidas, 10.000 entradas de auditoría. Carga: 10,8 s / 11,1 s / 16,0 s. Tamaño en disco (MB, con índices) a 100.000: `user_blocks` 31,0 · `accounts` 42,6 · `account_restrictions` 2,0 · `moderation_cases` 3,4 · `moderation_reports` 7,3 · `moderation_audit_log` 3,0.

**Lectura:**
- La comprobación de bloqueos y de restricciones **no crece con el volumen** (de 1k a 100k bloqueos las latencias son planas; las diferencias son ruido). Cada llamada ejecuta un número constante de consultas (3-4 para `authorize_pairs`, 1 para `blocked_pairs`/`safety_of_many`), todas con índice a 100k: `ix_user_blocks_blocker_created`, `uq_user_blocks_active`, `ix_account_restrictions_active`, `pk_accounts`; ejecución en servidor de 0,03-0,43 ms.
- El bloqueo en la búsqueda de parejas cuesta ~1,5 ms de servidor por 200 candidatas (anti-join con `ix_user_blocks_blocker_created` / `ix_user_blocks_blocked`).
- El detalle de caso (13,5 ms) está dominado por las escrituras de auditoría y el `commit`, no por las lecturas (< 0,1 ms cada una con `ix_moderation_reports_case`, `ix_moderation_actions_case`, `pk_*`).
- **Hallazgo D-06 (baja):** la cola **sin filtros** y el resumen hacen `Seq Scan` + ordenación sobre `moderation_cases` (10.000 filas a 100k: 7,8 ms de servidor la cola, 2,4 + 1,8 ms el resumen). Crecen linealmente con el número de casos; con la cola filtrada por estado se usa `ix_moderation_cases_queue` (0,39 ms). Propuesta: índice parcial `ON moderation_cases (priority, created_at, id) WHERE status IN ('open','in_review','awaiting_info','escalated')` y que la pestaña por defecto del panel pida `status=open_queue`. No urgente: con 100.000 casos la cola sin filtros costaría del orden de 80 ms.

## Resultados — feed, decisión y matches (Fase 7 re-ejecutada con la Fase 8 integrada)

`devtools.connections.bench` (150 muestras salvo indicación; p50 / p95 / p99 ms) sobre 1k / 10k / 100k oportunidades, 0 bloqueos en el volumen (las sondas no tienen bloqueos: miden el coste fijo de las comprobaciones de seguridad):

| Operación | 1.000 | 10.000 | 100.000 | Fase 7 (100.000) |
|---|---|---|---|---|
| Feed «Para ti» | 64,35 / 72,85 / 76,41 | 66,74 / 74,12 / 76,29 | 66,54 / 73,57 / 78,41 | 50,75 / 56,87 / 58,91 |
| Generación perezosa de una persona | 50,22 / 58,93 / 69,74 | 45,17 / 66,78 / 75,74 | 51,93 / 66,76 / 82,39 | 30,6 / 42,13 / 46,04 |
| Decisión nueva «Me interesa» | 31,59 / 39,40 / 44,91 | 32,06 / 43,26 / 50,76 | 34,07 / 44,51 / 58,93 | 21,41 / 26,78 / 29,25 |
| Decisión repetida (replay) | 1,97 / 2,60 / 3,14 | 1,86 / 2,41 / 2,61 | 1,98 / 2,69 / 3,02 | 2,03 / 2,54 / 4,24 |
| Segunda aceptación = creación de match | 41,50 / 47,42 / 53,93 | 36,51 / 45,97 / 49,08 | 41,37 / 52,06 / 55,23 | 28,83 / 39,45 / 45,92 |
| Lista de matches | 20,31 / 22,74 / 25,15 | 19,16 / 21,37 / 22,08 | 19,97 / 23,09 / 23,73 | 13,36 / 17,05 / 22,67 |
| «Mi impacto» (200) | 16,99 / 19,76 / 21,84 | 17,54 / 19,92 / 22,70 | 18,53 / 21,14 / 23,12 | 15,13 / 18,82 / 22,52 |
| Misma pareja, 2 aceptaciones simultáneas (60) | 70,27 / 80,45 / 82,46 | 71,25 / 81,90 / 87,45 | 77,23 / 86,91 / 92,83 | 43,68 / 53,66 / 60,08 |

- Consultas SQL: feed **44** (Fase 7: 40), decisión nueva **30** (22), replay 3 (3): el número no depende del volumen (sin N+1).
- Concurrencia: 60 parejas con dos aceptaciones a la vez → **150/150 matches esperados, 0 duplicados, 0 violaciones**; 180 peticiones simultáneas p50 2,2 s (cola en un único proceso Python), 0 fallos.
- Pasada completa de generación (100k): 9,61 s (12.152 parejas recorridas, 12.001 con oportunidad, 150 creadas): la corrección D-06 de la Fase 7 (`only_unlocked`) sigue en pie. `expire_due`: 1.990 cerradas en 10,58 s.

**Comparación con la Fase 7 (honesta):** en esta ejecución casi todas las operaciones salen entre 1,2× y 1,9× más lentas que en `docs/connections/performance.md`. Dos factores: (a) la máquina estaba más cargada (otras ejecuciones del proyecto en paralelo; la operación que no toca la Fase 8, `Mi impacto`, sube un 22 %, y la lista de matches un 49 %); (b) la Fase 8 añade 4 consultas al feed y 8 a la decisión (comprobación de bloqueos y restricciones con `authorize_pairs`, bloqueos de seguridad compartidos). Las latencias siguen planas con el volumen. **No se ha aislado la parte atribuible a la Fase 8** (haría falta repetir ambas versiones en la misma sesión con la máquina en reposo): se recomienda esa repetición antes de dar la cifra por definitiva.

## Resultados — siguiente asignación y voto (Fase 6 re-ejecutada)

`devtools.evaluations.bench --sizes 1000,10000 --min-pairs 2000` sobre 10.000 cuentas sintéticas (`mm-bench-*`, 11.762 parejas abiertas). **Límite honesto:** el volumen de votos efectivo fue 0 y 1.249 (el generador está acotado por las parejas disponibles, no se alcanzaron 10.000); no se ejecutó 100k ni 1M. Es suficiente para el coste por operación, que no depende del volumen de votos.

| Operación | 0 votos | 1.249 votos | Fase 6 (1k / 100k votos) |
|---|---|---|---|
| `top_up` (siguiente asignación, 700) | 130,79 / 159,59 / 192,99 · 82 SQL | 135,59 / 162,23 / 212,40 · 74 SQL | 160 / 201 / 246 · ~52 SQL; 171 / 210 / 255 |
| Voto nuevo `record_evaluation` (600) | 66,26 / 78,54 / 91,05 · 73 SQL | 66,31 / 78,43 / 90,64 · 72 SQL | 37 / 52 / 63 · 51 SQL; 30 / 45 / 52 |
| Voto repetido (replay, 300) | 8,54 / 11,03 / 13,12 · 10 SQL | 9,40 / 11,60 / 13,69 · 10 SQL | 2,0 / 2,5 / 3,0 · 3 SQL |
| 1 / 10 / 50 trabajadores (votos/s) | 14,1 / 19,3 / 20,4 | 13,7 / 21,3 / 22,6 | — |
| Pareja caliente (15 votos a la vez, p50) vs repartidos | 715 vs 819 ms · 0 interbloqueos | 662 vs 709 ms · 0 interbloqueos | «no es más lenta que repartidos» |

- Sin errores ni interbloqueos en concurrencia. Ningún `Seq Scan` en el `EXPLAIN` de las consultas del voto.
- **Hallazgo D-07 (baja, rendimiento):** el voto repetido pasa de 3 a 10 consultas (y de ~2 a ~9 ms) y el voto nuevo de ~51 a ~72 consultas: el reintento idempotente toma ahora los bloqueos de seguridad y revalida antes de reconocer que ya existía. Es correcto para la seguridad, pero un reintento legítimo podría responderse con la comprobación de `operationId` primero (solo lectura) y revalidar solo lo no idempotente. No bloquea: 66 ms por voto.

## EXPLAIN y límites

- A 1k, 10k y 100k bloqueos **ninguna** consulta de bloqueos, restricciones, `authorize_*` o detalle de caso hace `Seq Scan` de más de 1.000 filas; solo la cola sin filtros y el resumen del panel (D-06). Los `Seq Scan` pequeños (`consent_records`, `account_restrictions` en tamaños bajos) los elige el planificador por ser tablas diminutas.
- Un bloqueo por bloqueador: no se midió un «bloqueador compulsivo» con miles de bloqueos (el índice `ix_user_blocks_blocker_created` lo cubre; el límite de 20 bloqueos/min lo acota).
- 1.000.000 de bloqueos no se ha ejecutado.
- Sin HTTP, JSON ni token; un solo proceso cliente; máquina compartida.

## Repetir

```bash
# BD (como superusuario necesitas PostGIS; en local: CREATE DATABASE cupid_bench8 TEMPLATE cupid_e2e7)
cd apps/api && DATABASE_URL=postgresql+psycopg://cupid:…@127.0.0.1:5432/cupid_bench8 uv run alembic upgrade head
DATABASE_URL=… uv run python ../../infra/e2e/phase8_bench.py --sizes 1000,10000,100000 --out /tmp/p8.json
DATABASE_URL=… uv run python -m cupid_api.devtools.connections.bench --sizes 1000,10000,100000 --yes --out /tmp/conn.json
DATABASE_URL=… uv run python -m cupid_api.devtools.matchmaking.seed --users 10000 --dataset bench --no-photo-files --dense-madrid --yes
DATABASE_URL=… uv run python -m cupid_api.devtools.evaluations.bench --sizes 1000,10000 --min-pairs 2000 --yes --out /tmp/ev.json
```

## Correcciones aplicadas después de medir (orquestador, 2026-12-20)

Ninguna de las dos se ha vuelto a medir con el benchmark. Las cifras de arriba son anteriores a ellas.

- **D-06:** la migración `0008` y el modelo tienen dos índices nuevos:
  - `ix_moderation_cases_order (priority, created_at, id)`, para la cola sin filtros;
  - `ix_moderation_cases_open_order`, el mismo índice parcial sobre los estados abiertos.

  `alembic check` no detecta deriva. No se ha repetido el EXPLAIN a 100k.
- **D-07:** el voto repetido con el mismo `operationId`, asignación y decisión se responde ahora con una lectura previa sin bloqueos, porque el voto es inmutable. Así deja de tomar los bloqueos de seguridad. El resto de casos (voto nuevo, `operationId` reutilizado) sigue por la ruta con bloqueos. No se ha repetido la medición. Se espera volver a unas 3–4 consultas, como en la Fase 6.
