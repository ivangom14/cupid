# ADR 0027 — Notificaciones y comunicaciones: módulo `notifications` al final de la cadena, eventos reales capturados de los outbox existentes, centro in-app persistente y push por un puerto de proveedor

- Estado: aceptada (Fase 12, 2026-12-24) · pendiente de validación del propietario
- Relacionadas: [0020](0020-decisiones-matches-y-conexiones.md) (outbox `connection_events`), [0021](0021-seguridad-transversal-y-bloqueos.md), [0022](0022-moderacion-denuncias-medidas-y-administracion.md), [0013](0013-identidad-integrada-en-el-backend.md), [0024](0024-chat-privado-y-tiempo-real.md), [0025](0025-reputacion-niveles-insignias-y-ranking.md), [0026](0026-recompensas-y-visibilidad-de-cupidos.md) · contrato [12](../phases/contracts/12-contract.md) · fase [12](../phases/12-notifications.md)

## Contexto

Hasta la Fase 11 cupii no avisa de nada fuera de cada pantalla: el chat tiene su insignia de no leídos y su WebSocket, «Para ti» y «Mis conexiones» se consultan, y la identidad envía tres correos (código de verificación, recuperación, contraseña cambiada y cuenta eliminada). El encargo de la Fase 12 pide un sistema transversal de notificaciones (centro in-app, push, preferencias, dispositivos, agrupación, frecuencia, privacidad) que reutilice los eventos reales sin acoplar los módulos de negocio al proveedor.

Auditoría (2026-12-24): las Fases 10 y 11 están implementadas y con commit pero **pendientes de validación del propietario**; la 9 se dio por validada al encargar la 10. Eventos y estados reales disponibles, todos en PostgreSQL y escritos en la misma transacción que el hecho de negocio:

| Fuente | Qué contiene | Escritor |
|---|---|---|
| `connection_events` (outbox, ADR 0020 §8) | `recommendation_created`, `match_created`, … (ids) | `connections` |
| `chat_conversations` | `last_seq`, `low/high_read_seq`, `low/high_unread`, `last_message_at` (nunca el texto) | `chat` |
| `reputation_ledger` (solo inserción) | `level_changed`, `badge_granted`, `reward_granted`, `reward_revoked` (códigos) | `reputation` |
| `reputation_rewards`, ejecuciones del ranking | ventanas temporales y posiciones en vivo | `reputation` |
| `security_events` (identidad, sin PII) | `login`, `oidc_login`, `password_changed`, `password_reset`, `sessions_revoked_others`, `refresh_reuse_detected` | `identity` |
| `moderation_actions`, `moderation_appeals` | medidas aplicadas y apelaciones resueltas | `moderation` |

No hay ningún evento de «evaluaciones pendientes» (las asignaciones de Cupido se generan al pedirlas): **no se inventa** esa notificación.

## Decisión

### 1. Módulo `notifications`, último de la cadena

`identity ← safety ← connections ← chat ← moderation ← reputation ← notifications`. Lee a los demás **solo** por fachadas de solo lectura nuevas (`*/application/notification_facts.py`) y por `safety.application.policy`; nadie importa `notifications`. Los módulos de negocio no saben que existen las notificaciones ni el proveedor: no se toca ningún productor.

### 2. Sin segundo bus de eventos: captura idempotente de los outbox existentes

Las filas de la tabla de origen **son** el outbox transaccional: si el hecho de negocio se confirma, su fila existe; si se revierte, no. El módulo las captura después y las convierte en trabajos propios en `notification_events` (una fila por destinatario y hecho, con `dedupe_key` única). Así no puede confirmarse un match sin que su notificación llegue a existir, y no se añade Redis, colas ni una segunda tabla de eventos de negocio.

Cursores por identidad o fecha tienen un hueco conocido: una transacción que obtiene el id 10 puede confirmar después de otra con el 11. Para no perder filas, cada pasada lee `id > cursor` **o** `occurred_at > ahora − 2 min` (ventana de solape), y la inserción `ON CONFLICT (dedupe_key) DO NOTHING` hace inocuo releer. El cursor solo sirve para recuperar tras una parada. Al migrar, los cursores empiezan en el final de cada fuente (no se notifica el pasado). Riesgo residual documentado: una transacción de negocio de más de 2 min (no existen hoy).

**Horizonte de captura (revisión C-01):** nunca se captura un hecho de más de 29 días (`capture_horizon`, por debajo de la retención de 30 días de los eventos). Las fuentes por fecha releen la ventana anterior a su cursor; sin este límite, al purgar el evento (y su `dedupe_key`) la siguiente pasada recrearía, cada mes, el aviso de la última medida o apelación. Los eventos de nivel e insignia, cuya clave significa «una vez en la vida», no se purgan.

