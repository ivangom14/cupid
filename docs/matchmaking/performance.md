# Rendimiento del motor de emparejamiento (Fase 5)

Mediciones **reales** de `python -m cupid_api.devtools.matchmaking.bench` sobre PostgreSQL 16 + PostGIS reales (base `cupid_bench`, dataset sintético `bench`). Ninguna cifra de este documento es una proyección salvo las marcadas expresamente como «proyectada». **No se afirma ninguna capacidad no medida.**

## 1. Entorno de medición

- Contenedor cloud de desarrollo: 4 vCPU, 15 GB RAM, sin Docker; PostgreSQL 16.x + PostGIS local con la configuración por defecto de Ubuntu (`shared_buffers` 128 MB), sin ajustes.
- Cliente (motor + generador de carga) y servidor PostgreSQL **en la misma máquina**. El cliente es un único proceso Python asíncrono (psycopg3, pool 40+40): en concurrencia, el cuello de botella medido es la **CPU del proceso cliente** (≈ 99 %), no PostgreSQL.
- Capa medida: la **capa de aplicación** (`search_partners`, `run_generation`, `top_up`, `preview_skip`) llamada en proceso, sin HTTP. La latencia HTTP real añade la serialización, la autenticación y la red (no medida aquí; la E2E de `infra/e2e/phase5_matchmaking.py` comprueba el funcionamiento, no el rendimiento).
- Escenarios: **dense** (70 % de la población en Madrid, preferencias mixtas, 25 municipios), **sparse** (400 municipios dispersos), **restrictive** (25 municipios realistas, límites estrechos de edad y distancia).
- «Registrados» = cuentas sembradas; «candidatos elegibles» = cuentas con «Busco pareja», perfil completo y consentimiento, que entran en el índice; «Cupidos» = cuentas con rol Cupido. Las cifras de concurrencia son **peticiones simultáneas desde un proceso**, no usuarios activos ni RPS de producción.

## 2. Cómo repetirlo

En este contenedor (sin Docker):

```bash
createdb cupid_bench && psql -d cupid_bench -c "CREATE EXTENSION IF NOT EXISTS postgis"
cd apps/api && DATABASE_URL=postgresql+psycopg://cupid:…@127.0.0.1:5432/cupid_bench uv run alembic upgrade head
make matchmaking-bench SIZES=100,1000,10000 SCENARIOS=dense,sparse,restrictive BENCH_ARGS="--out /tmp/bench.json"
```

En el Ubuntu del propietario (Docker Compose, PostgreSQL en `127.0.0.1`):

```bash
make up                        # en volúmenes nuevos infra/postgres/init/02 ya crea cupid_bench
make matchmaking-bench-db      # crea (si falta), activa PostGIS y migra cupid_bench
make matchmaking-bench SIZES=100,1000,10000
make matchmaking-bench SIZES=100000 SCENARIOS=dense   # larga: ver §4
```

La herramienta solo actúa sobre el dataset `bench` de una base dedicada, se niega en staging/producción y pide `--yes`. No toca `cupid` ni `cupid_test`.

## 3. Resultados: 100, 1.000 y 10.000 registrados


**Población y preparación**

| escenario | registrados | candidatos elegibles | Cupidos | municipios | % ciudad mayor | siembra+índice (s) |
|---|---|---|---|---|---|---|
| dense | 100 | 92 | 27 | 15 | 0.739 | 1.5 |
| dense | 1000 | 891 | 251 | 25 | 0.705 | 8.5 |
| dense | 10000 | 9012 | 2518 | 25 | 0.705 | 28.1 |
| sparse | 100 | 92 | 27 | 84 | 0.022 | 1.3 |
| sparse | 1000 | 891 | 251 | 362 | 0.008 | 8.9 |
| sparse | 10000 | 9012 | 2518 | 400 | 0.004 | 28.3 |
| restrictive | 100 | 92 | 26 | 24 | 0.272 | 1.3 |
| restrictive | 1000 | 907 | 254 | 25 | 0.267 | 8.8 |
| restrictive | 10000 | 9000 | 2505 | 25 | 0.26 | 27.9 |

