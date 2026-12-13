# Rendimiento de las evaluaciones (Fase 6)

Medición **real** con `devtools/evaluations/bench.py` sobre la BD dedicada `cupid_bench`. Es una medida de coste por operación y de comportamiento con volumen, **no** la capacidad en usuarios concurrentes de cupii.

## Entorno y método

- **Máquina:** contenedor Linux con 4 vCPU y 16 GB.
- **Base de datos:** PostgreSQL 16.16 con la configuración por defecto (`shared_buffers` 128 MB, `work_mem` 4 MB, `synchronous_commit` on, `fsync` on).
- **Cliente:** el cliente del bench corre en la misma máquina, en un único proceso Python que está al ~99 % de CPU durante las mediciones.
- **Datos de partida:** 96.445 parejas activas y 25.259 Cupidos sintéticos (dataset de la Fase 5).
- **Por volumen (1k, 10k, 100k y 1M votos acumulados):**
  1. Carga masiva de votos con sus asignaciones.
  2. Reconstrucción de agregados con `reconcile --fix` y verificación.
  3. Latencias medidas con el código real de la aplicación:
     - voto nuevo y reintento idempotente: `record_evaluation`, 600 y 300 muestras;
     - siguiente asignación: `top_up`, 700 muestras;
     - lecturas de «Mi actividad» e historial: 300 Cupidos con más votos.
  4. Concurrencia con 1, 10 y 50 trabajadores.
  5. «Pareja caliente»: 15 Cupidos votan la misma pareja a la vez, comparado con hacerlo repartidos.
  6. `EXPLAIN (ANALYZE, BUFFERS)` de las consultas clave y tamaños de tablas e índices.
- **Resultados brutos:** ejecución del 2026-12-13, ya con el arreglo de orden de `record.py` (ver «Incidencias»).

## Resultados (p50 / p95 / p99 en ms)

| Votos acumulados | Carga | Agregados `reconcile --fix` | Voto nuevo | SQL/voto | Reintento idempotente | Siguiente asignación (`top_up`) | Actividad | Historial (2 páginas) |
|---|---|---|---|---|---|---|---|---|
| 1.000 | 0,1 s | 0,8 s | 37 / 52 / 63 | 50,9 | 2,0 / 2,5 / 3,0 | 160 / 201 / 246 | 3,1 / 4,1 / 5,3 | 1,2 / 1,9 / 3,6 |
| 10.000 | 0,6 s | 8,2 s | 38 / 49 / 54 | 46,4 | 2,7 / 3,7 / 4,5 | 163 / 204 / 233 | 3,0 / 4,1 / 4,4 | 1,4 / 2,0 / 2,4 |
| 100.000 | 6,0 s | 71 s | 30 / 45 / 52 | 43,7 | 3,2 / 4,6 / 6,5 | 171 / 210 / 255 | 2,8 / 3,7 / 4,5 | 1,3 / 1,8 / 2,3 |
| 1.000.000 | 68 s | 599 s (verificación 163 s) | 34 / 45 / 56 | 46,5 | 2,4 / 3,2 / 4,1 | 155 / 178 / 232 | 2,5 / 3,7 / 5,4 | 2,4 / 3,1 / 3,5 |

**Lecturas de la tabla:**
- El reintento idempotente cuesta 3 consultas y la siguiente asignación unas 52 consultas.
- La latencia del voto y de las lecturas **no crece con el volumen**: todas las consultas usan índices.

### Concurrencia (votos/s · p50 · p95)

| Votos acumulados | 1 trabajador | 10 trabajadores | 50 trabajadores | Errores |
|---|---|---|---|---|
| 1.000 | 24,1 · 40 ms · 58 ms | 28,9 · 331 ms · 380 ms | 29,7 · 1,5 s · 3,0 s | 0 |
| 10.000 | 25,5 · 38 ms · 51 ms | 30,7 · 312 ms · 406 ms | 31,6 · 1,5 s · 2,6 s | 0 |
| 100.000 | 22,4 · 42 ms · 63 ms | 36,9 · 250 ms · 325 ms | 34,5 · 1,4 s · 2,3 s | 0 |
| 1.000.000 | 24,0 · 41 ms · 54 ms | 36,0 · 262 ms · 327 ms | 31,1 · 1,5 s · 2,6 s | 0 |

El rendimiento deja de subir a partir de unos 10 trabajadores porque **el cuello de botella es el cliente**: un solo proceso Python al ~99 % de CPU. No lo es PostgreSQL. Con varios procesos de API (uvicorn con varios workers) la cifra sería mayor; no se ha medido.

### Pareja caliente (15 votos simultáneos sobre la misma pareja)

| Votos acumulados | Misma pareja p50 / p95 | Repartidos p50 / p95 | Interbloqueos | Máx. esperando un bloqueo |
|---|---|---|---|---|
| 1.000 | 503 / 668 ms | 562 / 754 ms | 0 | 13 |
| 100.000 | 398 / 543 ms | 490 / 569 ms | 0 | 13 |
| 1.000.000 | 424 / 551 ms | 487 / 618 ms | 0 | 13 |

