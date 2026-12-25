# Fase 13 · Informe D — QA, pruebas y CI (solo auditoría)

Fecha: 2026-12-25. No se ha modificado código. BD usadas: `cupid_test_d`, `cupid_e2e5…9` (BD de E2E; quedan con datos sintéticos) y dos BD temporales `cupid_e2e6d/7d`, ya borradas. No se ha usado `cupid_test` ni se ha ejecutado la suite completa.

## 1. Resumen
- **La CI está en rojo en el último commit** (run 51756208877): mypy falla y se saltan migraciones, pytest y contratos. La suite de Fase 12 **no ha corrido nunca en CI** (último verde: Fase 11, run 51605518184).
- **2 de los 5 E2E de API ejecutados fallan** (fases 6 y 7), por defectos de los propios scripts; no hay CI que lo detecte.
- La cobertura de integración por módulo es muy buena (PostgreSQL real, concurrencia, adversarial). Falta un recorrido **encadenado solo por HTTP** y una prueba de carga HTTP.
- Sin `skip`/`xfail`/flaky declarados. Contratos al día.

## 2. Matriz de recorridos (rutas relativas a `apps/api/tests/`)
| Recorrido | Estado | Evidencia | Hueco |
|---|---|---|---|
| a) registro → verificación → login → perfil → preferencias → fotos → logout → login → persistencia | **Parcial** (por tramos) | `identity/test_registration.py`, `test_verification_login.py`, `test_sessions.py`, `profiles/test_profile_api.py`, `test_profile_persistence.py`, `photos/test_flows.py`; encadenado solo en `infra/e2e/phase4_multidevice.py` (requiere Mailpit, fuera de CI) | Ningún test de pytest lo encadena |
| b) candidatos → voto → idempotencia → reputación | **Parcial/casi completo** | `matchmaking/test_api.py`, `test_assignment.py`; `evaluations/test_record.py`, `test_api.py`, `test_concurrency.py`; `reputation/db/test_processing.py`, `test_recompute.py:253` (`real_flow_match_and_reprocess`, por servicios) | voto HTTP → `GET` reputación tras el proceso no encadenado |
| c) recomendación → me interesa / descartar | **Completo** | `connections/test_api_decisions.py`, `test_decisions*.py`, `test_engine_feed.py`, `security/phase7/` | oportunidad creada por fixture en HTTP (`connections/factory.py`, `open_opportunity`), no por generación |
| d) match exactamente una vez → chat → eventos | **Completo** | `connections/test_decisions_concurrency.py`, `test_matches.py`; `chat/test_api_conversations.py`; `notifications/db/test_capture.py` | — |
| e) chat: enviar, WS, leído, reconexión, orden, tercero | **Completo** | `chat/test_api_messages.py`, `test_read_state.py`, `chat/realtime/*` (uvicorn real); `infra/e2e/chat_e2e.py` (32/32) | — |
| f) bloqueo, denuncia, suspensión, auditoría | **Completo** | `safety/*`, `chat/test_safety.py`, `moderation/*`; `infra/e2e/phase8_trust_safety.py` (69/69) | — |
| g) reputación, niveles, insignias, ranking, recompensas, spotlight | **Completo** (integración) | `reputation/domain/`, `reputation/db/*` | trayectorias largas con fixtures SQL (razonable) |
| h) notificaciones | **Completo** con proveedor falso | `notifications/db/test_{capture,processing,dispatch,expo,operations,api}.py` (dedupe, horas de silencio, tokens inválidos, fallos, sesión revocada) | hechos generados por fixtures, no por acciones HTTP; push real no probado |

App móvil: 107 suites Jest (CI verde en el job móvil del último run). Los `infra/e2e/phase8..12_app_browser.js` y `apps/admin/tests/admin.e2e.mjs` no están en CI.

## 3. Casos negativos de autorización
- **Verificado (script propio, 129 operaciones OpenAPI sin token, contra `cupid_test_d`):** las 111 operaciones protegidas responden 401. Las 18 restantes son health, catálogo, legal, `auth/*` y `/media/*` (URL firmada; 422 sin firma).
- Ids ajenos → 404: bien cubierto (`security/phase6-8`, `photos/test_security.py`, chat, notificaciones, `identity/test_sessions.py`).
- Sesión revocada: `identity/test_sessions.py`, `chat/realtime/test_revalidation.py`.
- Suspendida: `safety/test_route_guard.py` usa una **lista manual** de rutas (D-07).

