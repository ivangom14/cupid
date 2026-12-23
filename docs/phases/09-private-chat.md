# Fase 9 — Chat privado entre matches

Estado: ✅ 🧪 Implementada, **pendiente de validación del propietario** (no aceptada) · Inicio: 2026-12-20 (autorizada por el propietario: «Vamos con la fase 9») · Commits: «Fase 9: chat privado entre matches» (commit autorizado por el propietario el 2026-12-20; ver `git log`)
Contrato: [09](contracts/09-contract.md) · ADR: [0024](../decisions/0024-chat-privado-y-tiempo-real.md) · Informes: [A](contracts/09-report-A.md) · [B](contracts/09-report-B.md) · [C](contracts/09-report-C.md) · [D](contracts/09-report-D.md)

## Objetivo

Mensajería de texto privada entre las dos personas de un match mutuo y vigente: persistente en PostgreSQL, con entrega en tiempo real, estados de lectura y no leídos, e integrada con los bloqueos, denuncias y medidas de la Fase 8. Sin una segunda arquitectura: mismo monolito, misma base de datos y misma identidad.

## Auditoría inicial (2026-12-20)

- Rama `claude/cupii-fase-1-dev-n21oq8`, árbol limpio, último commit `e64b63c` (CI de la API a 50 min) sobre `69677b5` (Fase 8). **Discrepancia corregida:** el INDEX decía «Fase 8 sin commit», pero `69677b5` existe en el remoto.
- Línea base antes de tocar nada (worktree limpio de `HEAD`, BD nueva): API **1965 passed**; app **89 suites / 1033 tests**.
- Modelo real de match: `matches` (Fase 7), uno por pareja para siempre (`UNIQUE(account_low, account_high)`), estados `active|ended|restricted|unavailable`; nace solo en `decisions._create_match`. Autorización central: `connections.application.authorization.authorize_match`. `MatchDetail.chat.available` existía fijo a `false`.
- Fase 8: bloqueos terminan el match (`end_reason='safety'`) con `ConnectionsSafetyListener`; restricciones `contact` y suspensión vía `safety_of`; `member(capability)` en rutas. `InteractionContext.CHAT` y `TargetKind.MESSAGE/CONVERSATION` estaban reservados sin resolutor.
- Identidad: JWT de acceso de 10 min validado contra la sesión en BD en cada petición; revocación central en `IdentityRepository.revoke_sessions`.
- Outbox `connection_events` (solo ids) con `match_ended`/`match_unavailable`: base para los avisos en tiempo real.
- Dependencias: `websockets` ya venía con `uvicorn[standard]`. **Ninguna dependencia nueva** (ni API ni app).

## Alcance

**Dentro:** pestaña «Mensajes»; una conversación por match; pantalla de conversación (cabecera con acceso al perfil, burbujas, separadores de fecha, horas, compositor, teclado y zona segura, desplazamiento); mensajes de texto (≤ 2000 caracteres) idempotentes; tiempo real por WebSocket con recuperación desde PostgreSQL y respaldo HTTP; estados «Enviando/Enviado/Leído/No enviado»; contadores de no leídos; denunciar conversación o mensaje; bloquear desde el chat; restricciones y suspensión.

**Fuera (no implementado):** fotos, audio, vídeo, GIF, stickers, ubicación, ficheros, grupos, editar, borrar para ambos, reacciones, búsqueda, «en línea»/«última vez»/«escribiendo», notificaciones push, ranking, recompensas, suscripciones y cifrado de extremo a extremo (el chat **no** está cifrado de extremo a extremo: va cifrado en tránsito con HTTPS/WSS y el servidor lo almacena).

## Decisiones (ADR 0024)

