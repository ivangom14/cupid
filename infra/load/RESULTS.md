# Resultados de la prueba de carga (Fase 13)

Ejecutada el 2026-12-25 con `make load-test USERS=… DURATION=60` (script: [load_test.py](load_test.py),
método y configuración: [README.md](README.md)). **Solo describen este contenedor y estos datos
sintéticos; no se extrapolan a otra infraestructura ni a capacidades no medidas.**

## Entorno

- Contenedor cloud: 4 vCPU, 15,7 GiB de RAM; API, PostgreSQL 16 y generador de carga en la misma
  máquina. Máquina compartida con otras sesiones de desarrollo (se esperó a que no hubiera pytest en
  marcha; carga media de 1 min al empezar: 1,3 / 1,5 / 2,0).
- **Un** worker de uvicorn, pool de BD por defecto (5 + 10), `RATE_LIMIT_ENABLED=false`, sin TLS ni proxy.
- Población: 600 / 750 / 1000 cuentas sintéticas más 25 parejas con match; 10 parejas por WebSocket.
  Pausa media entre acciones: 1 s. Duración de la carga: 60 s por nivel.

## Lectura de los resultados

| Usuarios virtuales | req/s HTTP | p50 | p95 | p99 | errores | timeouts (30 s) | ERROR en log | CPU API (media, % de 1 núcleo) | RSS máx. |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 56,7 | 0,87 s | 3,0 s | 4,3 s | 0 | 0 | 0 | 91 % | 168 MB |
| 250 | 53,1 | 2,7 s | 10,2 s | 15,2 s | 0 | 0 | 0 | 88 % | 182 MB |
| 500 | 50,0 | 7,3 s | 23,0 s | 30,0 s | 69 | 68 | 60 | 98 % | 206 MB |

- **El límite observado es la CPU del único proceso de la API** (≈ un núcleo ocupado en los tres
  niveles); el rendimiento se queda en ~50–57 req/s y la latencia crece con la concurrencia. Ya con
  100 usuarios la latencia es alta (p95 ≈ 3 s).
- Con 500 usuarios aparecen errores: 58 de las líneas ERROR son
  `sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached` (30 s). Las conexiones
  llegan a 15 aunque pocas están activas (máx. 8): se retienen mientras el proceso está saturado.
  Un cliente recibió un 500; el resto de fallos fueron timeouts del cliente.
- Consultas vistas > 500 ms (muestreo cada segundo): 1 / 0 / 14.
- Inicio de sesión (Argon2, 8 a la vez): ~21/s, p95 ≈ 0,45–0,48 s en los tres niveles.

No medido: varios workers o instancias (el hub del chat es en memoria y admite una sola), otro
tamaño de pool, fotos, red real, ejecuciones largas (fugas de memoria) ni picos de inicio de sesión.

## Detalle por operación

## 100 virtual users, 60 s

Parameters: `{"virtualUsers": 100, "durationSeconds": 60, "thinkSeconds": 1.0, "populationSeeded": 600, "matchedCouples": 25, "socketPairs": 10, "loginConcurrency": 8}`
Environment: `{"cpus": 4, "ramGb": 15.7, "python": "3.13.18", "uvicornWorkers": 1, "note": "API, PostgreSQL and load generator share this machine"}`

HTTP: 3999 requests, 56.7 req/s, p50 873.3 ms, p95 2988.6 ms, p99 4297.3 ms; errors 0, 429 0, timeouts 0, API log ERROR lines 0.
Sign-in (Argon2, 8 at a time): n=100, 21.01/s, p50 384.0 ms, p95 451.1 ms.
Resources: `{"apiCpuPercentOfOneCore": {"avg": 90.8, "max": 100.9}, "apiRssMb": {"avg": 167.7, "max": 168.1}, "loadGeneratorCpuPercentOfOneCore": {"avg": 11.6, "max": 18.0}, "dbConnections": {"avg": 13.9, "max": 16}, "dbActiveConnections": {"avg": 0.5, "max": 4}, "queriesSeenRunningOver500ms": 1}`