**Búsqueda por semilla con parejas generadas (1 consulta SQL; p50 / p95 / p99 ms, 200 semillas)**

| escenario | candidatos | latencia ms | SQL/búsqueda | filas devueltas (media) | sin resultado |
|---|---|---|---|---|---|
| dense | 92 | 2.47 / 3.29 / 3.7 | 1.0 | 1.0 | 0.707 |
| dense | 891 | 3.8 / 6.71 / 7.33 | 1.0 | 65.1 | 0.275 |
| dense | 9012 | 19.01 / 26.62 / 90.13 | 1.0 | 287.6 | 0.035 |
| sparse | 92 | 2.26 / 3.37 / 4.15 | 1.0 | 0.0 | 1.0 |
| sparse | 891 | 2.75 / 3.91 / 4.85 | 1.0 | 5.5 | 0.455 |
| sparse | 9012 | 4.48 / 13.26 / 15.61 | 1.0 | 94.4 | 0.175 |
| restrictive | 92 | 2.15 / 3.06 / 4.13 | 1.0 | 0.0 | 1.0 |
| restrictive | 907 | 2.43 / 3.39 / 4.42 | 1.0 | 3.2 | 0.61 |
| restrictive | 9000 | 3.74 / 9.63 / 12.01 | 1.0 | 61.3 | 0.11 |

**Búsqueda con la tabla de parejas vacía (primera pasada; p50 / p95 / p99 ms)**

| escenario | candidatos | latencia ms | filas devueltas (media) |
|---|---|---|---|
| dense | 92 | 2.57 / 3.9 / 5.4 | 7.7 |
| dense | 891 | 3.75 / 6.78 / 7.89 | 71.2 |
| dense | 9012 | 16.3 / 22.68 / 77.72 | 290.9 |
| sparse | 92 | 2.16 / 3.26 / 5.37 | 0.7 |
| sparse | 891 | 2.73 / 3.89 / 5.91 | 8.2 |
| sparse | 9012 | 4.55 / 13.46 / 16.2 | 98.0 |
| restrictive | 92 | 2.12 / 3.86 / 6.69 | 0.7 |
| restrictive | 907 | 2.41 / 3.36 / 4.32 | 6.3 |
| restrictive | 9000 | 3.76 / 8.88 / 12.78 | 67.6 |

**EXPLAIN (ANALYZE, BUFFERS) de la búsqueda (con las parejas ya generadas y ANALYZE)**

| escenario | candidatos | semilla | candidatos en su ciudad | ms | buffers hit | read | filas | descartadas por filtro | seq scan en |
|---|---|---|---|---|---|---|---|---|---|
| dense | 92 | densest | 68 | 0.2 | 144 | 0 | 3 | 47 | - |
| dense | 92 | median | 68 | 0.18 | 123 | 0 | 5 | 54 | - |
| dense | 92 | sparsest | 1 | 0.15 | 87 | 0 | 0 | 75 | - |
| dense | 891 | densest | 127 | 1.26 | 1316 | 0 | 158 | 615 | - |
| dense | 891 | median | 127 | 1.13 | 1072 | 0 | 131 | 498 | - |
| dense | 891 | sparsest | 1 | 0.09 | 15 | 0 | 0 | 9 | - |
| dense | 9012 | densest | 148 | 7.14 | 7113 | 0 | 182 | 6259 | - |
| dense | 9012 | median | 148 | 11.25 | 9081 | 0 | 400 | 5603 | - |
| dense | 9012 | sparsest | 1 | 7.84 | 7305 | 0 | 16 | 7112 | - |
| sparse | 92 | densest | 2 | 0.07 | 8 | 0 | 0 | 2 | - |
| sparse | 92 | median | 1 | 0.1 | 9 | 0 | 0 | 2 | - |
| sparse | 92 | sparsest | 1 | 0.28 | 47 | 0 | 0 | 17 | - |
| sparse | 891 | densest | 3 | 0.2 | 56 | 0 | 0 | 30 | - |
| sparse | 891 | median | 1 | 1.05 | 363 | 0 | 19 | 273 | - |
| sparse | 891 | sparsest | 1 | 0.8 | 577 | 0 | 17 | 461 | - |
| sparse | 9012 | densest | 4 | 2.75 | 1934 | 0 | 260 | 1138 | - |
| sparse | 9012 | median | 1 | 0.79 | 557 | 0 | 35 | 432 | - |
| sparse | 9012 | sparsest | 1 | 0.37 | 206 | 0 | 28 | 97 | - |
| restrictive | 92 | densest | 25 | 0.11 | 35 | 0 | 0 | 23 | matchmaking_pairs |
| restrictive | 92 | median | 7 | 0.09 | 11 | 0 | 0 | 7 | matchmaking_pairs |
| restrictive | 92 | sparsest | 1 | 0.08 | 7 | 0 | 0 | 1 | matchmaking_pairs |
| restrictive | 907 | densest | 52 | 0.41 | 246 | 0 | 0 | 237 | - |
| restrictive | 907 | median | 9 | 0.27 | 67 | 0 | 4 | 43 | - |
| restrictive | 907 | sparsest | 1 | 0.53 | 14 | 0 | 0 | 8 | - |
| restrictive | 9000 | densest | 57 | 3.07 | 2726 | 0 | 148 | 2184 | - |
| restrictive | 9000 | median | 9 | 0.62 | 489 | 0 | 26 | 375 | - |
| restrictive | 9000 | sparsest | 2 | 2.65 | 2001 | 0 | 68 | 1735 | - |