## 4. Hallazgos
| ID | Sev. | Ubicación | Descripción · impacto | Corrección sugerida |
|---|---|---|---|---|
| D-01 | **ALTO** | `apps/api/tests/notifications/domain/test_domain.py:363`; `.github/workflows/ci.yml` pasos Mypy→Pytest | `union-attr` de mypy. **Reproducido** en local y en CI (run 51756208877). Los pasos posteriores se saltan: el commit de Fase 12 no tiene validación de pytest/migraciones/contratos en CI. QUALITY §2 dice que mypy estricto (621 ficheros) está en verde: **falso** para el HEAD. | `assert t is not None`; volver a lanzar CI. Ejecutar mypy y pytest aunque el otro falle (`if: ${{ !cancelled() }}`). Corregir QUALITY. |
| D-02 | MEDIO | `infra/e2e/phase7_connections.py:394` | Espera `chat == {"available": False}`; desde Fase 9 es `true`. **Reproducido** en BD nueva. El script aborta ahí y el resto del recorrido (rechazo, caducidad, retirada, cuenta eliminada, reinicio) no se ejecuta: `make connections-e2e` roto. | Actualizar la aserción y repetir para descubrir fallos posteriores. |
| D-03 | MEDIO | `infra/e2e/phase6_evaluations.py:440-443` | `racers` incluye «Diego» y `target` es la primera pareja del lote de Cupido6; si sale Diego+Sara, Diego es miembro y nunca la recibe → `walk_to` falla (l.199). **Reproducido 2/2** (una en BD nueva). Las secciones 6 (resto) a 9+ no se ejecutan. | Elegir `target` sin ningún `racer` como miembro. |
| D-04 | MEDIO | `.github/workflows/ci.yml` | No hay E2E de API, navegador ni panel; D-02/D-03 llevan sin detectarse. | Job con `chat_e2e`, `phase5/6/7/8` (~30 s cada uno, medido 25–34 s) sobre BD propias; semanal para navegador. |
| D-05 | MEDIO | `apps/api/tests/identity/conftest.py:34,72-77`; `tests/test_migrations.py:13-18` | Sin guarda de nombre: `TRUNCATE … CASCADE` y `downgrade base` sobre lo que diga `TEST_DATABASE_URL` (se lee también de `apps/api/.env`, `tests/conftest.py:15-17`). Apuntar a la BD de desarrollo la borra. Reproducible por configuración (no ejecutado). | Abortar la sesión de pytest si el nombre no empieza por `cupid_test`. |
| D-06 | MEDIO | `apps/api/src/cupid_api/devtools/*/bench.py`; `docs/matchmaking/performance.md:343` | No existe ninguna prueba de carga HTTP; los bench miden capa de aplicación (motor, evaluaciones, conexiones, moderación). Sin cifras de chat/WS, notificaciones, reputación ni login (Argon2). | §7. |
| D-07 | BAJO | `tests/safety/test_route_guard.py:43-` | La lista de rutas vetadas a suspendidos es manual (no incluye conversaciones, notificaciones, dispositivos, reputación, recompensas, discover; algunas se prueban aparte). Una ruta nueva sin `member()` pasaría. Además acepta 422 como rechazo (`assert r.status_code in (403, 422)`), que puede ocultar falta de guarda (p. ej. `PUT /me/preferences` con cuerpo `None`). | Test que itere `app.openapi()["paths"]` con lista de excepciones; exigir 403 con cuerpos válidos. |
| D-08 | BAJO | `tests/{chat,connections,safety,reputation/db,notifications/db,evaluations,security/*}/conftest.py` | Aislamiento por TRUNCATE con listas distintas por módulo para tablas sin FK a `accounts` (`connection_events`, `evaluation_*`, `notification_cursors`, `reputation_cursors`, `reputation_*_runs`). Riesgo de dependencia de orden (no observado: 65 pruebas puntuales OK). Sin xdist: una sola BD compartida. | Una única lista central en `identity/conftest.py`. |
| D-09 | BAJO | `ci.yml` (`timeout-minutes: 50`) | Último verde: API 36 min (comentario dice ~28); local Fase 12: 1 h 18 min (QUALITY §2). Con ~130 pruebas más el margen se estrecha. | Medir tras arreglar D-01; dividir por matriz o xdist con BD por worker. |
| D-10 | BAJO | `ci.yml`; `Makefile` | Sin auditoría de dependencias (`pip-audit`, `npm audit`), sin escaneo de secretos, sin cobertura en API y sin umbral en móvil (`jest --coverage` sin `coverageThreshold`), sin `expo-doctor`. | Añadir pasos informativos/bloqueantes por severidad. |
| D-11 | BAJO | `tests/chat/test_review_adversarial.py:84`, `tests/matchmaking/test_ops.py:99-114`, `security/phase4/*` (`sleep(0.2/0.3)`); Jest `AssignmentScreen.test.tsx:577`, `RecommendationsScreen.api.test.tsx:194,222`, `chat/scope.test.tsx:152` | Esperas por tiempo real: posibles falsos verdes/rojos en CI cargada (la «carrera» del bloqueo puede no solaparse). No observado. | Sincronizar con eventos/`waitFor`. |
| D-12 | INFO | `ci.yml` | `checkout@v4`, `setup-uv@v6`, `setup-node@v4` avisan de Node 20 obsoleto. | Actualizar versiones. |