- Módulo nuevo `chat`; dependencias `identity ← safety ← connections ← chat ← moderation`. El chat solo entra en conexiones por la fachada `connections.application.chat_access`.
- **id de la conversación = id del match** (PK y FK compuesta a `matches(id, account_low, account_high)`): imposible una segunda conversación por match ni miembros distintos de los del match.
- Materialización perezosa (`INSERT … ON CONFLICT DO NOTHING`) + relleno en la migración para los matches activos.
- El emisor se guarda como **lado** (`low|high`), nunca como id: es estructuralmente un miembro. La API nunca devuelve ids de cuenta (`sentByMe`).
- `seq` por conversación con `UPDATE … last_seq = last_seq + 1 RETURNING` (serializa los envíos de una conversación; sin huecos en reintentos).
- Lectura monótona por lado (`*_read_seq` solo sube) y contadores `*_unread` en la misma transacción; `reconcile_counters` los recalcula.
- WebSocket `/api/v1/chat/socket` con **hub en memoria** (una instancia de API). El socket solo avisa; la verdad es PostgreSQL. Varias instancias ⇒ `LISTEN/NOTIFY` (sin Redis/colas).
- Política versionada `chat-1` (`chat/domain/policy.py`): envío 8/10 s y 30/min; lectura 120/min; 5 sockets por cuenta (el 6.º expulsa al más antiguo, 4409); 20 conexiones/min por cuenta y 60/min por IP; autenticación ≤ 10 s; inactividad 75 s; latido 25 s; frame ≤ 16 KiB (uvicorn `--ws-max-size 65536`).
- Conservación: bloqueo o fin del match ⇒ la conversación se conserva inaccesible para ambos (evidencia de moderación); eliminación de cualquiera de las dos cuentas ⇒ se borra en cascada. **El plazo de conservación de conversaciones inaccesibles queda pendiente de revisión jurídica**; no se borra nada automáticamente.

## Modelo de datos (migración `0009_chat`)

- `chat_conversations`: `match_id` PK (FK compuesta a `matches`, `ON DELETE CASCADE`), `account_low < account_high`, `last_seq`, `last_message_at`, `last_activity_at`, `low_read_seq`/`high_read_seq` (`0 ≤ x ≤ last_seq`), `low_unread`/`high_unread` (≥ 0). Índices por cuenta y actividad para el listado por keyset.
- `chat_messages`: `id` uuid, `conversation_id` FK, `seq` (`UNIQUE(conversation_id, seq)`), `sender_side`, `body` (`CHECK char_length BETWEEN 1 AND 2000`), `client_message_id` (`UNIQUE(conversation_id, sender_side, client_message_id)`), `created_at`.
- `matches`: nueva `uq_matches_id_members (id, account_low, account_high)` para la FK compuesta.
- `moderation_evidence.kind`: nuevo valor `message_snapshot`.
- Subida, bajada y `alembic check` sin deriva probados (`tests/test_migrations.py`, `tests/chat/test_migration.py`).

## API HTTP (`/api/v1`, tag `chat`, todas con `member('contact')`)

| Ruta | Resumen |
|---|---|
| `GET /conversations` | Conversaciones accesibles por actividad (keyset `cursor`, `limit`) |
| `GET /conversations/summary` | `{unreadConversations, unreadMessages}` para la insignia |
| `GET /conversations/{id}` | Detalle (persona en vivo, `lastSeq`, `myReadSeq`, `otherReadSeq`, `unreadCount`) |
| `GET /conversations/{id}/messages` | `before`/`after`/`limit`, `seq` ascendente, `hasMore` |
| `POST /conversations/{id}/messages` | `{clientMessageId, body}` ⇒ 201; reintento ⇒ 200 `replayed`; otro cuerpo ⇒ 409 `client_message_id_reused`; 422 `message_empty`/`message_too_long`; 429 `rate_limited` |
| `POST /conversations/{id}/read` | `{upToSeq}` ⇒ `{myReadSeq, unreadCount}` (idempotente, nunca retrocede, acotado a `lastSeq`) |

No miembro o id desconocido ⇒ **404 idéntico**; miembro sin acceso (bloqueo, fin, restricción, cuenta no disponible) ⇒ **410 `conversation_unavailable` sin motivo**. Errores `application/problem+json`; la validación nunca repite el texto enviado. `MatchDetail.chat.available` refleja ahora el acceso real. Contratos en `contracts/openapi.json` y tipos TS generados (incluidos los frames WS).

## Tiempo real (WebSocket `/api/v1/chat/socket`)