La `dedupe_key` es **semántica** cuando conviene: `level:{cuenta}:{nivel}` (un nivel se notifica una vez en la vida aunque se pierda y recupere), `badge:{cuenta}:{insignia}`, `match:{match}:{cuenta}`, `chat:{match}:{cuenta}:{seq}`. Reprocesar la reputación o repetir capturas no duplica nada.

### 3. Catálogo `ntf-cat-1` (dominio puro, `domain/catalog.py`)

| Tipo | Categoría | Prioridad | Canales | Agrupación | Caducidad | Destino | Origen |
|---|---|---|---|---|---|---|---|
| `recommendation.new` | Recomendaciones | normal | in-app + push | 6 h («N recomendaciones nuevas») | 14 días | «Para ti» (nunca una persona) | `recommendation_created`, participación aún pendiente |
| `match.new` | Matches | alta | in-app + push | — | — | la conexión | `match_created` (una sola notificación por match; no hay «aceptación mutua» aparte) |
| `chat.message` | Mensajes | alta | **solo push** | por conversación | push 1 h | la conversación | estado de `chat_conversations` |
| `cupid.impact` | Actividad como Cupido | baja | in-app + push | 24 h | 30 días | «Mi actividad» (nunca la pareja) | `match_created` + votos «¡Flechazo!» válidos del Cupido; **resumen diario** (ver §9) |
| `reputation.level_up` | Logros | baja | in-app + push | — | — | «Mi reputación» | `level_changed` al alza, una vez por nivel |
| `reputation.badge` | Logros | baja | in-app + push | 1 h | — | «Insignias» | `badge_granted` |
| `reputation.ranking_top` | Logros | baja | in-app + push | — | 7 días | «Ranking» | entrar entre los 3 primeros (participantes); como mucho 1 cada 30 días |
| `reward.unlocked` | Recompensas | baja | in-app + push | 1 h | — | la recompensa | `reward_granted` (las temporales dicen «activa hasta…»: activación y desbloqueo son un solo aviso) |
| `reward.expiring` | Recompensas | baja | in-app + push | — | 3 días | la recompensa | ventana temporal que acaba en ≤ 48 h |
| `reward.revoked` | Recompensas | normal | in-app + push | — | — | la recompensa | `reward_revoked` (motivo general) |
| `account.new_login` | Seguridad y cuenta | crítica | in-app + push | — | — | Sesiones | `login`/`oidc_login` de una cuenta que ya tenía sesiones |
| `account.password_changed` | Seguridad y cuenta | crítica | in-app + push | — | — | Cuenta y seguridad | `password_changed`, `password_reset` |
| `account.sessions_revoked` | Seguridad y cuenta | crítica | in-app + push | — | — | Sesiones | `sessions_revoked_others` |
| `account.session_protected` | Seguridad y cuenta | crítica | in-app + push | — | — | Sesiones | `refresh_reuse_detected` |
| `moderation.notice` | Seguridad y cuenta | alta | in-app + push | — | — | «Mis medidas» | medida aplicada: aviso, petición de corrección, retirada de contenido, limitación, suspensión |
| `moderation.appeal_resolved` | Seguridad y cuenta | alta | in-app + push | — | — | «Mis medidas» | apelación estimada o desestimada (el resultado solo dentro de la app) |

Nunca se notifica: un bloqueo o desbloqueo, un descarte, una caducidad o invalidación de recomendación, el fin de un match (por la otra persona o por un bloqueo: serían indistinguibles), un voto, una denuncia recibida, la apertura de un caso, una medida `no_violation`, un cambio menor de puntuación o de posición, ni la congelación de la reputación. Eso evita reconstruir decisiones privadas de terceros (ADR 0020 §6, ADR 0021 §4).

### 4. Flujo de entrega

1. **Captura** (§2) → `notification_events` `pending`.
2. **Procesamiento** (por evento, transacción propia, `FOR UPDATE SKIP LOCKED`, bloqueo consultivo por destinatario): revalida en vivo (cuenta activa; suspendida ⇒ solo categoría «Seguridad y cuenta»; participación pendiente, match accesible o chat no leído según el tipo), aplica preferencias, crea o agrupa la notificación in-app y decide el push (§9). Resultado del evento: `processed` o `discarded` con un código (`recipient_inactive`, `unavailable`, `category_off`…); tras `event_max_attempts` fallos técnicos, `failed`.
3. **Envío** (`notification_deliveries`, una por dispositivo): reclamadas con `SKIP LOCKED` cuando llega su `not_before`; **se revalida todo otra vez** justo antes de enviar (dispositivo activo, su sesión sigue viva, preferencias, horario, destino disponible, chat aún sin leer); el texto se compone en ese momento.
4. **Proveedor** tras el puerto `PushProvider` (`send`, `receipts`); el resultado se guarda.
5. **Recibos** a los 15 min.

