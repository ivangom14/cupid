# Contrato de trabajo — Fase 9 (chat privado entre matches)

Orquestador: escribe este contrato, el [ADR 0024](../../decisions/0024-chat-privado-y-tiempo-real.md) y el documento de fase; después integra, revisa y valida. **Lee antes de empezar:** CLAUDE.md, ADR 0024, [ADR 0020](../../decisions/0020-decisiones-matches-y-conexiones.md) §6 (autorización de matches), [ADR 0021](../../decisions/0021-seguridad-transversal-y-bloqueos.md) (política central) y [ADR 0022](../../decisions/0022-moderacion-denuncias-medidas-y-administracion.md) §2–§6 (denuncias y evidencias).

## 0. Reglas comunes

- **Solo** tocas tus archivos exclusivos (§7). Un cambio fuera ⇒ explícalo en tu informe (no lo hagas).
- Python: Ruff + `ruff format` + `mypy --strict` + pytest contra PostgreSQL real (nunca SQLite). Cada subagente usa **su propia base** (`TEST_DATABASE_URL=postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid_test_<x>`; existen `cupid_test_a`, `cupid_test_b`, `cupid_test_d`; la suite las migra sola). Ejecuta tus pruebas y las de los módulos que tocas; la suite completa la ejecuta el orquestador.
- TS: ESLint + Prettier + `tsc` + Jest. Contratos: `make contracts` (puedes ejecutarlo; nunca edites a mano los `*.generated.ts`).
- No inventes resultados. No hagas commit ni push. No borres bases salvo las tuyas de prueba.
- Identidad solo del token. Nunca ids de cuenta enviados por el cliente; el cliente solo envía manijas propias (id de conversación = id de **su** match, id de mensaje).
- **Nunca** contenido de mensajes en logs, métricas, eventos (`connection_events`, `safety_events`), auditoría ni excepciones. Los errores de validación no repiten el texto.
- Informe final **breve** en `docs/phases/contracts/09-report-<X>.md` (archivos, decisiones, desviaciones, pruebas reales, pendientes). Devuelve al orquestador ≤ 25 líneas.
- Textos de UI en español. Errores `problem+json` con `code`. JSON camelCase (`ApiModel` de `core/schemas.py`).

## 1. Reglas de producto no negociables

- Solo hay conversación entre las **dos** personas de un match **accesible** (`authorize_match(...).accessible`: estado `active`, ambas cuentas activas, sin bloqueo y con capacidad `contact` ambas). Ni recomendaciones, ni Flechazos, ni parejas respaldadas, ni un «Me interesa» unilateral abren nada.
- Una conversación por match: **el id de la conversación es el id del match** (PK = FK). El cliente nunca elige destinatario ni participantes.
- Bloqueo ⇒ el match termina (Fase 8) ⇒ la conversación queda inaccesible para los dos para siempre (el match no se recrea). Restricción `contact` o suspensión ⇒ inaccesible mientras dure. Nadie recibe aviso ni motivo: «Esta conversación ya no está disponible».
- El historial **no** se borra al bloquear ni al terminar el match (no hay política aprobada); se borra al eliminar la cuenta de cualquiera de los dos (ADR 0024 §7). Plazo de conservación: pendiente de revisión jurídica.
- Nada del chat revela Cupidos, votos, evaluaciones ni el origen del match.
- Solo texto. Fuera de alcance: fotos, audio, vídeo, GIF, stickers, ubicación, archivos, grupos, edición, borrado para ambos, reacciones, búsqueda, «en línea», última conexión, «escribiendo…», push, E2EE. No se simulan.
- No se marca como leído nada que la persona no haya podido ver (pantalla abierta, app en primer plano).
- Sin enlaces automáticos (no se convierten URLs en enlaces) y sin interpretar HTML/Markdown.

## 2. Modelo de datos (migración `0009_chat`, subagente A)

`matches`: añadir `UNIQUE (id, account_low, account_high)` (`uq_matches_id_members`) para la FK compuesta.