**Generación de parejas**

| escenario | candidatos | ms/semilla | SQL/semilla | parejas (200 semillas) | pasada completa (s) | real/proyectada | CPU cliente / PG (s, 200 sem.) |
|---|---|---|---|---|---|---|---|
| dense | 92 | 18.3 | 9.9 | 306 | 1.7 | real | 1.24 / 0.37 |
| dense | 891 | 27.0 | 12.2 | 1044 | 18.6 | real | 4.03 / 1.25 |
| dense | 9012 | 50.6 | 12.8 | 1157 | 375.3 | real | 6.93 / 3.11 |
| sparse | 92 | 9.8 | 5.8 | 34 | 0.9 | real | 0.66 / 0.2 |
| sparse | 891 | 17.5 | 10.0 | 705 | 11.0 | real | 2.6 / 0.83 |
| sparse | 9012 | 28.7 | 12.2 | 1055 | 134.0 | real | 4.16 / 1.46 |
| restrictive | 92 | 9.9 | 5.9 | 30 | 0.9 | real | 0.66 / 0.21 |
| restrictive | 907 | 16.8 | 9.7 | 620 | 11.6 | real | 2.52 / 0.73 |
| restrictive | 9000 | 29.8 | 12.6 | 1132 | 178.5 | real | 4.3 / 1.47 |

**Asignación (top_up want=3, cola fría, capa de aplicación, 1 petición a la vez; p50 / p95 / p99 ms)**