Estados de un envío: `pending` → `processing` → `sent` (el proveedor aceptó el mensaje: ticket de Expo) → `accepted` (recibo `ok`: APNs/FCM lo aceptaron) · `failed` (permanente o reintentos agotados) · `cancelled` (con motivo) · `invalid_token`. **Ni `sent` ni `accepted` significan que la persona lo haya visto**; la app nunca lo afirma. Un envío que quedó en `processing` por una caída vuelve a `pending` a los 5 min: en ese borde la entrega es «al menos una vez» frente al proveedor (riesgo aceptado y documentado).

Reintentos de fallos temporales (429, 5xx, tiempo agotado, red): 30 s, 2 min, 10 min y 1 h; después `failed`. Un push nunca sale pasado su `push_ttl`.

Procesamiento en el propio proceso de la API (bucle cada `NOTIFICATIONS_INTERVAL_SECONDS`, 5 s por defecto), como los bucles de las Fases 5–11. Todo es seguro con varias instancias (`SKIP LOCKED`, `dedupe_key`, cursores bloqueados). Sin Redis, Kafka ni RabbitMQ.

### 5. Preferencias (dominio `domain/preferences.py`, persistidas en PostgreSQL)

- Por categoría: push sí/no e in-app sí/no donde tiene sentido. «Seguridad y cuenta»: in-app **obligatorio** (los correos de seguridad de la identidad siguen saliendo siempre); push desactivable. «Mensajes»: sin entrada en el centro (su canal in-app es la pestaña «Mensajes»).
- Contenido del push: **genérico** (por defecto), detallado o sin push.
- Horario de silencio con hora local y zona IANA del dispositivo (comparación de reloj de pared: el cambio de hora no lo desplaza); pausa de 1, 8 o 24 h.
- Valores iniciales: push activado en todas las categorías porque el volumen ya está acotado por la política (§9); contenido genérico; sin horario de silencio. Se guardan con `expectedVersion` (409 `version_conflict`) y se sincronizan entre dispositivos.
- Sin resumen periódico por correo ni «digest»: la agrupación del centro y los topes cubren la necesidad sin otro canal.

### 6. Correo

Los correos de la identidad (verificación, recuperación, contraseña cambiada, cuenta eliminada) **se quedan en `identity`**: tienen requisitos de entrega y de privacidad propios (sin enumeración de cuentas) y no dependen de preferencias. No se añaden correos de actividad en esta fase.

### 7. Dispositivos y tokens

- Registro solo con la identidad del token de acceso; el dispositivo queda ligado a la **sesión** que lo registró. Un token es único en toda la base (`token_hash` SHA-256): si otra cuenta lo registra (cambio de cuenta en el mismo teléfono), el dispositivo pasa a ella y la anterior deja de recibir ahí; los envíos pendientes de la anterior se cancelan.
- Ciclo de vida: cierre de sesión (la app lo da de baja y, además, el servidor no envía a dispositivos cuya sesión ya no está activa: también tras «cerrar otras sesiones», cambio de contraseña, suspensión o eliminación), reinstalación (token nuevo: registro nuevo; el viejo acaba `invalid` por el proveedor o `stale` a los 60 días), token rotado (`PATCH`), permiso retirado en el sistema (la app informa `denied` al volver a primer plano; además el proveedor acabará devolviendo `DeviceNotRegistered`), eliminación de cuenta (se borran dispositivos, notificaciones, preferencias y trabajos).
- Los tokens nunca salen de la API ni van a logs (solo una huella de 8 hex). Máximo 10 dispositivos activos por cuenta (el menos reciente pasa a `stale`).

### 8. Privacidad del contenido

- En la base solo se guardan códigos, nombres del catálogo (niveles, insignias, recompensas), recuentos, fechas e ids; **nunca** nombres de personas, texto de mensajes, motivos de medidas ni nada de denuncias. Los textos se componen al leer (centro) o al enviar (push).
- Push: en modo genérico, nada sobre nadie («Tienes un mensaje nuevo»). En modo detallado, como mucho el **nombre de pila** en mensajes y conexiones, nunca en recomendaciones. Los avisos de Cupido, logros y recompensas son **siempre neutros** en la pantalla de bloqueo («Hay novedades de tu actividad»), también en modo detallado: sus títulos delatan el rol de Cupido (revisión C-12); el texto completo está en el centro. **El texto de un mensaje nunca sale del servidor por push** (pasaría por Expo, Apple y Google). Seguridad y moderación siempre genéricos en la pantalla de bloqueo.
- Los datos del push (`data`) solo llevan `{v, nid, kind, target, ref}` para navegar; el cliente valida el destino y la pantalla de destino vuelve a autorizar.

### 9. Frecuencia, agrupación y prioridad (`ntf-1`, `domain/policy.py`)