- **Autenticación por el primer frame** `{type:"auth", token}` (≤ 10 s, si no 4408); nunca token en la URL (se ignora si se pone). `Origin` fuera de `cors_origins` ⇒ rechazo antes de aceptar (403, protección CSWSH); sin `Origin` (clientes nativos) se admite.
- Cliente → servidor: `auth`, `message.send`, `read`, `ping`. Servidor → cliente: `ready`, `message.ack`, `message.created`, `conversation.read`, `conversation.changed`, `error {code, ref, retryAfterSeconds}`, `pong`.
- Cierres: 4400 frame inválido · 4401 sesión no válida · 4403 sin capacidad/suspendida · 4408 sin autenticación a tiempo · 4409 demasiados sockets · 4429 demasiadas conexiones · 1009 frame grande · 1001 inactividad o cliente lento.
- **Autorización por operación**: cada `message.send`/`read` vuelve a admitir (token, sesión en BD, suspensión, `contact`) y usa los mismos servicios que HTTP (cuota compartida). El límite de frecuencia se aplica **antes** de esa comprobación (D-03).
- **Revalidación antes de entregar** (consulta en lote de sesiones vigentes; si falla, no se entrega), barrido cada 15 s, lector del outbox cada 2 s y disparos tras el commit: señal de identidad en `revoke_sessions` (logout, contraseña, suspensión, eliminación, consentimiento) ⇒ cierre inmediato; oyente de safety (`after_commit`) ⇒ bloqueo o medida ⇒ `conversation.changed` y revalidación.
- Se notifica **solo tras el commit** (persistir antes de notificar).
- App: `ChatSocket` con latido, *backoff* 1→30 s con *jitter* (tope 12 intentos), renovación del token ante 4401, pausa en segundo plano; tras cada `ready` recupera con `after=<último seq contiguo>`. Respaldo HTTP: envío siempre por HTTP idempotente; con el socket caído, refresco suave (15 s conversación abierta, 60 s resumen).

## Seguridad y privacidad

- Identidad del emisor solo del token; ningún id de cuenta viaja ni se acepta. Sin IDOR: todo pasa por `authorize_conversation` (miembro o 404).
- Texto: NFC, sin controles C0/C1 ni bidi, sin cuerpos invisibles (espacios, `Cf` y «blancos» como U+2800/U+3164, D-02), ≤ 2000 caracteres contados como PostgreSQL. Se muestra como texto plano (sin HTML, Markdown ni enlaces).
- **Ningún contenido de mensajes en logs, métricas, eventos ni auditoría** (excepciones solo por tipo; `hide_parameters`; comprobado en pruebas y en el E2E de navegador sobre el log real).
- Bloqueos consultivos de safety (`lock_interaction` compartido) en cada escritura: un bloqueo concurrente no deja mensajes nuevos tras confirmarse.
- Tokens solo en memoria/almacenamiento seguro; el socket se cierra al cambiar de cuenta (`dispose`), y la caché del chat se vacía.

## Integración con Fases 7 y 8

- Acceso al chat = `authorize_match` en vivo (Fase 7) + `safety` (`InteractionContext.CHAT`, capacidad `contact`). «Mis conexiones» muestra «Enviar mensaje» solo si `chat.available`.
- **Bloqueo** (también desde el menú «⋯» del chat): match `ended` para siempre, conversación inaccesible para ambos, sockets reciben `conversation.changed`; la otra persona ve «Esta conversación ya no está disponible» sin mención al bloqueo.
- **Denuncias** reutilizan el sistema de la Fase 8: objetivos `conversation` y `message` (solo mensajes de la otra persona; los propios ⇒ 404). La evidencia `message_snapshot` guarda **solo el mensaje denunciado**, nunca el historial. Denunciar no bloquea ni sanciona.
- **Medidas**: restricción `contact` ⇒ 403 y cierre 4403; suspensión ⇒ sesiones revocadas (401) y sockets cerrados; levantar la medida restaura el acceso si el match sigue activo.
- Eliminación de cuenta ⇒ conversaciones y mensajes borrados en cascada; la otra parte recibe `conversation.changed`.

## Frontend

