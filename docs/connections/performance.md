# Rendimiento de recomendaciones, decisiones y matches (Fase 7)

Medición **real** con `devtools/connections/bench.py` sobre la BD dedicada `cupid_bench7` (PostgreSQL 16.16, configuración por defecto). Mide el coste **por operación a nivel de aplicación** (sin HTTP, JSON ni verificación de token; para eso están las latencias del E2E) y el comportamiento con volumen. **No** es la capacidad en usuarios concurrentes de cupii.

## Entorno y método

- **Máquina:** 4 vCPU (Intel(R) Xeon(R) Processor @ 2.10GHz), memoria 16473128 kB, Python 3.13.18. PostgreSQL, la aplicación y el generador de carga comparten la máquina; el cliente es **un único proceso Python**.
- **Volumen (datos de benchmark):** por tamaño `N` (oportunidades) se **reconstruye** con SQL del servidor: N/2 personas sintéticas (mínimo 2000), una pareja `supported` con su ciclo por oportunidad, 2 participaciones (estados mezclados), 8 % de oportunidades `matched` con su match (10 % de ellos finalizados), 12 % `expired`, 10 % `declined`, 2 % abiertas pero vencidas, y 5 evidencias de atribución (con sus evaluaciones sueltas) por oportunidad. Son filas **de volumen**, etiquetadas en `dev_synthetic_accounts` (dataset `bench7`); **no** demuestran que la aceptación mutua funcione (eso lo hacen los tests y el E2E).
- **Sondas (todo por los servicios reales):** 600 personas (300 parejas compatibles, indexadas con `refresh_candidate`) con pareja `supported`. Sus oportunidades las crea la **generación real** (150 por la vía perezosa, 150 en una pasada completa de `run_generation`). Después:
  - feed, decisión nueva, replay y creación de match (150 parejas secuenciales);
  - lista de matches, «Mi impacto» y `expire_due`;
  - concurrencia: 60 parejas con **dos aceptaciones simultáneas sobre la misma pareja** y 90 parejas distintas con 180 peticiones a la vez.
- `EXPLAIN (ANALYZE, BUFFERS)` de **todas** las SELECT que ejecutan feed, decisión, lista de matches e impacto (capturadas en vivo con sus parámetros).
- **Resultados brutos:** ejecución del 2026-12-19 (`make connections-bench SIZES=1000,10000,100000`). **1.000.000 no se ha ejecutado** (opcional; estimación sin medir: la carga escala ~linealmente, ≈ 11 min y ≈ 1 GB en `connection_evidence`).

## Resultados (p50 / p95 / p99 en ms; 150 muestras salvo indicación)

| Operación | 1.000 | 10.000 | 100.000 |
|---|---|---|---|
| Feed «Para ti» (`build_feed` + proyección, 5 ítems) | 35.34 / 41.14 / 46.21 | 40.15 / 46.44 / 52.04 | 50.75 / 56.87 / 58.91 |
| Feed de personas con muchas participaciones (bulk) | 42.12 / 57.66 / 62.13 | 59.74 / 75.72 / 82.45 | 79.86 / 98.8 / 107.45 |
| Generación perezosa de una persona (`generate_for_account`) | 21.89 / 30.21 / 38.83 | 26.14 / 34.68 / 36.37 | 30.6 / 42.13 / 46.04 |
| Decisión nueva «Me interesa» | 15.44 / 20.04 / 23.69 | 16.47 / 21.62 / 28.32 | 21.41 / 26.78 / 29.25 |
| Decisión repetida (replay) | 1.25 / 1.57 / 1.78 | 1.35 / 1.84 / 2.2 | 2.03 / 2.54 / 4.24 |
| Segunda aceptación = creación del match | 19.17 / 24.21 / 25.25 | 21.78 / 27.16 / 34.34 | 28.83 / 39.45 / 45.92 |
| Lista de matches (probes, 1 match) | 10.27 / 12.97 / 14.17 | 10.94 / 13.8 / 16.2 | 13.36 / 17.05 / 22.67 |
| Lista de matches (personas con más matches) | 10.22 / 13.01 / 13.31 | 11.41 / 13.25 / 13.79 | 15.48 / 17.69 / 18.37 |
| «Mi impacto» (Cupido con más evidencias) | 11.18 / 14.25 / 15.93 | 12.6 / 15.67 / 17.32 | 15.13 / 18.82 / 22.52 |

- Decisiones: 22 consultas SQL (nueva), 3 (replay); feed: 40 consultas; ninguna es N+1 (el número no depende del volumen).
- Carga del volumen: 1.000 → 0.7 s, 10.000 → 3.2 s, 100.000 → 66.1 s (personas aparte: 0.0 s, 0.6 s, 10.0 s).

### Generación y caducidad

| Oportunidades en BD | Pasada completa `run_generation` | Parejas recorridas | Creadas | Omitidas (bloqueo / ya con oportunidad) | `expire_due` (vencidas cerradas) |
|---|---|---|---|---|---|
| 1.000 | 1.7 s | 1.300 | 150 | 1.030 / 120 | 15 en 0.07 s |
| 10.000 | 2.94 s | 10.300 | 150 | 8.950 / 1.200 | 195 en 0.72 s |
| 100.000 | 47.23 s | 100.300 | 150 | 88.150 / 12.000 | 1.990 en 8.13 s |