## 5. Omitidos / xfail / flaky
Ninguno: sin `mark.skip/xfail/flaky`, `pytest.skip`, `importorskip` en `apps/api/tests`; sin `.skip/.only/xit/todo/retryTimes` en `apps/mobile/src`. Reloj: `FakeClock` (inicio 2026-12-09) sin `datetime.now()` en pruebas; las inserciones SQL usan `now()` real, mezcla de relojes sin fallo observado.

## 6. CI frente a `make check`, y contratos
CI: ruff, formato, mypy, `alembic upgrade head`, pytest (incluye downgrade/upgrade y `compare_metadata`), contratos Python; móvil: contratos TS, ESLint, Prettier, `tsc`, Jest con cobertura, export web; Docker: compose config + build (sin arrancar la imagen ni hacer healthcheck). Cubre todo `make check`. Huecos: D-04, D-10. **mypy: la CI lo detecta (y está fallando).**

Resultados locales: `make contracts-check` → **OK** («Contracts are up to date.» / «Contratos al día.», sin cambios en el árbol). `ruff check` y `ruff format --check` (636) OK. `mypy src tests` → 1 error (D-01). Puntuales en `cupid_test_d` (`test_migrations`, `notifications/domain`, `chat/test_api_messages`): 65 passed. E2E: fase 5 34/34, chat 32/32, fase 8 69/69 OK; fases 6 y 7 fallan (D-02/03).

## 7. Prueba end-to-end que falta (la más valiosa)
`apps/api/tests/e2e/test_beta_journey.py`, solo HTTP (+ generación/procesadores como harían los bucles), reloj falso, sin SQL de preparación:
1. Dos buscadores y ≥5 Cupidos: `register` → código del correo en memoria → `verify` → edad → consentimiento → perfil, preferencias, roles → subir foto real → `logout` → `login` → `GET /me/profile` y fotos idénticos.
2. `run_generation` → cada Cupido `POST /cupid/assignments` → voto `fit`; repetir `operationId` ⇒ replay y contador +1; otra decisión ⇒ 409.
3. Ciclo `supported` → generación de oportunidades → `GET /recommendations` en ambos, sin datos de Cupidos/votos.
4. A «Me interesa» (sin match, B no observa nada) → B acepta ⇒ un `matchId`; reintento ⇒ mismo; una sola fila, un solo evento.
5. Conversación visible; envío con `clientMessageId` repetido ⇒ un mensaje; `?after=` y leído; tercero ⇒ 404.
6. Procesar reputación y notificaciones (`push_provider=fake`): nivel/impacto sin nombres; una notificación por persona y hecho, sin texto del mensaje; segunda pasada sin duplicados.
7. A bloquea B ⇒ chat 410, match terminado, sin notificación del bloqueo, envío pendiente cancelado; denuncia → caso; suspensión de B ⇒ rutas 403 y refresh revocado; `audit-verify` OK.
8. Recrear la app: todo persiste.

## 8. Prueba de carga mínima
Instalado: **ninguno** de k6/locust/wrk/ab/hey. Sí `httpx` 0.29 y `websockets` 17.4 ⇒ sin dependencia nueva: `infra/load/load_test.py` (asyncio).
- **Entorno:** BD `cupid_bench_http`, `APP_ENV=development`, `RATE_LIMIT_ENABLED=false` (solo aquí), 1 worker uvicorn (el hub del chat es en memoria), `--ws-max-size 65536`; guarda: host 127.0.0.1 y BD `*bench*`.
- **Datos:** `devtools.matchmaking.seed` (1k/10k, `SYNTHETIC_PASSWORD` por entorno, `--with-photos` en un subconjunto), `matchmaking generate`, `devtools.evaluations.seed`, `devtools.connections.seed` para oportunidades/matches por servicios. Semilla fija.
- **Escenarios:** login (aparte, por Argon2); `GET/PATCH /me/profile`; `POST /cupid/assignments` + voto; `GET /recommendations` y decisión; `GET /matches`; lista/abrir/enviar conversación y N sockets con envío→entrega; `GET /me/notifications` y contador.
- **Perfil:** 1, 10, 50, 100 usuarios virtuales, 60 s por paso, con calentamiento; salida JSON con p50/p95/p99, RPS, códigos, errores, `pg_stat_activity` (pool 5+10 por defecto, `core/config.py:55-56`).
- **Criterios propuestos (a aprobar):** 0 errores 5xx; p95 < 500 ms lecturas y < 1 s voto/envío con 50 VU; 0 mensajes perdidos o duplicados. Medir en el hardware destino; las cifras del contenedor no son capacidad.

## 9. Falsos positivos descartados / no verificado
- Descartado: CI sin pruebas de deriva de migraciones (las hacen los `test_migration.py`); rutas sin autenticación (barrido correcto).
- No verificado: suite completa de la API (la ejecuta el orquestador), Jest local, cobertura numérica, export web/`expo-doctor`, `docker build`, `phase4_multidevice.py` (Mailpit), E2E de navegador (fases 8–12) y panel admin, `npm audit`/`pip-audit`, rendimiento, fallos posteriores a D-02/D-03 en esos scripts.