| escenario | candidatos | ventana | latencia ms | SQL/llamada | SQL ms/llamada | agotadas | CPU cliente / PG (s) |
|---|---|---|---|---|---|---|---|
| dense | 92 | 60 | 62.27 / 94.0 / 138.74 | 57.0 | 29.6 | 0.0 | 1.44 / 0.37 |
| dense | 92 | 200 | 69.73 / 79.61 / 81.77 | 57.0 | 31.4 | 0.0 | 1.49 / 0.4 |
| dense | 92 | 300 | 71.51 / 82.32 / 84.85 | 57.0 | 30.3 | 0.0 | 1.59 / 0.36 |
| dense | 891 | 60 | 64.85 / 77.42 / 93.38 | 57.0 | 30.0 | 0.0 | 7.82 / 2.04 |
| dense | 891 | 200 | 72.89 / 82.34 / 96.66 | 57.0 | 32.2 | 0.0 | 8.84 / 2.2 |
| dense | 891 | 300 | 81.31 / 99.33 / 146.53 | 57.0 | 36.8 | 0.0 | 9.93 / 2.53 |
| dense | 9012 | 60 | 66.24 / 79.57 / 105.82 | 57.0 | 31.4 | 0.0 | 8.07 / 2.13 |
| dense | 9012 | 200 | 75.88 / 91.17 / 93.91 | 57.0 | 35.5 | 0.0 | 8.99 / 2.6 |
| dense | 9012 | 300 | 84.04 / 94.54 / 148.19 | 57.0 | 38.7 | 0.0 | 9.93 / 2.82 |
| sparse | 92 | 60 | 64.02 / 73.86 / 87.2 | 57.0 | 29.7 | 0.0 | 1.4 / 0.38 |
| sparse | 92 | 200 | 63.2 / 74.56 / 75.31 | 57.0 | 29.5 | 0.0 | 1.35 / 0.36 |
| sparse | 92 | 300 | 64.86 / 70.89 / 74.61 | 57.0 | 30.2 | 0.0 | 1.37 / 0.4 |
| sparse | 891 | 60 | 64.54 / 83.44 / 90.43 | 57.0 | 30.6 | 0.0 | 8.0 / 2.05 |
| sparse | 891 | 200 | 73.09 / 83.13 / 88.23 | 57.0 | 32.3 | 0.0 | 8.87 / 2.2 |
| sparse | 891 | 300 | 77.62 / 91.03 / 137.36 | 57.0 | 34.6 | 0.0 | 9.53 / 2.4 |
| sparse | 9012 | 60 | 61.17 / 75.56 / 91.66 | 57.0 | 28.0 | 0.0 | 7.6 / 1.8 |
| sparse | 9012 | 200 | 71.75 / 80.27 / 84.53 | 57.0 | 32.4 | 0.0 | 8.66 / 2.34 |
| sparse | 9012 | 300 | 77.19 / 85.79 / 96.76 | 57.0 | 34.0 | 0.0 | 9.43 / 2.41 |
| restrictive | 92 | 60 | 64.83 / 76.79 / 87.03 | 57.0 | 29.9 | 0.0 | 1.34 / 0.35 |
| restrictive | 92 | 200 | 65.72 / 74.34 / 75.52 | 57.0 | 30.6 | 0.0 | 1.33 / 0.36 |
| restrictive | 92 | 300 | 65.2 / 74.27 / 75.4 | 57.0 | 29.3 | 0.0 | 1.31 / 0.37 |
| restrictive | 907 | 60 | 64.36 / 72.97 / 78.38 | 57.0 | 29.5 | 0.0 | 7.64 / 2.02 |
| restrictive | 907 | 200 | 71.15 / 79.54 / 90.49 | 57.0 | 31.6 | 0.0 | 8.63 / 2.21 |
| restrictive | 907 | 300 | 77.75 / 91.74 / 101.73 | 57.0 | 34.0 | 0.0 | 9.5 / 2.3 |
| restrictive | 9000 | 60 | 61.58 / 70.51 / 80.96 | 57.0 | 27.9 | 0.0 | 7.54 / 1.89 |
| restrictive | 9000 | 200 | 71.62 / 81.63 / 89.07 | 57.0 | 32.6 | 0.0 | 8.67 / 2.35 |
| restrictive | 9000 | 300 | 80.0 / 87.74 / 139.43 | 57.0 | 36.0 | 0.0 | 9.66 / 2.56 |

**Selección de la ventana (EXPLAIN ANALYZE de la consulta de `_assign_new`)**