| Operation | n | req/s | p50 ms | p95 ms | p99 ms | errors | 429 | timeouts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GET /account | 596 | 8.45 | 763.0 | 2914.1 | 4103.8 | 0 | 0 | 0 |
| GET /conversations | 211 | 2.99 | 967.1 | 2872.4 | 4422.3 | 0 | 0 | 0 |
| GET /conversations/summary | 211 | 2.99 | 782.4 | 2485.4 | 6010.5 | 0 | 0 | 0 |
| GET /conversations/{id} | 211 | 2.99 | 1019.1 | 3031.9 | 4254.5 | 0 | 0 | 0 |
| GET /conversations/{id}/messages | 211 | 2.99 | 789.0 | 3134.3 | 5217.5 | 0 | 0 | 0 |
| GET /cupid/activity | 166 | 2.35 | 791.8 | 2234.9 | 3312.9 | 0 | 0 | 0 |
| GET /cupid/impact | 67 | 0.95 | 895.7 | 2627.5 | 3175.9 | 0 | 0 | 0 |
| GET /matches | 177 | 2.51 | 844.1 | 2428.0 | 3590.6 | 0 | 0 | 0 |
| GET /me/notifications | 230 | 3.26 | 850.6 | 2652.0 | 4058.0 | 0 | 0 | 0 |
| GET /me/notifications/unread-count | 230 | 3.26 | 808.9 | 3389.8 | 4327.9 | 0 | 0 | 0 |
| GET /me/profile | 596 | 8.45 | 849.2 | 2857.7 | 3880.7 | 0 | 0 | 0 |
| GET /recommendations | 339 | 4.81 | 973.6 | 2981.9 | 4171.8 | 0 | 0 | 0 |
| POST /conversations/{id}/messages | 211 | 2.99 | 920.4 | 3067.2 | 4269.4 | 0 | 0 | 0 |
| POST /conversations/{id}/read | 211 | 2.99 | 886.2 | 2839.2 | 3817.1 | 0 | 0 | 0 |
| POST /cupid/assignments | 166 | 2.35 | 1525.2 | 3648.6 | 5300.1 | 0 | 0 | 0 |
| POST /cupid/assignments/{id}/evaluation | 166 | 2.35 | 1323.4 | 3757.2 | 5057.6 | 0 | 0 | 0 |
| WS message delivery | 107 | 1.52 | 2302.7 | 4860.9 | 6999.9 | 0 | 0 | 0 |

## 250 virtual users, 60 s

Parameters: `{"virtualUsers": 250, "durationSeconds": 60, "thinkSeconds": 1.0, "populationSeeded": 750, "matchedCouples": 25, "socketPairs": 10, "loginConcurrency": 8}`
Environment: `{"cpus": 4, "ramGb": 15.7, "python": "3.13.18", "uvicornWorkers": 1, "note": "API, PostgreSQL and load generator share this machine"}`

HTTP: 4109 requests, 53.1 req/s, p50 2694.5 ms, p95 10218.2 ms, p99 15204.4 ms; errors 0, 429 0, timeouts 0, API log ERROR lines 0.
Sign-in (Argon2, 8 at a time): n=250, 20.57/s, p50 385.6 ms, p95 477.8 ms.
Resources: `{"apiCpuPercentOfOneCore": {"avg": 87.5, "max": 101.7}, "apiRssMb": {"avg": 180.3, "max": 181.6}, "loadGeneratorCpuPercentOfOneCore": {"avg": 13.7, "max": 44.6}, "dbConnections": {"avg": 13.6, "max": 16}, "dbActiveConnections": {"avg": 0.4, "max": 5}, "queriesSeenRunningOver500ms": 0}`

| Operation | n | req/s | p50 ms | p95 ms | p99 ms | errors | 429 | timeouts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GET /account | 686 | 8.87 | 2604.7 | 9292.3 | 12781.0 | 0 | 0 | 0 |
| GET /conversations | 94 | 1.21 | 2674.6 | 9086.1 | 14853.6 | 0 | 0 | 0 |
| GET /conversations/summary | 94 | 1.21 | 2619.4 | 9987.1 | 13502.5 | 0 | 0 | 0 |
| GET /conversations/{id} | 94 | 1.21 | 2673.0 | 8323.8 | 13362.4 | 0 | 0 | 0 |
| GET /conversations/{id}/messages | 94 | 1.21 | 2499.4 | 10561.8 | 15541.5 | 0 | 0 | 0 |
| GET /cupid/activity | 269 | 3.48 | 2600.0 | 7937.8 | 13149.4 | 0 | 0 | 0 |
| GET /cupid/impact | 126 | 1.63 | 2642.3 | 9742.1 | 12875.2 | 0 | 0 | 0 |
| GET /matches | 242 | 3.13 | 2663.7 | 10223.8 | 14772.3 | 0 | 0 | 0 |
| GET /me/notifications | 279 | 3.61 | 2686.8 | 10369.5 | 18471.8 | 0 | 0 | 0 |
| GET /me/notifications/unread-count | 279 | 3.61 | 2623.4 | 9990.6 | 12917.8 | 0 | 0 | 0 |
| GET /me/profile | 686 | 8.87 | 2677.9 | 10235.7 | 13313.0 | 0 | 0 | 0 |
| GET /recommendations | 440 | 5.69 | 2794.0 | 10206.5 | 13261.3 | 0 | 0 | 0 |
| POST /conversations/{id}/messages | 94 | 1.21 | 2574.6 | 9860.1 | 13066.1 | 0 | 0 | 0 |
| POST /conversations/{id}/read | 94 | 1.21 | 2063.7 | 10449.0 | 17992.4 | 0 | 0 | 0 |
| POST /cupid/assignments | 269 | 3.48 | 3590.1 | 13253.4 | 16136.8 | 0 | 0 | 0 |
| POST /cupid/assignments/{id}/evaluation | 269 | 3.48 | 3088.1 | 8467.0 | 13808.5 | 0 | 0 | 0 |
| WS message delivery | 51 | 0.66 | 7803.6 | 17307.2 | 28876.7 | 0 | 0 | 0 |