`chat_conversations` (una fila por match; se **materializa** de forma idempotente con `INSERT … ON CONFLICT DO NOTHING` al listar, abrir o enviar; la migración rellena las de matches `active` existentes):

| Columna | Tipo | Regla |
|---|---|---|
| `match_id` | uuid PK | FK compuesta `(match_id, account_low, account_high)` → `matches(id, account_low, account_high)` `ON DELETE CASCADE` |
| `account_low`, `account_high` | uuid NOT NULL | FK `accounts` `ON DELETE CASCADE`; `CHECK (account_low < account_high)` |
| `created_at` | timestamptz NOT NULL default now() | |
| `last_seq` | bigint NOT NULL default 0 | `CHECK (last_seq >= 0)` |
| `last_message_at` | timestamptz NULL | |
| `last_activity_at` | timestamptz NOT NULL | `created_at` del match al materializar; `created_at` del último mensaje después |
| `low_read_seq`, `high_read_seq` | bigint NOT NULL default 0 | `CHECK (0 <= x AND x <= last_seq)` |
| `low_unread`, `high_unread` | integer NOT NULL default 0 | `CHECK (x >= 0)`; contadores mantenidos en la misma transacción |

Índices: `ix_chat_conversations_low_activity (account_low, last_activity_at DESC, match_id DESC)` y el gemelo `high`.

`chat_messages`:

| Columna | Tipo | Regla |
|---|---|---|
| `id` | uuid PK | `uuid4` del servidor |
| `conversation_id` | uuid NOT NULL | FK `chat_conversations(match_id)` `ON DELETE CASCADE` |
| `seq` | bigint NOT NULL | `UNIQUE (conversation_id, seq)`; `CHECK (seq >= 1)`; asignado con `UPDATE chat_conversations SET last_seq = last_seq + 1 … RETURNING` (serializa envíos por conversación) |
| `sender_side` | text NOT NULL | `CHECK (sender_side IN ('low','high'))` — el emisor es **estructuralmente** un miembro; no se guarda su id |
| `body` | text NOT NULL | `CHECK (char_length(body) BETWEEN 1 AND 2000)` |
| `client_message_id` | uuid NOT NULL | `UNIQUE (conversation_id, sender_side, client_message_id)` (idempotencia) |
| `created_at` | timestamptz NOT NULL default now() | UTC del servidor (reloj inyectable `ctx.now()`) |

`moderation_evidence.kind`: ampliar el CHECK con `message_snapshot`. `downgrade` revierte todo (borra las tablas del chat y las evidencias `message_snapshot`).

## 3. Reglas de dominio (`modules/chat/domain`, puras)

- `MESSAGE_MAX_CHARS = 2000`; el esquema HTTP/WS acepta como mucho 8000 caracteres brutos (422 `validation_failed` antes de normalizar).
- `normalize_body(raw) -> str`: `\r\n`/`\r` → `\n`; NFC; quitar caracteres de control (C0, DEL, C1) salvo `\n` y `\t`; quitar controles bidi `U+202A–U+202E` y `U+2066–U+2069`; `strip()` de extremos. Vacío o sin ningún carácter visible (solo espacios o categoría `Cf`) ⇒ `message_empty`; > 2000 ⇒ `message_too_long`. No se recorta ni se colapsa nada más.
- `preview(body)`: primera línea no vacía, máximo 120 caracteres (con «…»).
- Lectura monótona: `new_read = min(max(old, up_to), last_seq)`; si no cambia, **no se escribe**. `unread` del lector = nº de mensajes del **otro** lado con `seq > new_read`.
- Política versionada `CHAT_POLICY_VERSION = "chat-1"` con: límites de envío (8 por 10 s y 30 por minuto por cuenta), lecturas (120/min), páginas (mensajes 30 por defecto, máx. 100; conversaciones 20, máx. 50), sockets (5 por cuenta, 20 conexiones/min por cuenta, 60/min por IP), `AUTH_TIMEOUT=10 s`, `IDLE_TIMEOUT=75 s`, `HEARTBEAT=25 s`, `REVALIDATE_EVERY=15 s`, `MAX_FRAME_BYTES=16384`, `MAX_INVALID_FRAMES=5`. Cambiar parámetros exige cambiar la versión.