| escenario | candidatos | ventana | ms | buffers | plan |
|---|---|---|---|---|---|
| dense | 92 | 60 | 0.49 | 58 | Limit > Sort > Hash Join > Seq Scan > Hash > Seq Scan |
| dense | 92 | 200 | 0.56 | 66 | Limit > Sort > Hash Join > Seq Scan > Hash > Seq Scan |
| dense | 92 | 300 | 0.56 | 73 | Limit > Sort > Hash Join > Seq Scan > Hash > Seq Scan |
| dense | 891 | 60 | 0.43 | 256 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| dense | 891 | 200 | 0.66 | 310 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| dense | 891 | 300 | 1.48 | 706 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| dense | 9012 | 60 | 1.61 | 698 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| dense | 9012 | 200 | 1.53 | 995 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| dense | 9012 | 300 | 2.42 | 1585 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| sparse | 92 | 60 | 0.25 | 92 | Limit > Sort > Hash Join > Seq Scan > Hash > Seq Scan |
| sparse | 92 | 200 | 0.26 | 92 | Limit > Sort > Hash Join > Seq Scan > Hash > Seq Scan |
| sparse | 92 | 300 | 0.24 | 92 | Limit > Sort > Hash Join > Seq Scan > Hash > Seq Scan |
| sparse | 891 | 60 | 0.54 | 420 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| sparse | 891 | 200 | 1.11 | 593 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| sparse | 891 | 300 | 1.61 | 175 | Limit > Sort > Hash Join > Seq Scan > Hash > Seq Scan |
| sparse | 9012 | 60 | 0.74 | 469 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| sparse | 9012 | 200 | 1.25 | 911 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| sparse | 9012 | 300 | 0.97 | 369 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| restrictive | 92 | 60 | 0.23 | 35 | Limit > Sort > Nested Loop > Seq Scan > Materialize > Seq Scan |
| restrictive | 92 | 200 | 0.15 | 35 | Limit > Sort > Nested Loop > Seq Scan > Materialize > Seq Scan |
| restrictive | 92 | 300 | 0.13 | 35 | Limit > Sort > Nested Loop > Seq Scan > Materialize > Seq Scan |
| restrictive | 907 | 60 | 0.5 | 349 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| restrictive | 907 | 200 | 0.83 | 480 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| restrictive | 907 | 300 | 1.08 | 597 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| restrictive | 9000 | 60 | 1.09 | 826 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| restrictive | 9000 | 200 | 1.09 | 658 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| restrictive | 9000 | 300 | 1.84 | 1500 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |

**Concurrencia (top_up+skip, ventana 200, un proceso Python, pool de 40+40)**

| escenario | candidatos | peticiones simultáneas | operaciones | latencia ms | ops/s | CPU cliente % | errores |
|---|---|---|---|---|---|---|---|
| dense | 92 | 1 | 120 | 56.05 / 68.97 / 71.94 | 11.8 | 82 | 0 |
| dense | 92 | 10 | 120 | 422.55 / 804.66 / 902.69 | 15.0 | 99 | 0 |
| dense | 92 | 50 | 600 | 1016.18 / 2125.66 / 3456.56 | 14.4 | 99 | 0 |
| dense | 891 | 1 | 120 | 71.75 / 82.66 / 135.47 | 9.7 | 81 | 0 |
| dense | 891 | 10 | 120 | 521.03 / 1062.31 / 1169.09 | 12.8 | 99 | 0 |
| dense | 891 | 50 | 600 | 3240.06 / 8174.65 / 10477.98 | 11.8 | 99 | 0 |
| dense | 9012 | 1 | 120 | 76.22 / 85.42 / 157.75 | 9.4 | 80 | 0 |
| dense | 9012 | 10 | 120 | 520.12 / 1067.18 / 1329.59 | 13.0 | 99 | 0 |
| dense | 9012 | 50 | 600 | 3287.84 / 8874.4 / 13587.48 | 11.5 | 99 | 0 |
| sparse | 92 | 1 | 120 | 52.43 / 61.83 / 65.48 | 12.3 | 81 | 0 |
| sparse | 92 | 10 | 120 | 373.38 / 708.42 / 1222.62 | 16.0 | 99 | 0 |
| sparse | 92 | 50 | 600 | 965.21 / 1931.76 / 3055.78 | 15.8 | 99 | 0 |
| sparse | 891 | 1 | 120 | 73.47 / 86.42 / 90.46 | 9.7 | 80 | 0 |
| sparse | 891 | 10 | 120 | 547.41 / 1074.52 / 1380.04 | 12.6 | 98 | 0 |
| sparse | 891 | 50 | 600 | 2794.01 / 8766.93 / 10760.67 | 11.8 | 99 | 0 |
| sparse | 9012 | 1 | 120 | 73.78 / 82.3 / 133.78 | 9.7 | 80 | 0 |
| sparse | 9012 | 10 | 120 | 523.64 / 985.38 / 1247.93 | 13.2 | 99 | 0 |
| sparse | 9012 | 50 | 600 | 2733.68 / 9196.91 / 12063.74 | 11.9 | 99 | 0 |
| restrictive | 92 | 1 | 120 | 49.68 / 62.86 / 66.37 | 12.7 | 82 | 0 |
| restrictive | 92 | 10 | 120 | 364.46 / 697.57 / 932.38 | 16.3 | 99 | 0 |
| restrictive | 92 | 50 | 600 | 833.09 / 1701.18 / 3400.8 | 16.6 | 99 | 0 |
| restrictive | 907 | 1 | 120 | 69.96 / 78.71 / 132.02 | 10.1 | 82 | 0 |
| restrictive | 907 | 10 | 120 | 532.68 / 1083.86 / 1486.84 | 12.5 | 99 | 0 |
| restrictive | 907 | 50 | 600 | 2729.13 / 8546.59 / 10849.3 | 12.0 | 99 | 0 |
| restrictive | 9000 | 1 | 120 | 72.32 / 82.59 / 100.77 | 9.9 | 80 | 0 |
| restrictive | 9000 | 10 | 120 | 562.14 / 1091.64 / 1236.43 | 12.4 | 99 | 0 |
| restrictive | 9000 | 50 | 600 | 3330.75 / 8626.2 / 10915.71 | 11.7 | 99 | 0 |

