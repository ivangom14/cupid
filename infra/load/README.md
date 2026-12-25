# Prueba de carga HTTP (Fase 13)

Local y con datos sintéticos. Resultados medidos: [RESULTS.md](RESULTS.md).

```bash
make load-test USERS=100 DURATION=60              # E2E_ADMIN=su si `cupid` no es superusuario
make load-test USERS=250 LOAD_ARGS="--think 1.0 --population 800"
```

- **Qué hace:** borra y recrea `cupid_load`; crea 25 parejas compatibles y las lleva a un match
  real por la API (votos, «Me interesa», mensajes); siembra la población con
  `devtools.matchmaking.seed`; arranca **un** worker de uvicorn; inicia sesión con N usuarios
  virtuales y ejecuta la mezcla (perfil, Cupido y voto, «Para ti», conexiones, chat,
  notificaciones) con una pausa media de `--think` segundos, más parejas conversando por WebSocket.
- **Mide:** RPS y p50/p95/p99 por operación, códigos, 429, timeouts, líneas ERROR del log, CPU y
  RSS del proceso de la API (`/proc`), conexiones a PostgreSQL y consultas vistas > 500 ms
  (muestreo de `pg_stat_activity` cada segundo; no usa `pg_stat_statements`).
- **Salida:** `infra/load/out/load-<N>u.{json,md}` (ignorada por Git).
- **Configuración del servidor de la prueba:** `APP_ENV=development`, secreto aleatorio,
  `EMAIL_BACKEND=console`, `RATE_LIMIT_ENABLED=false` (todos los usuarios virtuales salen de
  `127.0.0.1` y compartirían los presupuestos por IP; staging/producción rechazan desactivarlo),
  `PHOTO_MAINTENANCE_INTERVAL_SECONDS=0` (las fotos sintéticas son filas sin fichero). El resto
  de bucles en segundo plano y el pool de BD, con sus valores por defecto. El límite de votos por
  Cupido de la política de evaluaciones **sí** está activo (puede aparecer como 429).
- **No cubre:** subida y descarga de fotos, registro y correo, push, red real, TLS ni proxy.