## 500 virtual users, 60 s

Parameters: `{"virtualUsers": 500, "durationSeconds": 60, "thinkSeconds": 1.0, "populationSeeded": 1000, "matchedCouples": 25, "socketPairs": 10, "loginConcurrency": 8}`
Environment: `{"cpus": 4, "ramGb": 15.7, "python": "3.13.18", "uvicornWorkers": 1, "note": "API, PostgreSQL and load generator share this machine"}`

HTTP: 3746 requests, 50.0 req/s, p50 7276.1 ms, p95 23034.0 ms, p99 30004.5 ms; errors 69, 429 0, timeouts 68, API log ERROR lines 60.
Sign-in (Argon2, 8 at a time): n=500, 21.88/s, p50 364.1 ms, p95 444.3 ms.
Resources: `{"apiCpuPercentOfOneCore": {"avg": 97.5, "max": 101.6}, "apiRssMb": {"avg": 202.8, "max": 205.9}, "loadGeneratorCpuPercentOfOneCore": {"avg": 24.5, "max": 97.0}, "dbConnections": {"avg": 14.7, "max": 15}, "dbActiveConnections": {"avg": 1.3, "max": 8}, "queriesSeenRunningOver500ms": 14}`

| Operation | n | req/s | p50 ms | p95 ms | p99 ms | errors | 429 | timeouts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| GET /account | 653 | 8.71 | 7141.3 | 22599.6 | 30003.5 | 9 | 0 | 9 |
| GET /conversations | 43 | 0.57 | 7578.9 | 15489.6 | 30003.2 | 1 | 0 | 1 |
| GET /conversations/summary | 43 | 0.57 | 7250.0 | 20557.5 | 27746.6 | 0 | 0 | 0 |
| GET /conversations/{id} | 42 | 0.56 | 6990.0 | 28448.4 | 30002.6 | 1 | 0 | 1 |
| GET /conversations/{id}/messages | 42 | 0.56 | 5238.8 | 22613.6 | 29138.0 | 0 | 0 | 0 |
| GET /cupid/activity | 314 | 4.19 | 6617.7 | 22944.0 | 30004.5 | 11 | 0 | 11 |
| GET /cupid/impact | 121 | 1.61 | 6881.7 | 20652.4 | 30003.3 | 3 | 0 | 3 |
| GET /matches | 218 | 2.91 | 7286.8 | 26411.3 | 30003.8 | 3 | 0 | 3 |
| GET /me/notifications | 255 | 3.4 | 7192.3 | 23166.9 | 28400.1 | 2 | 0 | 2 |
| GET /me/notifications/unread-count | 255 | 3.4 | 7248.4 | 22859.7 | 29157.5 | 3 | 0 | 3 |
| GET /me/profile | 653 | 8.71 | 7307.6 | 22571.7 | 30004.5 | 11 | 0 | 11 |
| GET /recommendations | 400 | 5.34 | 7393.5 | 26943.8 | 30007.7 | 13 | 0 | 12 |
| POST /conversations/{id}/messages | 42 | 0.56 | 3055.1 | 21987.9 | 30003.6 | 1 | 0 | 1 |
| POST /conversations/{id}/read | 42 | 0.56 | 2712.6 | 14311.8 | 18162.5 | 0 | 0 | 0 |
| POST /cupid/assignments | 314 | 4.19 | 8090.2 | 21457.5 | 30005.3 | 5 | 0 | 5 |
| POST /cupid/assignments/{id}/evaluation | 309 | 4.12 | 7643.8 | 23723.7 | 30004.2 | 4 | 0 | 4 |
| WS message delivery | 22 | 0.29 | 15065.8 | 30018.6 | 48611.5 | 2 | 0 | 2 |

Statuses of operations with errors/429: `{"GET /account": {"200": 644, "timeout": 9}, "GET /conversations": {"200": 42, "timeout": 1}, "GET /conversations/{id}": {"200": 41, "timeout": 1}, "GET /cupid/activity": {"200": 303, "timeout": 11}, "GET /cupid/impact": {"200": 118, "timeout": 3}, "GET /matches": {"200": 215, "timeout": 3}, "GET /me/notifications": {"200": 253, "timeout": 2}, "GET /me/notifications/unread-count": {"200": 252, "timeout": 3}, "GET /me/profile": {"200": 642, "timeout": 11}, "GET /recommendations": {"200": 387, "500": 1, "timeout": 12}, "POST /conversations/{id}/messages": {"201": 41, "timeout": 1}, "POST /cupid/assignments": {"200": 309, "timeout": 5}, "POST /cupid/assignments/{id}/evaluation": {"201": 305, "timeout": 4}, "WS message delivery": {"ok": 20, "timeout": 2}}`