- Crítica: ignora horario de silencio, pausa y topes (nunca la elección de «sin push»).
- Alta (mensajes, matches, avisos): sin tope de número, pero agrupada; chat con 20 s de gracia (si la persona lee la conversación, el push se cancela: así no hay push mientras está dentro ni duplicado con el WebSocket) y 3 min entre pushes de la misma conversación (lo que llega mientras tanto sale como «N mensajes nuevos»).
- Normal y baja: 6 por hora y 20 al día por persona; baja como mucho 2 al día; recomendaciones 2 al día. Lo que no sale por push sigue en el centro.
- Horario de silencio y pausa: el push no crítico se omite (no se acumula para la mañana).
- **«Mi impacto» es un resumen diario** (revisión C-04): el evento se procesa en la primera hora de resumen (18:00 UTC, `impact_digest_hour_utc`) que diste al menos 6 h del match; todos los del día se agrupan en una sola notificación. Un aviso inmediato daría la **cronología** que ADR 0020 §10 excluyó: un Cupido con poca actividad deduciría qué pareja ha conectado. La hora es UTC (no la zona de cada persona) para no cargar sus preferencias en la captura; riesgo residual: con un único voto «¡Flechazo!» en 24 h, la deducción sigue siendo posible, como ya aceptó ADR 0020 para el contador.

### 10. Proveedor push

Expo Push Service (`exp.host/--/api/v2/push/send` y `getReceipts`) porque la app ya es Expo y evita gestionar APNs/FCM a mano; el adaptador usa `httpx` (pasa de dependencia de desarrollo a dependencia de ejecución). `PUSH_PROVIDER=disabled` por defecto: el centro funciona y no se crean envíos; `fake` solo en pruebas; `expo` exige `EXPO_ACCESS_TOKEN` en staging/producción. Pendiente y **no contratado**: cuenta de Expo/EAS con `projectId`, credenciales APNs (cuenta de Apple Developer) y FCM, y una *development build* — Expo Go en Android no admite push remoto desde el SDK 53; en iOS no está confirmado para el SDK 58; en web no hay push. **No se afirma que el push real funcione.**

### 11. Retención

Notificaciones 180 días (seguridad y cuenta 365); eventos procesados y envíos 30 días; dispositivos inválidos o caducados 30 días. La auditoría de seguridad sigue siendo `security_events` (identidad) y la de moderación su cadena: el centro es una copia para la persona, no una auditoría.

### 12. Administración

Solo por CLI (`make notifications-stats/-failures/-retry/-process/-purge`) y una ruta de **agregados** de solo lectura (`GET /api/v1/admin/notifications/stats`, `require_admin` con `stats.read`, 503 en staging/producción sin MFA). Nada lista personas, tokens ni textos. Reintentar reencola eventos o envíos fallidos; nunca reenvía lo ya aceptado.

## Alternativas descartadas

- **Gancho dentro de cada productor** que escriba en un outbox de notificaciones: atómico, pero obliga a tocar todos los módulos y a pasar un hub por todos los contextos; la captura de los outbox existentes da la misma garantía sin acoplar.
- **Redis/colas**: sin necesidad medida (CLAUDE.md).
- **Mensajes en el centro de notificaciones**: duplicaría el contador de la pestaña «Mensajes» y obligaría a sincronizar dos estados de lectura.
- **Contenido del mensaje en el push**: rechazado por privacidad.
- **FCM/APNs directos**: más credenciales y código nativo sin ventaja ahora; el puerto permite cambiarlo.

## Limitaciones conocidas (revisión independiente)

- **Seguridad que revoca sesiones** (cambio o recuperación de contraseña, suspensión): las demás sesiones se revocan antes de enviar, así que el push solo puede llegar al dispositivo de quien hizo el cambio (o a ninguno). El aviso queda en el centro y el correo de la identidad sigue saliendo (C-07). No se envía a sesiones revocadas a propósito.
- **Cerrar sesión sin red**: la baja del dispositivo y el cierre en el servidor fallan; la sesión sigue viva hasta que caduca por inactividad (30 días, ahora también aplicado al envío: C-03) o se cierra desde otro dispositivo, y hasta entonces el teléfono puede recibir push genéricos (C-02).
- **Dispositivo invalidado por el servidor** (`invalid`, `stale`, `signed_out`): la app lo vuelve a registrar al reiniciarse, no antes (C-06a).
- El cursor del chat solo avanza con conversaciones no leídas (coste, no corrección; C-10). Un dato inesperado al preparar un envío aborta su lote, que se reclama a los 5 min (C-11).

## Consecuencias

- Latencia típica de un aviso: un ciclo del bucle (≤ 5 s) más la gracia (5 s; 20 s en chat).
- Con una sola instancia todo vive en el proceso de la API; con varias funciona igual (bloqueos en PostgreSQL).
- La validación real del push exige una *development build* y credenciales que el propietario debe autorizar.