**Tamaños (MB) y proceso**

| escenario | candidatos | candidates | pairs | assignments | accounts+profiles+photos+consents | RSS máx. cliente (MB) |
|---|---|---|---|---|---|---|
| dense | 92 | 5.6 (idx 5.3) | 11.5 (idx 10.9); 306 activas | 1.1 | 11.5 | 151.8 |
| dense | 891 | 6.5 (idx 5.3) | 14.4 (idx 10.9); 2989 activas | 1.0 | 12.5 | 178.6 |
| dense | 9012 | 12.1 (idx 5.6) | 58.1 (idx 11.3); 38812 activas | 1.2 | 23.4 | 207.1 |
| sparse | 92 | 12.0 (idx 5.6) | 11.7 (idx 11.3); 34 activas | 1.0 | 11.6 | 210.1 |
| sparse | 891 | 6.6 (idx 5.6) | 12.6 (idx 11.3); 1316 activas | 1.1 | 12.6 | 210.2 |
| sparse | 9012 | 12.1 (idx 5.7) | 32.1 (idx 11.3); 17825 activas | 1.1 | 23.9 | 212.9 |
| restrictive | 92 | 5.9 (idx 5.7) | 11.5 (idx 11.3); 30 activas | 1.1 | 20.3 | 212.9 |
| restrictive | 907 | 6.7 (idx 5.7) | 12.8 (idx 11.3); 1489 activas | 1.1 | 12.8 | 212.9 |
| restrictive | 9000 | 12.1 (idx 5.8) | 47.0 (idx 11.3); 29468 activas | 1.2 | 24.0 | 212.9 |


## 4. Resultados: 100.000 registrados (escenario denso)

Ejecución del 2026-12-12, de unos 13 minutos, con la ventana de 200 por defecto. Una parte de la generación coincidió con `ruff` y `mypy` (un núcleo de cuatro); el resto de mediciones se hizo sin otra carga. Solo el escenario **denso** (el peor para la búsqueda); disperso y restrictivo no se midieron a este tamaño.

- Las 200 semillas de la generación son **reales**. La pasada completa es una **proyección**: con más de 10.000 candidatos se miden 2.000 semillas y se extrapola.
- La tabla de parejas solo tiene unas 12.000 activas: es la primera pasada parcial, no el régimen estable, por eso pesa menos que con 10.000.


**Población y preparación**

| escenario | registrados | candidatos elegibles | Cupidos | municipios | % ciudad mayor | siembra+índice (s) |
|---|---|---|---|---|---|---|
| dense | 100000 | 89813 | 25259 | 25 | 0.713 | 230.5 |