- Las esperas observadas son `Lock:tuple` y `Lock:transactionid`, en la fila del ciclo de la pareja, y la serialización es la buscada.
- No hubo interbloqueos ni errores.
- La pareja caliente no es más lenta que el reparto, porque el coste dominante es el del cliente.

### Tamaños (1M votos)

| Tabla | Total | Heap | Índices |
|---|---|---|---|
| `evaluations` | 517 MB | 204 MB | 312 MB |
| `evaluation_pair_cycles` (82.266 ciclos) | 23 MB | 16 MB | 7 MB |
| `evaluation_cupid_daily` (98.160 filas) | 19 MB | 11 MB | 8 MB |
| `matchmaking_assignments` (≈1M) | 386 MB | 168 MB | 219 MB |

- Cada voto ocupa ≈ 0,5 KB con sus índices.
- Hasta 100k votos, `matchmaking_assignments` ya ocupaba 177 MB solo de índices, cuando su heap era de 0,2–17 MB. Es inflado (*bloat*) de ejecuciones anteriores del bench de la Fase 5 sobre la misma BD, no un coste de la Fase 6. Se corrige con `REINDEX TABLE matchmaking_assignments` en la BD de bench.

## Planes de ejecución (`EXPLAIN ANALYZE`, 1M votos)

**Usan índice y tardan < 1 ms:**
- búsqueda por `operationId` y por asignación;
- `FOR UPDATE` del ciclo;
- votos de un ciclo (conciliación);
- totales, hoy y 30 días de «Mi actividad»;
- página de historial;
- conteo de ráfaga y deduplicación de señales.

**Las otras dos consultas medidas:**
- **Parejas respaldadas** (alimentación de la Fase 7): ≈ 11 ms con índice.
- **Recuento por estado** para `stats`: recorre `evaluation_pair_cycles` de forma secuencial (≈ 1 ms; tabla pequeña, solo para operación).

**Ventana de selección de la siguiente asignación** (exclusión `NOT EXISTS` por pareja, Cupido y ciclo):

| Votos | Tiempo | Plan |
|---|---|---|
| 1k | 8 ms | anti-join con *Materialize > Seq Scan* de `matchmaking_assignments` |
| 10k | 14 ms | igual |
| 100k | 23 ms (31 ms en la primera ejecución) | igual |
| 1M | 6,7 ms | *Index Scan* de `uq_matchmaking_assignments_pair_cupid` |
| 1M, ventana de 200, Cupido con 68 asignaciones y con 1 asignación (comprobación posterior) | 3–6 ms | índice |

## Optimización evaluada y descartada

- **Hipótesis:** el *Seq Scan* de la selección necesitaba un índice nuevo `(cupid_account_id, pair_id, evaluation_cycle)`.
- **Hallazgo:** la restricción única `(pair_id, cupid_account_id, evaluation_cycle)` ya sirve al anti-join. Con 1M filas el planificador la usa.
- **Por qué hay *Seq Scan* con menos volumen:** es una elección por coste con la tabla pequeña. Cuesta 8–31 ms frente a los ~160 ms totales de `top_up`.
- **Decisión:** no se añade el índice. No aportaría nada nuevo y encarecería cada inserción de asignación.

### Deuda registrada

- **Coste de `top_up`:** ~52 consultas por llamada; la ventana de selección de `matchmaking_pairs` es la parte cara. Se puede reducir agrupando el prebloqueo de exposición y las lecturas de fotos. Queda para cuando haya tráfico real que lo justifique.
- **Conciliación completa a 1M:** tarda 10 min y usa mucho espacio temporal (`temp_bytes`). Es una herramienta de operación, no del camino caliente. Para producción conviene conciliar por lotes o por ventana temporal.

## Incidencias que encontró el bench

En la primera ejecución, la conciliación final dio **2 ciclos con diferencias**: `decided_at` y `supported_at`, de microsegundos.

- **Causa:** dos votos concurrentes de la misma pareja con relojes de petición desordenados (`now` tomado antes de esperar el bloqueo del ciclo).
- **Arreglo en `record.py`:** el ciclo se bloquea antes de insertar el voto, y el instante del voto es monótono por ciclo (`max(now, last_vote_at + 1 µs)`).
- **Prueba de regresión:** `test_out_of_order_request_clocks_still_rebuild_exactly`. Falla sin el arreglo.
- **Comprobación:** en la segunda ejecución, la conciliación final a 1M votos dio **82.717 ciclos y 0 diferencias**.

## Repetirlo en Ubuntu

```bash
make services                  # PostgreSQL de Docker
make evaluations-bench-db      # crea/migra cupid_bench (BD dedicada, nunca la de desarrollo)
make matchmaking-bench         # si cupid_bench no tiene aún parejas (dataset de la Fase 5)
make evaluations-bench SIZES=1000,10000,100000           # ~15 min
make evaluations-bench SIZES=1000,10000,100000,1000000   # ~45 min y ~1,5 GB de disco
```

- El bench se niega a ejecutarse fuera de una BD `cupid_bench*` y exige `--yes`.
- Para guardar todos los datos en JSON: `BENCH_ARGS="--out /tmp/ev.json"`.
- Los números dependen del hardware; los de este documento son de un contenedor de 4 vCPU con PostgreSQL sin ajustar.
