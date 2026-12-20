# Informe subagente A — Fase 9 (backend, persistencia y HTTP)

## Archivos
- Nuevo módulo `apps/api/src/cupid_api/modules/chat/` (sin `realtime/`): `domain/{text,reading,policy}.py`; `application/{errors,views,ports,context,limits,authorization,conversations,messages,reading,notify,reconcile,moderation,safety_hooks,lifecycle}.py`; `infrastructure/models.py`; `presentation/{schemas,mapping,routers,errors}.py`; `bootstrap.py`.
- `migrations/versions/0009_chat.py`.
- `connections/application/chat_access.py` (fachada); `connections/presentation/mapping.py` (`chat.available = accesible`).
- Moderación: `categories.py` (conversation/message en PERSON_TARGETS), `vocabulary.py` (`MESSAGE_SNAPSHOT`), `reports.py` (evidencia solo del mensaje).
- `api/v1/router.py`, `main.py` (`install_chat` tras connections, antes de moderation).
- Pruebas: `apps/api/tests/chat/**` (10 ficheros).

## Fuera de la lista exclusiva (justificado)
- `migrations/env.py`: import de los modelos del chat (necesario para autogenerate/`alembic check`).
- `connections/infrastructure/models.py`: `uq_matches_id_members` (el modelo debe coincidir con la migración).
- `connections/presentation/schemas.py` (solo docstring de `ChatCapability`), `safety/domain/vocabulary.py` y `safety/application/ports.py` (solo comentarios «reservado»).
- `tests/connections/test_api_matches.py`: `chat == {"available": True}` (antes False, ahora correcto).
- `contracts/openapi.json` y `apps/mobile/src/contracts/api.generated.ts` regenerados con `make contracts`.

## Firmas públicas para B
- Notificador: `chat.application.ports.ChatNotifier` (async): `message_created(ref: ConversationRef, message: MessageView)`, `read_updated(ref, reader_id: UUID, up_to_seq: int, reader_unread: int)`. Conexión: `chat.bootstrap.attach_notifier(app, notifier)` (asigna `app.state.chat.notifier`). El hook para `install_realtime` está comentado en `install_chat`. Lo llaman los servicios solo tras el commit, nunca por replays ni por lecturas sin cambio; un fallo se registra solo por tipo de excepción.
- Servicios (mismos para WS): `messages.send_message(session, ctx: ChatContext, account_id, conversation_id, client_message_id, raw_body, now) -> SendResult(message: MessageView, ref, replayed)` (commit y notificación dentro); `reading.mark_read(session, ctx, account_id, conversation_id, up_to_seq, now) -> ReadResult(ref, my_read_seq, unread_count, changed)`; `messages.list_messages(...)`; `conversations.*`.
- Errores: `ChatError(status, code: ChatErrorCode, detail, retry_after_seconds)` en `chat.application.errors`.
- Límites compartidos con HTTP: `chat.application.limits.enforce_send/enforce_read/enforce_get(ctx, account_id, now)` (lanzan `ChatError` 429; claves `chat:send10|send60|read|get:<id>` del limitador de identidad). Los servicios NO limitan: lo hace el llamador.
- Autorización: `authorization.authorize_conversation(session, account_id, conv_id, now)` (404/410) y `authorize_for_write` (con `lock_interaction` compartido).
- Mapeo de frames: `presentation.mapping.to_message(view, ref, viewer_id) -> schemas.ChatMessage` (`sentByMe`/`clientMessageId` por destinatario).
- Fachada: `connections.application.chat_access`: `authorize_conversations`, `active_match_refs`, `chat_people`, `match_events_after(session, after_id, limit)`, `match_members`.
- Resolutor de safety y oyente de identidad ya registrados en `install_chat`; `ChatContext.now()` inyectable.
- Contadores: `chat.application.reconcile.reconcile_counters(session, conversation_id=None)`.

## Desviaciones del contrato
1. `body` del envío admite `""` en el esquema (max 8000) para devolver `message_empty` en lugar de 422 genérico; los fallos de esquema usan el código global `invalid_request` (no `validation_failed`).
2. Envío: `UPDATE last_seq+1` → comprobación de idempotencia con la fila bloqueada → si es reintento, `rollback` (sin huecos de `seq`) → INSERT. Equivalente al orden del contrato.
3. Suspensión: la suspensión revoca sesiones (Fase 8), así que al suspendido le llega 401 antes que 403 `account_suspended`. La prueba acepta 401/403. El 403 `account_suspended` sigue viniendo del guard `member`, ya cubierto en tests/safety.
4. Una conversación sin perfil visible del otro se omite del listado y da 410 en el detalle.
5. En las rutas, `me = auth.account.id` se lee antes de cualquier rollback (el rollback expira la fila de identidad compartida en la misma sesión).

## Pruebas (reales)
- `ruff check .`, `ruff format --check`, `mypy src tests`: limpios (503 ficheros).
- `pytest tests/chat tests/connections tests/moderation tests/safety tests/test_migrations.py tests/test_openapi.py`: **389 passed** (9 min 20 s) contra `cupid_test_a9`. `tests/chat` solo: 52 pruebas (dominio, conversaciones, mensajes, lectura/contadores/reconcile, seguridad/moderación, notificador, logs, restricciones de BD, migración).
- `alembic` sin deriva (`test_no_drift_between_models_and_migration` pasa); subida/bajada probadas con relleno.
- Sin probar: WebSocket, app, CI remota.

## Incidencias de entorno (importante)
- Varias de mis ejecuciones tempranas de pytest se lanzaron SIN exportar `TEST_DATABASE_URL` (cada llamada de shell es independiente) y por tanto usaron `cupid_test` (la base del orquestador), con TRUNCATE y posibles interferencias o deadlocks en su suite intermedia. Revisad esa ejecución. Después usé siempre un script con la base propia.
- `cupid_test_a` quedó inservible tras un `DROP SCHEMA` mío (reconstruida con PostGIS vía `sudo -u postgres`); trabajé en una base nueva `cupid_test_a9` (solo mía; se puede borrar).

## Pendientes
- Hub, WS, oyente de safety/identidad para avisos y lifespan (B). `conversation.changed` usará `match_events_after`.
- Plazo de conservación de conversaciones inaccesibles: pendiente de revisión jurídica (ADR 0024).