- Pestañas para cuentas que buscan pareja: Cupido, Para ti, **Mensajes**, Perfil (caben a 320 px). Insignia de no leídos (máx. «9+»). En la demo: estado vacío con `DemoBadge`, sin llamadas.
- `ConversationsScreen`: avatar, nombre, vista previa, hora relativa, no leídos; estado vacío.
- `ConversationScreen` (`app/chat/[id]`): cabecera con foto y nombre (abre el perfil), menú de seguridad, separadores de fecha, burbujas (propias en violeta), horas y estado, «Nuevos mensajes» al estar desplazado arriba, contador de caracteres cerca del límite, compositor multilínea en el `footer` (≥ 16 px; teclado con `visualViewport` en web y `KeyboardAvoidingView` en nativo).
- Lectura solo con la pantalla enfocada, la app en primer plano y el final visible.
- Cola de envío en memoria por ámbito de cuenta (optimista → confirmado; «No enviado» con reintentar/descartar sin duplicar).
- Tokens de diseño y `AppText` en todo; sin colores ni tamaños literales.

## Migraciones

`0009_chat` (tras `0008_safety_moderation`): tablas, restricciones, índices, relleno de conversaciones para matches activos, ampliación de `moderation_evidence.kind`. `make api` la aplica. Bajada probada con datos.

## Pruebas (resultados reales)

| Ámbito | Resultado | Entorno |
|---|---|---|
| Línea base API antes de la fase | 1965 passed | automatizado, PostgreSQL real |
| Línea base app antes de la fase | 89 suites / 1033 tests | automatizado (Jest) |
| `tests/chat` (dominio, HTTP, lectura, seguridad, moderación, migración, logs, revisión de D) | 123 passed (tras correcciones de D) | automatizado, PostgreSQL real |
| `tests/chat/realtime` (uvicorn real en proceso + cliente `websockets`) | 40 (B) + pruebas de revisión de D | automatizado |
| Regresión A (chat, connections, moderation, safety, migraciones, OpenAPI) | 389 passed | automatizado |
| Regresión B (chat, identity, safety, OpenAPI, middleware, migraciones) | 437 passed | automatizado |
| `make chat-e2e` (uvicorn real, BD `cupid_e2e9`, sockets reales) | 32/32 comprobaciones OK | automatizado de extremo a extremo |
| App: jest completo (C) | 96 suites / 1120 tests; lint, format, typecheck OK | automatizado |
| App tras correcciones D-01/D-07: chat + realtime | 79/79 | automatizado |
| **`infra/e2e/phase9_app_browser.js`**: export web + API real, dos cuentas en contextos de Chromium (iPhone 13) | **28/28 OK** | **Chromium emulado** |
| **`make check` final** (Ruff, `ruff format`, mypy estricto 518 ficheros, pytest, contratos, ESLint, Prettier, `tsc`, Jest) | **salida 0: API 2088 passed** (35 min 34 s; 8 avisos preexistentes), **app 97 suites / 1123 tests**, contratos al día | automatizado, PostgreSQL real |
| Export web (`expo export --platform web`) | ✅ (usado en el E2E de navegador) | automatizado |

El E2E de navegador cubre: match creado por la API real; id desconocido ⇒ 404; pestaña Mensajes; abrir conversación desde la lista y desde «Enviar mensaje»; socket sin token en la URL; un solo POST por mensaje; texto literal sin enlaces; recepción en tiempo real en el otro contexto; `POST /read` y «Leído»; compositor y «Enviar» visibles a 320×568 con campo de 16 px; respuesta en tiempo real; recarga sin pérdidas ni duplicados; vista previa en la lista; denunciar mensaje propio ⇒ 404 y ajeno ⇒ 201; bloqueo desde el chat ⇒ la otra persona ve «ya no está disponible» sin mención al bloqueo, no puede escribir (410) y la conversación sale de su lista; el log de la API no contiene texto de mensajes. Capturas: `screenshots/09/app-*.png`; capturas de C (demo y datos en memoria): `screenshots/09-*.png`.

**No probado:** Safari real, Expo Go, iPhone/Android físico, `wss://` a través de `tailscale serve`, teclado real de iOS, varias instancias de API, carga con miles de sockets, CI remota.

### Revisión independiente (D) y correcciones