**Búsqueda por semilla con parejas generadas (1 consulta SQL; p50 / p95 / p99 ms, 200 semillas)**

| escenario | candidatos | latencia ms | SQL/búsqueda | filas devueltas (media) | sin resultado |
|---|---|---|---|---|---|
| dense | 89813 | 43.3 / 93.13 / 104.48 | 1.0 | 371.0 | 0.0 |

**Búsqueda con la tabla de parejas vacía (primera pasada; p50 / p95 / p99 ms)**

| escenario | candidatos | latencia ms | filas devueltas (media) |
|---|---|---|---|
| dense | 89813 | 42.9 / 99.39 / 120.96 | 371.1 |

**EXPLAIN (ANALYZE, BUFFERS) de la búsqueda (con las parejas ya generadas y ANALYZE)**

| escenario | candidatos | semilla | candidatos en su ciudad | ms | buffers hit | read | filas | descartadas por filtro | seq scan en |
|---|---|---|---|---|---|---|---|---|---|
| dense | 89813 | densest | 157 | 68.07 | 61310 | 0 | 400 | 54651 | - |
| dense | 89813 | median | 157 | 58.9 | 50724 | 0 | 400 | 59944 | - |
| dense | 89813 | sparsest | 1 | 0.72 | 94 | 0 | 5 | 29 | - |

**Generación de parejas**

| escenario | candidatos | ms/semilla | SQL/semilla | parejas (200 semillas) | pasada completa (s) | real/proyectada | CPU cliente / PG (s, 200 sem.) |
|---|---|---|---|---|---|---|---|
| dense | 89813 | 96.5 | 13.0 | 1200 | 8166.0 | proyectada | 7.28 / 12.12 |

**Asignación (top_up want=3, cola fría, capa de aplicación, 1 petición a la vez; p50 / p95 / p99 ms)**

| escenario | candidatos | ventana | latencia ms | SQL/llamada | SQL ms/llamada | agotadas | CPU cliente / PG (s) |
|---|---|---|---|---|---|---|---|
| dense | 89813 | 60 | 42.78 / 55.61 / 86.17 | 57.0 | 18.7 | 0.0 | 5.62 / 1.22 |
| dense | 89813 | 200 | 60.2 / 70.41 / 89.68 | 57.0 | 24.7 | 0.0 | 7.67 / 1.68 |
| dense | 89813 | 300 | 62.02 / 83.26 / 110.56 | 57.0 | 25.9 | 0.0 | 7.89 / 1.83 |

**Selección de la ventana (EXPLAIN ANALYZE de la consulta de `_assign_new`)**

| escenario | candidatos | ventana | ms | buffers | plan |
|---|---|---|---|---|---|
| dense | 89813 | 60 | 0.98 | 663 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| dense | 89813 | 200 | 1.31 | 854 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |
| dense | 89813 | 300 | 1.86 | 1479 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |

**Ventana de selección con historial de asignaciones cerradas (EXPLAIN ANALYZE, ventana 200)**

| escenario | candidatos | filas de historial | tabla MB | ms | buffers | plan |
|---|---|---|---|---|---|---|
| dense | 89813 | 37431 | 10.3 | 4.62 | 1322 | Limit > Incremental Sort > Nested Loop > Index Scan(ix_matchmaking_pairs_selection) > Materialize > Seq Scan |

**Concurrencia (top_up+skip, ventana 200, un proceso Python, pool de 40+40)**

| escenario | candidatos | peticiones simultáneas | operaciones | latencia ms | ops/s | CPU cliente % | errores |
|---|---|---|---|---|---|---|---|
| dense | 89813 | 1 | 120 | 53.42 / 69.47 / 118.51 | 13.0 | 85 | 0 |
| dense | 89813 | 10 | 120 | 415.49 / 771.46 / 880.22 | 15.8 | 99 | 0 |
| dense | 89813 | 50 | 600 | 2408.05 / 8202.15 / 11611.87 | 12.9 | 99 | 0 |

**Tamaños (MB) y proceso**