## 4. API HTTP (`/api/v1/conversations`, tag `chat`; subagente A)

Todas las rutas: `member(Capability.CONTACT)` (401 / 403 `account_requirements_pending` / `account_suspended` / `capability_restricted`) + límite por cuenta. Autorización **en vivo** de la conversación en cada petición (`authorize_match`): no miembro o desconocida ⇒ 404 `conversation_not_found` (idéntico); miembro pero no accesible ⇒ 410 `conversation_unavailable` (sin motivo).

| Método y ruta | Cuerpo / query | Respuesta |
|---|---|---|
| `GET /conversations` | `cursor?` (≤200), `limit?` | `ConversationPage { items: ConversationSummary[], nextCursor }`. Solo accesibles, orden `last_activity_at DESC, match_id DESC` (keyset). Materializa antes las de sus matches activos. |
| `GET /conversations/summary` | — | `ConversationsSummary { unreadConversations, unreadMessages }` (solo accesibles; acotado a 200 conversaciones con no leídos) |
| `GET /conversations/{id}` | — | `ConversationDetail` |
| `GET /conversations/{id}/messages` | `before?` \| `after?` (seq ≥ 0, excluyentes ⇒ 422), `limit?` | `MessagePage { items: ChatMessage[] (seq ascendente), hasMore }`. Sin cursor: los últimos `limit`; `before`: los `limit` anteriores; `after`: los siguientes (`hasMore` ⇒ pedir otra vez). |
| `POST /conversations/{id}/messages` | `SendMessageRequest { clientMessageId: uuid, body: str(1..8000) }` | 201 `MessageReceipt { message, replayed:false }`; 200 con `replayed:true` si es reintento (mismo cuerpo normalizado). Mismo `clientMessageId` con otro cuerpo ⇒ 409 `client_message_id_reused`. 422 `message_empty` / `message_too_long`. 429 `rate_limited` (+`Retry-After`). |
| `POST /conversations/{id}/read` | `MarkReadRequest { upToSeq: int ≥ 0 }` | 200 `ReadState { myReadSeq, unreadCount }` (idempotente; nunca retrocede) |

Esquemas (camelCase):
- `ChatPerson { firstName, age, photo: ConnectionPhoto | null }` (proyección en vivo reutilizando la de conexiones; sin apellidos, distancia ni ids).
- `LastMessage { preview, sentByMe, createdAt, seq }`.
- `ConversationSummary { id, person: ChatPerson, lastMessage: LastMessage | null, unreadCount, lastActivityAt, mediaExpiresAt }`.
- `ConversationDetail { id, status: 'active', person: ChatPerson, createdAt (del match), lastSeq, myReadSeq, otherReadSeq, unreadCount, mediaExpiresAt }`.
- `ChatMessage { id, conversationId, seq, sentByMe, body, createdAt, clientMessageId | null }` (`clientMessageId` solo en los propios). **Nunca** id de cuenta del emisor.

`MatchDetail.chat.available` (Fase 7) pasa a ser `true` cuando la conexión es accesible (la conversación tiene el mismo id).

Orden transaccional del envío: `lock_interaction(low, high, shared=True)` (consultivos de safety) → `authorize_match` → materializar conversación → `UPDATE … last_seq+1 RETURNING` (bloquea la fila) → INSERT mensaje (ON CONFLICT de idempotencia ⇒ reintento) → contadores (`unread` del otro +1, `last_activity_at`) → commit → **después** `ctx.notifier.message_created(...)` (nunca antes del commit; si falla, no afecta a la respuesta).

## 5. Tiempo real (`/api/v1/chat/socket`, WebSocket; subagente B)