| Id | Hallazgo | Estado |
|---|---|---|
| D-01 (media-alta) | Fusión en vivo no contigua dejaba un hueco permanente y podía marcar leídos mensajes no vistos | **Corregido** (`hooks.ts`: solo se fusiona `seq ≤ último` o `último+1`; si hay hueco se invalida y se recupera). Pruebas `chatGap.review.test.tsx` en verde |
| D-02 | Cuerpos con «blancos» no `Cf` aceptados | **Corregido** (`text.py`) |
| D-03 | Comprobación en BD antes del límite de frecuencia en WS | **Corregido** (`endpoint.py`: límite primero) |
| D-04 | Anuncio del outbox con tope de 50 cuentas y consultas secuenciales | **Corregido** (`chat_access.members_of_matches`, una consulta) |
| D-05 | Ventana de milisegundos: un mensaje confirmado justo antes de un bloqueo puede llegar por socket a quien bloquea | **Aceptado y documentado**: nada se escribe tras el bloqueo; llega `conversation.changed` a continuación y la app purga |
| D-06 | El cursor del outbox avanzaba antes de anunciar | **Corregido** (`triggers.py`) |
| D-07 | Frame descartado sin caché durante la primera carga | **Corregido** (se invalida la consulta) |
| D-08 | El servidor confía en `upToSeq` (acotado) | Informativo: por diseño, la app envía solo lo visible |
| D-09 | `--ws-max-size 65536` depende de la forma de arranque | Documentado: `make api` y `entrypoint.sh` lo aplican |

Además, el orquestador movió la lectura directa `max(id)` del outbox (B) a la fachada `chat_access.latest_match_event_id`.

## Correcciones durante la validación

- **Perfil vacío tras «Guardar y seguir luego»** (detectado por el propietario en el iPhone): el botón salía a las pestañas sin comprobar nada y solo guardaba el borrador, así que el perfil quedaba sin nombre («, 34», Cupido «no activado»). Ahora exige «Lo básico» completo, guarda esos datos en el perfil y las pestañas devuelven al asistente si falta el mínimo (`ProfileSetupWizard.tsx`, `app/(tabs)/_layout.tsx`; pruebas en `ProfileSetupWizard.test.tsx` y `tabsGuard.test.tsx`). App: 98 suites / 1127 tests.
- **Personas de prueba para las cuentas del propietario** (petición del propietario; solo desarrollo, sin cambios en la app ni en la API). `make personas PARA=… COUNT=…` sustituye al escenario `mm-escenario-N` (`make escenario-purge CONFIRM=yes`). Detalle en README («Personas de prueba») y CHANGELOG. Pruebas: `tests/devtools/test_people.py` (8). Si una cuenta de `PARA` aún no es candidata, se niega y explica qué le falta.
- **Aviso al cerrar sesión** (`setState` durante el render): el socket del chat avisaba de su cierre mientras se desechaban los repositorios. `chatRealtime.dispose` suelta antes a los suscriptores; prueba en `chatRealtime.test.ts`.
- **Chat del iPhone siempre en «Reconectando…»:** el iPhone envía `Origin: https://TS_HOST:8443` al abrir el socket. Los `apps/api/.env` anteriores a la Fase 8 no lo incluyen en `CORS_ORIGINS`, así que el socket se rechaza. Hay que añadirlo a mano y reiniciar la API. La API registra ahora el origen rechazado y `make env` avisa si falta.
- **429 en Cupido al votar deprisa:** una sola petición de parejas por voto en vez de dos; ante un 429 al pedir parejas, se espera y se reintenta sola, sin pantalla de error (`useAssignmentDeck.ts`; 2 pruebas). App: 99 suites / 1130 tests.

## Limitaciones conocidas

- Una sola instancia de API (hub en memoria). Escalar exige `LISTEN/NOTIFY`.
- Historial sin virtualización (`ScrollView`): deuda si hay miles de mensajes en una conversación.
- Al quedar no disponible, la cabecera sigue mostrando el nombre y la foto ya cargados antes (no revela nada nuevo).
- Una carga en frío de la URL de una pestaña (`/messages`, también `/recommendations` antes de esta fase) cae en Perfil mientras se cargan los roles; los enlaces `/chat/<id>` sí funcionan.
- Denunciar un mensaje en web solo por pulsación larga (sin atajo de teclado).
- Plazo de conservación pendiente de revisión jurídica; textos legales provisionales.

