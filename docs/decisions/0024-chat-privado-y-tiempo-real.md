# ADR 0024 — Chat privado entre matches: modelo, autorización en vivo, tiempo real y conservación

- Estado: aceptada (Fase 9, 2026-12-20) · pendiente de validación del propietario
- Relacionadas: [0013](0013-identidad-integrada-en-el-backend.md), [0020](0020-decisiones-matches-y-conexiones.md), [0021](0021-seguridad-transversal-y-bloqueos.md), [0022](0022-moderacion-denuncias-medidas-y-administracion.md) · contrato [09](../phases/contracts/09-contract.md) · fase [09](../phases/09-private-chat.md)

## Contexto

La Fase 7 crea matches únicos por pareja y deja `authorize_match` como punto central de autorización; la Fase 8 añade bloqueos, restricciones (`contact`) y suspensiones con una política central sin caché, y reserva `InteractionContext.CHAT` y los objetivos de denuncia `message`/`conversation`. Falta la mensajería entre las dos personas de un match, con entrega en tiempo real, historial persistente y efecto inmediato de las medidas de seguridad, sin añadir infraestructura (Redis, colas) ni una segunda arquitectura.

## Decisión

### 1. Módulo `chat` y dependencias

```
identity ← safety ← connections ← chat ← moderation
```

`chat` lee conexiones **solo** por la fachada `connections.application.chat_access` (autorización, proyección de la otra persona, outbox) y la política de `safety`. Nadie importa `chat` salvo `moderation` (evidencia de un mensaje denunciado) y el cableado de `main.py`.

### 2. Una conversación por match, con el mismo id

- `chat_conversations.match_id` es PK y FK compuesta `(match_id, account_low, account_high) → matches`: una conversación por match por construcción y los miembros son exactamente los del match.
- La fila se **materializa** de forma idempotente (`INSERT … ON CONFLICT DO NOTHING`) al listar, abrir o enviar, y la migración rellena las de matches activos. No se toca la creación del match de la Fase 7 (sigue naciendo solo en `decisions._create_match`).
- El id de conversación ya es una manija pública de ambos miembros (el id del match); no da información nueva y no es enumerable (UUIDv4 + autorización en cada petición).

### 3. Mensajes

- `sender_side ∈ {low, high}` en lugar del id del emisor: un emisor ajeno es imposible en la BD.
- `seq` por conversación asignado bajo el bloqueo de la fila (`UPDATE … last_seq + 1 RETURNING`): orden total estable, sin huecos y cursor entero para paginar y recuperar (`after=<seq>`).
- Idempotencia: `UNIQUE (conversation_id, sender_side, client_message_id)`; el reintento con el mismo cuerpo devuelve el mismo mensaje, con otro cuerpo 409. Entrega «al menos una vez» en transporte, «una vez» visible para el usuario (deduplicación por `id`/`clientMessageId`).
- Lectura monótona por lado (`low_read_seq`/`high_read_seq`) y contadores `*_unread` mantenidos en la misma transacción; conciliables a partir de los mensajes.
- Texto normalizado sin alterarlo innecesariamente (saltos de línea, NFC, controles y bidi fuera, extremos recortados), ≤ 2000 caracteres; el cliente nunca interpreta HTML ni crea enlaces.

### 4. Autorización en vivo

Toda lectura y escritura (HTTP y WebSocket) pasa por `member(Capability.CONTACT)` y `authorize_match(...).accessible` (match `active`, cuentas activas, sin bloqueo, `contact` en ambas). No miembro ⇒ 404 idéntico a desconocido; miembro sin acceso ⇒ 410 sin motivo. Los envíos toman primero el bloqueo consultivo compartido de `safety` (`lock_interaction`), así un bloqueo o una medida y un envío concurrentes se serializan.

### 5. Tiempo real: WebSocket con hub en proceso y PostgreSQL como verdad

- Un socket por cliente en `/api/v1/chat/socket` (todas sus conversaciones). Autenticación con el **primer frame** (`auth` + token de acceso): nunca tokens en la URL. `Origin` en lista permitida si existe; sin cookies en el socket ⇒ sin CSWSH.
- El hub vive en memoria de la instancia; el mensaje se persiste y se confirma **antes** de avisar. Si se pierde un aviso, el cliente lo recupera al reconectar (`after=<seq>`). No hay mensajes solo en memoria.
- Revalidación: en cada operación, antes de cada entrega (sesiones destino, en lote), en un barrido periódico y por disparos tras commit (cierre de sesión, bloqueo, medidas, eliminación de cuenta, fin de match leído del outbox `connection_events`).
- Alternativas descartadas: SSE + POST (dos canales y peor en Expo Go), sondeo (latencia y carga), Redis/colas (sin necesidad medida). **Varias instancias** exigirán difundir con `LISTEN/NOTIFY` de PostgreSQL (misma interfaz `ChatNotifier`); hasta entonces la API sigue siendo de una instancia (como las fotos en disco local).

### 6. Denuncias y bloqueos desde el chat

Se reutiliza la Fase 8: resolutores `conversation` y `message` en `safety`; la denuncia de un mensaje guarda **solo ese mensaje** como evidencia `message_snapshot` (sensible, con la retención de moderación); nunca el historial completo. Bloquear termina el match (Fase 8) y con él la conversación, para siempre.

### 7. Conservación y eliminación

- Bloqueo, fin del match, restricción o suspensión: la conversación queda inaccesible y **se conserva** (no hay política aprobada para borrarla).
- Eliminación de la cuenta de cualquiera de los dos: se borra la conversación completa (los dos lados), porque nadie puede volver a acceder a ella; las evidencias ya capturadas por denuncias siguen la retención de moderación.
- Plazo máximo de conservación de conversaciones inaccesibles: **pendiente de revisión jurídica** (deuda registrada).
- El chat **no** está cifrado de extremo a extremo: TLS en tránsito y las medidas de PostgreSQL y del servidor en reposo. E2EE exigiría gestión de claves por dispositivo y cambiaría la moderación; no se improvisa.

## Consecuencias

- Sin infraestructura nueva ni dependencias nuevas en la API (`websockets` ya llega con `uvicorn[standard]`).
- La autorización por petición cuesta unas pocas consultas; aceptable al volumen actual (medir en la Fase 13).
- Una sola instancia de API hasta implantar `LISTEN/NOTIFY`.
- `TargetKind.MESSAGE`/`CONVERSATION` dejan de estar reservados.