- **Origen:** si llega `Origin`, debe estar en `settings.cors_origins` (si no ⇒ cierre antes de aceptar, HTTP 403). Sin `Origin` (clientes nativos) se acepta: no hay cookies ni credenciales ambientales en el socket, así que no hay CSWSH. Producción solo `wss://` (TLS en el proxy).
- **Autenticación:** nada en la URL. Primer frame en ≤ 10 s: `{"type":"auth","token":"<access token>"}` → `IdentityService.authenticate` + requisitos + suspensión + `contact`. Respuesta `{"type":"ready","heartbeatSeconds":25,"policyVersion":"chat-1"}`.
- **Frames del cliente:** `auth`, `ping`, `message.send {conversationId, clientMessageId, body}`, `read {conversationId, upToSeq}`. Cada operación reautoriza en BD (sesión vigente, cuenta activa, safety, conversación) con los **mismos servicios** que HTTP y los mismos límites (mismas claves del limitador).
- **Frames del servidor:** `ready`, `pong`, `ack {ref: clientMessageId, message, replayed}`, `message.created {conversationId, message}` (a todos los sockets de los dos miembros, `sentByMe` calculado por destinatario), `conversation.read {conversationId, reader: 'me'|'other', upToSeq, unreadCount?}` (`unreadCount` solo para `me`), `conversation.changed {conversationId}` (vuelve a consultar: terminada, bloqueada, restringida o recuperada; sin motivo), `error {code, ref?, retryAfterSeconds?}`.
- **Cierres:** `4400` protocolo/frames inválidos repetidos · `4401` no autenticado, token caducado o sesión revocada (el cliente renueva el token y reconecta) · `4403` suspensión, `contact` restringido o requisitos (no reconectar hasta que cambie el estado) · `4408` sin `auth` a tiempo · `4409` sustituida por superar 5 sockets (se cierra la más antigua) · `4429` demasiadas conexiones · `1009` frame > 16 KiB · `1001` apagado del servidor.
- **Revalidación:** antes de entregar cada evento se comprueba en lote que las sesiones destino siguen vigentes (una consulta); barrido cada 15 s (sesión revocada/caducada, cuenta inactiva, suspensión, `contact`, token caducado); disparos inmediatos tras commit: cierre de sesión/revocación (señal de identidad), bloqueo y medidas (oyente de safety), eliminación de cuenta y consentimiento (oyente de identidad), fin o indisponibilidad de matches (lectura del outbox `connection_events` cada 2 s ⇒ `conversation.changed`).
- **Una instancia de API** (hub en memoria, como las fotos en disco). El socket es solo aviso: la verdad es PostgreSQL. Al reconectar el cliente pide `GET …/messages?after=<último seq>` y vuelve a cargar la lista. Varias instancias ⇒ `LISTEN/NOTIFY` de PostgreSQL (ADR 0024 §5), no Redis.
- Los esquemas de los frames (Pydantic) se añaden a `components.schemas` del OpenAPI (`ChatClientFrame`, `ChatServerFrame` y sus variantes) para generar tipos TS.

## 6. Integración con Fases 7 y 8 (subagente A)

- `connections.application.chat_access` (fachada nueva, única puerta del chat a conexiones): `authorize_conversations(session, account_id, ids, now) -> dict[UUID, AuthorizedMatch]` (solo miembros), `active_match_refs(session, account_id) -> list[MatchRef]`, `chat_people(session, ctx, account_id, items, now) -> dict[UUID, (ChatPerson-data, media_expires_at)]` reutilizando la proyección de `to_match_summaries`, y `match_events_after(session, after_id, limit)` (outbox; solo ids y tipo).
- Safety: resolutor de chat para `TargetKind.CONVERSATION` (id = conversación; miembro; `live` si accesible; si no, ventana de 30 días desde `ended_at`; `source=connection`) y `TargetKind.MESSAGE` (id de mensaje de **la otra** persona en una conversación propia; misma ventana). Bloquear desde el chat usa `match` o `conversation`; ambos terminan el match.
- Moderación: `conversation` y `message` se admiten en las categorías de persona (`PERSON_TARGETS`). Una denuncia de `message` guarda **solo ese mensaje** como evidencia `message_snapshot` `{messageId, seq, sentAt, body}` (`sensitive=True`, retención de moderación) vía `chat.application.moderation.message_evidence(...)`; una de `conversation` guarda solo la referencia de interacción. Nunca el historial completo.
- Identidad: oyente de chat `on_account_deleted` borra las conversaciones del titular (cascada a mensajes) en la misma transacción.

