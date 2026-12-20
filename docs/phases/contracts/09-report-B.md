# Informe subagente B — Fase 9 (tiempo real y seguridad)

## Archivos
- **Nuevos** `apps/api/src/cupid_api/modules/chat/realtime/`: `frames.py` (frames Pydantic `ChatClientFrame`/`ChatServerFrame` + variantes, códigos de cierre, publicación en OpenAPI), `hub.py` (hub en memoria = `ChatNotifier`, registro por cuenta/sesión, admisión y revalidación), `endpoint.py` (`/api/v1/chat/socket`), `triggers.py` (lector del outbox, oyente de safety, oyente de identidad), `install.py` (cableado + `realtime_lifespan`).
- `modules/chat/bootstrap.py` (`install_realtime` + `attach_notifier(app, hub)`), `main.py` (`realtime_lifespan` en el lifespan).
- `modules/identity/application/signals.py` (nuevo: suscriptores débiles; aviso **tras el commit**), llamada en `identity/infrastructure/repository.py::revoke_sessions`.
- `Makefile` (`--ws-max-size 65536` en `make api`; `chat-e2e-db`, `chat-e2e`), `infra/e2e/chat_e2e.py`.
- Pruebas `apps/api/tests/chat/realtime/{conftest,wsutil,test_connection,test_messaging,test_revalidation}.py`.
- Contratos: `contracts/openapi.json` y `apps/mobile/src/contracts/api.generated.ts` regenerados (`make contracts`); `apps/mobile/src/data/realtime/frames.ts` ahora reexporta los tipos generados.

## Fuera de la lista exclusiva (justificado)
- `apps/api/entrypoint.sh`: el `--ws-max-size 65536` va aquí (el Dockerfile no contiene el comando de uvicorn).
- `identity/application/sessions.py`: nueva `live_session_ids(session, ids, now)` (una consulta; el chat no importa la infraestructura de identidad).
- `core/config.py`: `chat_ws_max_connections` (por defecto 2000) para el límite global configurable.
- `apps/mobile/src/features/chat/hooks.ts` (1 línea): `unreadCount` generado es `number | null`; se comprueba `typeof === 'number'`. El cliente de C respetaba el contrato §5; sin más cambios en `data/realtime`.
- Bases: se recreó `cupid_test_d` (estaba con un esquema antiguo sin `ix_moderation_cases_open_order`; no es un fallo del código) y se creó `cupid_e2e9`.

## Decisiones
- **Origen**: con `Origin` fuera de `cors_origins` se cierra antes de aceptar (HTTP 403); sin `Origin` se acepta. Token solo en el primer frame (≤10 s ⇒ 4408). Frames >16 KiB ⇒ 1009 (comprobado en la app; el límite duro de uvicorn es 64 KiB). Inactividad 75 s ⇒ cierre 1001.
- **Admisión** (`hub.admit`): `IdentityService.authenticate` + requisitos + suspensión + `contact` ⇒ 4401/4403. Se vuelve a ejecutar con el token guardado (solo en memoria) **en cada operación** y en cada barrido, así una sesión revocada o un token caducado se detecta siempre.
- **Operaciones**: `message.send`/`read` llaman a `messages.send_message`/`reading.mark_read` y a `limits.enforce_*` (mismas claves que HTTP: la cuota se comparte). Errores ⇒ frame `error {code, ref, retryAfterSeconds}`; no miembro ⇒ `conversation_not_found` idéntico a id desconocido.
- **Entrega**: antes de cada `message.created`/`conversation.read`/`conversation.changed` una consulta en lote comprueba las sesiones destino (y caducidad del token); las no vigentes se cierran con 4401 **sin recibir nada**. Si la comprobación falla, no se entrega (falla cerrado).
- **Disparos tras commit**: señal de identidad (`revoke_sessions` ⇒ logout, revocar sesión, cambio/restablecimiento de contraseña, suspensión, eliminación, consentimiento) ⇒ revalidación de esa cuenta al instante; oyente de safety (`after_commit` de la sesión): bloqueo ⇒ lectura inmediata del outbox (el match termina ⇒ `match_ended` ⇒ `conversation.changed` a ambos); medida ⇒ revalida los sockets de la cuenta y avisa (`conversation.changed`) por cada match activo; eliminación de cuenta: oyente de identidad **insertado el primero** (lee las conversaciones antes de que connections/chat las borren) y avisa a las contrapartes tras el commit.
- **Outbox** `connection_events`: cursor en memoria, se inicia en el máximo cuando se registra el primer socket (y en el arranque del lifespan); sondeo cada 2 s. Para el máximo inicial hay un `SELECT max(id)` directo (única lectura fuera de la fachada `chat_access`, que solo ofrece «después de»). Matches sin conversación materializada se resuelven con `match_members` sobre las cuentas conectadas (tope 50).
- **Lifespan**: barrido cada 15 s y lector cada 2 s; desactivados con `app_env == "test"` o intervalo 0. Las pruebas llaman a `hub.sweep()` / `outbox.poll()`.
- **OpenAPI**: las variantes y los dos `RootModel` entran en `components.schemas` (`app.openapi` envuelto); las uniones se publican como `anyOf` (el generador TS del repo no lee `oneOf`) y `type` se marca siempre requerido.
- `ChatErrorFrame.ref` es UUID (clientMessageId o id de conversación); el servidor omite campos opcionales ausentes (nivel superior) y mantiene los `null` explícitos dentro de `message`.