| escenario | candidatos | candidates | pairs | assignments | accounts+profiles+photos+consents | RSS máx. cliente (MB) |
|---|---|---|---|---|---|---|
| dense | 89813 | 92.7 (idx 29.2) | 21.0 (idx 3.9); 11997 activas | 10.3 | 214.2 | 390.1 |


## 5. Lectura de los resultados

1. **Búsqueda:**
   - Siempre es **una sola sentencia SQL** por semilla, con el GiST de ubicación y antijoin con las parejas existentes, sin *seq scan* de tablas grandes.
   - Escala con la **densidad local**, no con el total: en el escenario denso, el 70 % de 100.000 personas vive en Madrid. La p50 pasa de 19 ms (9.012 candidatos) a 43 ms (89.813), y el EXPLAIN muestra unas 55.000 filas descartadas por filtro para devolver 400.
   - La semilla más aislada tarda menos de 1 ms.
   - Es la deuda principal a esta escala: índice compuesto por género y fecha de nacimiento dentro del radio, o partición por municipio.
2. **Generación:**
   - A 100.000 candidatos (densos): unos 96 ms y 13 SQL por semilla, unos 19 s por cada lote de 200 semillas.
   - Con el bucle de 60 s, una rotación completa de todas las semillas tardaría unas **2,3 h de cómputo** (8.166 s proyectados), repartidas en unas 450 pasadas, es decir, unas 7,5 h de reloj.
   - Es aceptable porque nadie necesita parejas nuevas cada minuto: la reposición bajo demanda cubre a los Cupidos sin parejas. Si hace falta más ritmo, se puede subir `seeds_per_run` o espaciar a las semillas que no encuentran nada.
3. **Asignación:**
   - 43–62 ms p50 por `POST` con `want=3` a 100.000, y 61–84 ms a 10.000 (con más parejas activas por persona).
   - Hace **57 sentencias SQL por llamada**: es la deuda principal de la ruta caliente (agrupar lecturas en lote).
   - La selección de la ventana usa `ix_matchmaking_pairs_selection` con *incremental sort*: 1–2 ms, y 4,6 ms con 37.000 filas de historial.
4. **Concurrencia:**
   - Unas **13–16 operaciones por segundo** con el cliente al 99 % de CPU y 0 errores, sin *deadlocks* ni violaciones de topes.
   - El límite medido es el **proceso Python del cliente de la prueba** (motor más generador de carga en un solo proceso), no PostgreSQL. No es el rendimiento de una API con varios *workers* ni una cifra de usuarios.
5. **Memoria y disco (100.000):**
   - Índice de candidatos: 93 MB (29 MB de índices).
   - Cuentas, perfiles, fotos (solo filas) y consentimientos: 214 MB.
   - Cliente: 390 MB de RSS máximo (sembrar 100.000 cuentas en memoria).
   - Con 9.012 candidatos en régimen estable, la tabla de parejas ocupa 58 MB con 38.812 activas. Proyectada a 100.000 con el tope de 30 parejas por persona (como mucho 1,35 millones de filas activas), sería del orden de 2 GB: **no medido**.
6. **Borrado de cuentas:** el benchmark destapó una clave foránea sin índice (`profile_photos.replaces_photo_id`). Antes del índice: unos 106 s por cada lote de 1.000 cuentas con unas 54.000 fotos. Después: segundos.

## 6. Límites de estas mediciones

- Una sola máquina pequeña, con cliente y PostgreSQL compartiendo CPU. Configuración por defecto de PostgreSQL. Sin HTTP, TLS ni autenticación en la medición. Datos sintéticos sin la distribución real de preferencias de España.
- La concurrencia es de **peticiones simultáneas de un proceso**: no son usuarios activos, ni RPS de producción, ni capacidad máxima.
- 100.000 solo en el escenario denso y con la generación parcial (proyectada). No se midió un régimen estable de 100.000 con todas las parejas generadas.
- **No se afirma ninguna capacidad no medida.** Antes de abrir a usuarios externos hay que medir en el hardware de destino, con la API detrás de HTTP y varios *workers*.