## 7. Archivos exclusivos

| Subagente | Archivos |
|---|---|
| **A — backend, persistencia y HTTP** | `apps/api/src/cupid_api/modules/chat/**` **excepto** `chat/realtime/**`; `migrations/versions/0009_chat.py`; `modules/connections/application/chat_access.py`, `modules/connections/presentation/mapping.py` (solo `chat.available`); `modules/moderation/domain/{categories,vocabulary}.py`, `modules/moderation/application/reports.py` (solo la evidencia de mensajes), `modules/moderation/infrastructure/models.py` (CHECK); `api/v1/router.py`; `main.py` (solo `install_chat`); `apps/api/tests/chat/**` (salvo `tests/chat/realtime/**`); ajustes imprescindibles en pruebas existentes que fijen vocabularios/migración (explícalos). |
| **B — tiempo real y seguridad** | `modules/chat/realtime/**`; `modules/chat/bootstrap.py` (después de A: cablear el hub como `ctx.notifier`, el oyente de safety y el ciclo de vida); `main.py` (lifespan del chat); `modules/identity/application/signals.py` (nuevo) + la llamada en `identity/infrastructure/repository.py::revoke_sessions`; `contracts.py` (frames en OpenAPI); `Makefile` y `apps/api/Dockerfile` (`--ws-max-size 65536`); `apps/api/tests/chat/realtime/**`; `infra/e2e/chat_e2e.py` (+ objetivo `make chat-e2e`). |
| **C — app móvil** | `apps/mobile/src/features/chat/**`, `apps/mobile/src/app/(tabs)/messages.tsx`, `apps/mobile/src/app/chat/**`, `apps/mobile/src/data/api/apiChatRepository*.ts`, `apps/mobile/src/data/realtime/**`; cambios acotados en `repositories.ts`, `createRepositories.ts`, `DataSourceProvider.tsx`, `(tabs)/_layout.tsx`, `components/tabMeta.ts`/`TabBar.tsx`, `domain` (tipos del chat), `features/connections/ConnectionDetailScreen.tsx` (botón «Enviar mensaje»), `features/safety` (objetivos `conversation`/`message`), `data/auth/sessionManager.ts` (acceso a un token vigente para el socket) y sus pruebas. |
| **D — QA y revisión independiente** | Solo lectura del código + `apps/api/tests/chat/test_review_*.py`, `apps/mobile/src/features/chat/*.review.test.tsx` y su informe. Hallazgos ⇒ informe al orquestador (no corrige código de otros). |

## 8. Pruebas mínimas

Las de la §12 del encargo de la fase (backend, WebSocket, app, regresión), cada una con nombre reconocible. Negativas obligatorias: tercero (404 idéntico a desconocida), id cambiado, sin match, oportunidad sin match mutuo, match terminado/bloqueado/restringido/suspendido (410 o 403 propio), vacío, solo espacios/ZW, largo, tipos no admitidos, reintento (sin duplicado), `clientMessageId` reutilizado, concurrencia (dos envíos simultáneos con el mismo id ⇒ un mensaje; N envíos ⇒ `seq` 1..N sin huecos), contadores (propios no cuentan), lectura que no retrocede y no escribe si no cambia, eliminación de cuenta, logs sin contenido (captura de logs con un marcador en el cuerpo).