**Hallazgo de rendimiento (D-06, media):** la pasada periódica recorre **todas** las parejas `supported` aunque ya tengan oportunidad o estén bloqueadas (con 100.300 parejas tarda ~47 s; el bucle corre cada 60 s). Crece linealmente: pasaría del intervalo con ~130.000 parejas respaldadas. Solución propuesta: `supported_pairs(only_unlocked=True)` (filtrar `recommendation_lock IS NULL` en SQL, con índice parcial). `generate_for_account` (perezosa) no se ve afectada.

### Concurrencia

| Oportunidades | Misma pareja (2 aceptaciones a la vez) p50 / p95 / p99 | Violaciones (≠ 1 match) | 90 parejas, 180 peticiones a la vez | Peticiones/s | Fallos | Matches duplicados |
|---|---|---|---|---|---|---|
| 1.000 | 35.68 / 42.96 / 43.68 ms | 0 | p50 1474.81 ms · p99 2601.86 ms | 66.9 | 0 | 0 |
| 10.000 | 40.72 / 44.31 / 45.45 ms | 0 | p50 1514.3 ms · p99 2753.08 ms | 64.5 | 0 | 0 |
| 100.000 | 43.68 / 53.66 / 60.08 ms | 0 | p50 1622.92 ms · p99 2872.96 ms | 61.9 | 0 | 0 |

- En todas las rondas: **exactamente un match por pareja** (150 de 150 esperados en las carreras), sin interbloqueos ni errores. La carrera sobre la misma pareja cuesta lo mismo que una decisión (el bloqueo de la fila de la oportunidad las serializa).
- Las 180 peticiones simultáneas tardan ~1,5–2,9 s por **cola en el único proceso Python** (el pool y la CPU del cliente se saturan), no por bloqueos: el rendimiento es ~62–67 peticiones/s con un proceso, independiente del volumen.

## EXPLAIN y tamaños

- Todas las consultas de feed, decisión, lista de matches e impacto se ejecutan en **< 0,25 ms de servidor** con índices y **sin `Seq Scan` sobre más de 1.000 filas** a 1k, 10k y 100k (detalle en el JSON de `--out`). Las más caras son las de «Mi impacto» (`COUNT DISTINCT` sobre `evaluations` y `connection_evidence` de un Cupido: 0,18–0,21 ms con 100 evidencias).
- Tamaños (`pg_total_relation_size`, MB):

| Tabla (MB totales) | 1000 | 10000 | 100000 |
|---|---|---|---|
| connection_opportunities | 1.4 | 5.2 | 49.8 |
| connection_participants | 1.9 | 7.2 | 66.1 |
| matches | 0.4 | 0.7 | 4.0 |
| connection_evidence | 2.4 | 12.4 | 112.1 |
| connection_operations | 0.3 | 0.4 | 0.4 |
| connection_events | 0.3 | 0.3 | 0.5 |

- Índices mayores a 100k: ver `largestIndexesMB` en el JSON.

## Limitaciones (honestas)

- Una sola máquina y un solo proceso cliente; sin red ni TLS; sin HTTP/JSON/token. Los números de HTTP del E2E (p50 12–52 ms por petición) incluyen toda esa pila pero sobre 6 oportunidades.
- El volumen de oportunidades **no** pasa por la generación ni por las decisiones (se genera con SQL); las medidas son de las sondas, que sí usan los servicios reales, y de pruebas de comportamiento con ese volumen detrás.
- «Mi impacto»: las evaluaciones del volumen están sueltas (sin pareja ni asignación), así que `cupid_supported_pairs` cuenta 0 y el total diario de evaluaciones también; se mide el coste de la consulta de evidencias, que es la parte que crece.
- Tamaños de comunidad reales (millones de personas, cientos de miles activas a la vez) no se han medido; el gráfico de latencias muestra crecimiento suave (feed 35→51 ms, decisión 15→21 ms de 1k a 100k) pero sin extrapolar.
- Contadores de CPU de PostgreSQL del JSON (`cpu.postgresSeconds`) no son fiables (los procesos se reciclan); se ignoran.

## Repetir

```bash
make connections-bench-db                                 # crea y migra cupid_e2e7 y cupid_bench7 (Docker)
make connections-bench SIZES=1000,10000,100000            # ~3 min; BENCH_ARGS="--out /tmp/conn.json" guarda el JSON
make connections-bench SIZES=1000000                      # opcional (estimado: ≈ 11 min de carga y GBs de disco)
```

### D-06 corregido: la pasada periódica omite las parejas bloqueadas (2026-12-19)

Medido después de la corrección sobre el volumen de 100.000 de `cupid_bench7`: 100.300 parejas `supported`, 86.215 de ellas con `recommendation_lock`. Misma máquina, una pasada completa de `run_generation` en cada caso. Para la comparación, el filtro se desactiva con un *patch* local (script de medición no versionado).

| Variante | Tiempo | Parejas recorridas | Creadas |
|---|---|---|---|
| Anterior (sin filtro) | 37,3 s | 100.300 | 0 |
| Nueva (`only_unlocked=True`), dos ejecuciones | 6,0 s / 5,5 s | 14.085 | 0 |

- Las 14.085 parejas que quedan sin bloqueo ya tienen una oportunidad: son filas del volumen sintético, que crea oportunidades cerradas sin bloquear la pareja.
- El benchmark completo de 100k no se repitió tras la corrección: lo cortó el límite de 25 min que puse a la ejecución, y no hay resultado nuevo.