## Pruebas reales
- **Calidad** (apps/api): `ruff check .` limpio, `ruff format --check .` limpio, `mypy src tests` sin errores (516 ficheros); `make contracts-check` «Contratos al día».
- **WebSocket** `tests/chat/realtime` (uvicorn real en proceso, cliente `websockets`, PostgreSQL `cupid_test_d`): **40 pruebas pasan** (conexión 20, mensajería 9, revalidación 11; ver lista abajo). Cobertura: autenticado, sin auth (4408), token inválido (4401), token en la URL ignorado, primer frame no-auth, basura (4400), origen no permitido (403), permitido/sin Origin, 5 frames inválidos ⇒ 4400, campos extra, binario, >16 KiB y >64 KiB (1009), 6.º socket ⇒ 4409 al más antiguo, límites por cuenta e IP (4429) y global, inactividad, envío autorizado (ack + `message.created` al otro y a la otra sesión propia), tercero ⇒ mismo error que id desconocido, cuerpos vacío/ZW/largo, rate limiting compartido con HTTP, reintentos sin duplicados (WS↔HTTP, reuso ⇒ 409), lectura (`me`/`other`), reconexión + `after=`, sesiones simultáneas, logs sin contenido, logout (cierre inmediato por señal), revocar una sesión, cambio de contraseña, token caducado (reloj inyectable + barrido), sesión revocada por SQL sin señal (no se entrega nada y se cierra), operación con sesión revocada, bloqueo (solo `conversation.changed`, luego `conversation_unavailable`), suspensión (4401/4403), restricción `contact` (4403, reconexión rechazada, levantar), fin del match (outbox ⇒ `conversation.changed`), eliminación de cuenta, barrido sin falsos cierres.
- **Regresión** `pytest tests/chat tests/identity tests/safety tests/test_openapi.py tests/test_middleware.py tests/test_migrations.py`: **437 passed, 2 warnings en 412,98 s** (contra `cupid_test_d`; incluye mis 40 de realtime y las 52 de A).
- **E2E real** `make chat-e2e` (uvicorn real + `cupid_e2e9`): **32 comprobaciones OK en 30 s** (sin match no hay chat, match por la API real, envío/ack/recepción/lectura, reintentos sin duplicados, recuperación con `after=`, reinicio de uvicorn con sockets abiertos sin perder mensajes, logout ⇒ 4401, bloqueo ⇒ `conversation.changed`).
- **App**: `npm run lint` y `npm run typecheck` limpios; `npx jest src/data/realtime src/features/chat`: 5 suites, 76 pruebas OK (aviso preexistente de Jest «worker failed to exit gracefully»).
- Incidencia durante la ejecución: la primera pasada falló 4 pruebas: 3 por el esquema obsoleto de `cupid_test_d` (recreada) y `test_policy_queries_are_constant_in_the_number_of_pairs` (5 ≠ 4) porque mi tarea en segundo plano tras `restrict()` ejecutaba una consulta durante la medición; ahora no hace nada si no hay sockets (corregido y comprobado).
- **No probado**: safari/iPhone/Expo Go, `wss://` con TLS (Tailscale), varias instancias, carga con miles de sockets, CI remota.

## Pendientes / notas
- Una sola instancia (hub en memoria); varias ⇒ `LISTEN/NOTIFY` (ADR 0024 §5).
- El token de acceso caduca a los 10 min: el socket se cierra con 4401 en el siguiente barrido (≤15 s) o antes en cualquier entrega/operación; el cliente renueva y reconecta (ya implementado por C).
- `maximum` de la cola de envío por socket: envío con tiempo máximo de 5 s; un cliente lento se cierra (1001) y recupera por HTTP.
- ~~Lectura directa de `SELECT max(id)` sobre `connection_events`~~: corregido por el orquestador con `chat_access.latest_match_event_id`.