## Validación manual pendiente (iPhone, Safari y Expo Go)

Preparación (Ubuntu): `make env TS_HOST=…`, `make db-up`, `make api` (aplica `0009_chat`), `SYNTHETIC_PASSWORD=<clave> make connections-scenario PRE_ACCEPT=Lucía`, `make tailnet` (comprobar que `tailscale serve` reenvía el WebSocket del :8443 a la API y que `CORS_ORIGINS` de `apps/api/.env` incluye `"https://TS_HOST:8443"`) y la app web o Expo Go según README.

Alternativa sin el escenario antiguo: `SYNTHETIC_PASSWORD=<clave> make personas PARA="tu@correo" INTERESADAS=1`. Pulsar «Me interesa» en «Para ti» crea el match; la otra persona (p. ej. `maria1@example.com`, misma clave) entra desde otro navegador. En M1–M17, «Hugo» y «Lucía» pasan a ser tu cuenta y esa persona.

| # | Prueba | Esperado |
|---|---|---|
| M1 | Hugo responde «Me interesa» a Lucía | Celebración; en «Mis conexiones» aparece «Enviar mensaje» |
| M2 | Pestaña Mensajes de ambos | Conversación con «¡Rompe el hielo!»; insignia a 0 |
| M3 | Hugo escribe y envía | «Enviando» → «Enviado»; a Lucía le llega sin recargar e insignia «1» |
| M4 | Lucía abre la conversación | La insignia baja; Hugo ve «Leído» |
| M5 | Teclado de iOS abierto | El compositor y «Enviar» quedan sobre el teclado; sin zoom al enfocar |
| M6 | Pegar 2100 caracteres | Contador visible; «Enviar» desactivado por encima de 2000 |
| M7 | Modo avión → enviar → quitarlo | «No enviado»; «Reintentar» lo envía una vez, sin duplicados |
| M8 | Bloquear la pantalla 1 min con mensajes entrantes | Al volver, los mensajes aparecen en orden y sin huecos |
| M9 | Mantener pulsado un mensaje de la otra persona → Denunciar | Hoja de denuncia; recibo sin bloqueo ni sanción |
| M10 | «⋯» → Bloquear | La otra persona ve «Esta conversación ya no está disponible» sin mención al bloqueo |
| M11 | Cerrar sesión con el chat abierto en otro dispositivo | El socket se cierra; al volver a entrar no se ve nada de la cuenta anterior |
| M12 | 320×568 (iPhone SE) | Pestañas, lista, compositor y «Enviar» visibles sin desbordes |
| M13 | VoiceOver | Burbujas leídas con autor, hora y estado; «Enviar mensaje» etiquetado |

## Deuda técnica

- `LISTEN/NOTIFY` para varias instancias; virtualización del historial; atajo de teclado para denunciar en web.
- Plazo de conservación y textos legales definitivos (revisión jurídica).
- Prueba de carga de sockets y `wss://` en staging antes de producción.

## Dependencias futuras

- Fase 10 (reputación): no puede usar el contenido de los chats; como mucho, señales agregadas y consentidas (p. ej. conversación recíproca), con ADR previo.
- Fase 12 (notificaciones): avisos de mensajes nuevos a partir de los eventos tras el commit (sin contenido del mensaje en la notificación) y preferencias.
- Fase 13 (robustez y carga): prueba de carga de sockets, `LISTEN/NOTIFY` si hay varias instancias, observabilidad del hub (solo recuentos).

## Progreso

| Bloque | Estado |
|---|---|
| Contrato, ADR 0024, documento de fase | ✅ |
| A — persistencia, migración `0009_chat`, HTTP, integración Fases 7/8 | ✅ |
| B — WebSocket, revalidación, señales de sesión | ✅ |
| C — app (Mensajes, conversación, socket) | ✅ |
| D — QA y revisión independiente; correcciones del orquestador | ✅ |
| Verificación en Chromium emulado contra la API real | ✅ 28/28 |
| `make check` final (salida 0) y documentación | ✅ |
| Validación del propietario (iPhone/Safari/Expo Go) | ⏳ |
