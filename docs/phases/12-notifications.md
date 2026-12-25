# Fase 12 — Notificaciones y comunicaciones

Estado: ✅🧪 Implementada y probada (automatizado + Chromium emulado) — **pendiente de validación del propietario** (batería N1–N22 en el iPhone); **push real sin probar** (faltan credenciales y *development build*); **no aceptada** · Inicio: 2026-12-24 (encargo del propietario «Cupii — Fase 12: sistema de notificaciones y comunicaciones») · Cierre de la implementación: 2026-12-25 · Commits: `c6ee04a` (commit y push autorizados el 2026-12-25)
Contrato: [12](contracts/12-contract.md) · ADR: [0027](../decisions/0027-notificaciones-y-comunicaciones.md)

## Objetivo

Informar de lo que importa (conexiones, recomendaciones, mensajes, logros, recompensas, seguridad y avisos de la cuenta) con un centro in-app persistente, push en dispositivos compatibles y preferencias por categoría, sin saturar, sin duplicados y sin revelar nada privado de terceros.

## Auditoría inicial (2026-12-24)

- Rama `claude/cupii-fase-1-dev-n21oq8`, árbol limpio, último commit `c4aadf3` (registro del hash de la Fase 11).
- **Fase 11** (`45a5bf4`) y **Fase 10** (`1495890`, `d23556d`): implementadas, probadas (API 2248/0, app 1199/1199, E2E emulado 38/38) y **pendientes de validación del propietario** (W1–W14, G1–G16). El encargo de la Fase 12 se trata como autorización para empezarla, como en fases anteriores; ambas siguen pendientes de validación y así consta.
- **Fase 9**: dada por validada al encargar la 10. **Fase 8**: validada «suficientemente» al autorizar la 9.
- Eventos reales reutilizables (todos escritos en la transacción del hecho de negocio): `connection_events` (`recommendation_created`, `match_created`), estado de `chat_conversations` (no leídos por lado; nunca el texto), `reputation_ledger` (`level_changed`, `badge_granted`, `reward_granted`, `reward_revoked`), ventanas de `reputation_rewards` y ejecuciones del ranking, `security_events` de identidad (`login`, `password_changed`, `password_reset`, `sessions_revoked_others`, `refresh_reuse_detected`), `moderation_actions` y `moderation_appeals`. El docstring de `safety/application/events.py` ya preveía a la Fase 12 como consumidora.
- **No existe** evento de «evaluaciones pendientes» (las asignaciones de Cupido se generan al pedirlas): no se notifica.
- Push: la app es Expo SDK 58 sin `expo-notifications`; no hay `projectId` de EAS ni credenciales de Apple/Google. Documentación de Expo: Expo Go en Android no admite push remoto desde el SDK 53; en iOS no está confirmado para el SDK 58; web no tiene push.
- Correo: la identidad envía verificación, recuperación, contraseña cambiada y cuenta eliminada (Mailpit en local).
- PostgreSQL 16 + PostGIS del contenedor arrancado con `pg_ctlcluster 16 main start` (Docker no está disponible en esta sesión).

## Alcance

**Dentro:** módulo `notifications` (catálogo de 16 tipos, captura idempotente de los outbox existentes, procesamiento, centro in-app, preferencias, dispositivos, push por un puerto con adaptador Expo y proveedor simulado, reintentos, recibos, retención, CLI y estadísticas administrativas agregadas); app: campana, centro, preferencias, permiso contextual, registro del dispositivo y navegación desde push.

**Fuera:** campañas, marketing, newsletter, publicidad, segmentación, IA, chatbots, correos de actividad, resúmenes por correo, «amigos» (citado en el ROADMAP inicial; no pedido en este encargo), Fase 13.

## Bloques de trabajo

| Bloque | Contenido | Responsable | Estado |
|---|---|---|---|
| 12A | Auditoría, diseño, dominio puro (catálogo, textos, política, preferencias, dispositivos) y 47 pruebas, esquemas y rutas, ADR 0027, contrato, `make contracts` | Orquestador | ✅ 🧪 |
| 12B | Backend: `0012_notifications`, fachadas, captura, procesamiento, envío, Expo/simulado, servicio, CLI, pruebas ([informe A](contracts/12-report-A.md)) | Subagente A | ✅ 🧪 |
| 12C | Móvil: campana, centro, preferencias, permisos, registro, navegación desde push ([informe B](contracts/12-report-B.md)) | Subagente B | ✅ 🧪 |
| 12D | Integración, E2E emulado, revisión independiente ([informe C](contracts/12-report-C.md)) y correcciones, documentación | Orquestador + C (solo lectura) | ✅ 🧪 |

## Decisiones (ADR 0027)

Resumen; detalle y justificación en el ADR.

- Módulo nuevo `notifications`, último de la cadena (`… ← reputation ← notifications`); lee a los demás solo por fachadas `*/application/notification_facts.py` y `safety.application.policy`; nadie lo importa. Ningún productor cambia.
- Sin segundo bus de eventos: las filas de los outbox existentes **son** el outbox. Captura con cursor + ventana de solape de 2 min + `dedupe_key` única (`ON CONFLICT DO NOTHING`), y horizonte de 29 días (nunca se captura lo que la purga podría haber olvidado).
- Catálogo `ntf-cat-1` de 16 tipos en 7 categorías; política `ntf-1` (topes, gracia, reintentos, retención). Cambiarlos exige nueva versión.
- Centro in-app persistente (los mensajes no entran: su canal in-app es la pestaña «Mensajes»); «Seguridad y cuenta» obligatorio en el centro.
- Push por el puerto `PushProvider`: adaptador Expo (`httpx`) y proveedor simulado para pruebas; `PUSH_PROVIDER=disabled` por defecto.
- Contenido del push **genérico** por defecto; «detallado» solo añade el nombre de pila en mensajes y conexiones; nunca el texto de un mensaje; Cupido, logros, recompensas, seguridad y moderación siempre neutros en la pantalla de bloqueo.
- «Mi impacto» como resumen diario (18:00 UTC, ≥ 6 h después del match): sin cronología (ADR 0020 §10).
- Dispositivos ligados a la sesión; el servidor no envía si la sesión no está viva (revocada, caducada o inactiva > 30 días). Tokens nunca en respuestas ni logs (solo una huella de 8 hex).
- Correos: los de la identidad siguen en `identity`; sin correos de actividad.

## Qué se ha construido

**Backend (`apps/api/src/cupid_api/modules/notifications/`)**
- `domain/`: `catalog` (tipos, categorías, prioridades, destinos, iconos, especificación de cada tipo, familias de avisos de moderación, mapa de eventos de seguridad), `rendering` (textos del centro y del push), `policy` (`ntf-1`: topes, horario de silencio con zona IANA, decisión de push, reintentos, retención, resumen diario de impacto, horizonte de captura), `preferences`, `devices` (validación y huella del token). Puro.
- `application/`: `capture` (outbox → `notification_events`), `cursors`, `processing` (revalidación en vivo, preferencias, agrupación, creación de la notificación y de los envíos), `dispatch` (envío con revalidación final, recibos, tokens inválidos), `maintenance` (sesiones caídas, dispositivos sin uso, purga), `runner` (bucle en proceso), `service` (API), `preference_store`, `lifecycle` (eliminación de cuenta), `operator` (CLI), `context`, `ports`, `errors`.
- `infrastructure/`: `models`, `expo` (Expo Push Service: lotes de 100, recibos de 1000, 429/5xx temporales, `DeviceNotRegistered` ⇒ `invalid_token`), `fake`.
- Migración **`0012_notifications`**: `notifications`, `notification_events`, `notification_deliveries`, `notification_devices`, `notification_preferences`, `notification_cursors` (cursores al final de cada fuente: no se notifica el pasado).
- Fachadas de solo lectura en `identity`, `connections`, `chat`, `reputation` y `moderation` (solo ids, códigos e instantes; nunca cuerpos de mensajes, motivos ni denuncias).
- Bucle `NOTIFICATIONS_INTERVAL_SECONDS` (5 s; 0 lo desactiva) y CLI `make notifications-{process,stats,failures,retry,purge}`.

**Endpoints (`/api/v1`, OpenAPI y tipos TS generados)**

| Método y ruta | Uso |
|---|---|
| `GET /me/notifications?cursor&limit` | Centro paginado por cursor, con `unreadCount` (tope 99 ⇒ `unreadCapped`) |
| `GET /me/notifications/unread-count` | Contador de la campana |
| `GET /me/notifications/{id}` · `PUT …/{id}/read` | Una notificación propia (404 uniforme) y marcarla leída |
| `PUT /me/notifications/read-all` | Marcar todas hasta `upTo` (lo visto), en lotes acotados |
| `GET`/`PUT /me/notification-preferences` · `PUT …/pause` | Preferencias con `expectedVersion`; pausa de 1, 8 o 24 h |
| `PUT /me/devices` · `GET /me/devices` · `PATCH`/`DELETE /me/devices/{id}` | Registro, lista sin tokens, permiso o token rotado, baja |
| `GET /admin/notifications/stats` | Agregados (rol `stats.read`; 503 en staging/producción sin MFA) |

Ninguna ruta crea notificaciones (405).

**Móvil (`apps/mobile/src/`)**: `domain/notifications.ts` (destinos seguros, etiquetas, insignia), `data/api/apiNotificationsRepository.ts`, `push/` (único punto de contacto con `expo-notifications`; registro con el token solo en memoria; navegación desde push en frío y en caliente; canales de Android = categorías), `features/notifications/` (campana con insignia en la cabecera de las pestañas, centro con estados vacío/error/sin conexión y «Ya no está disponible», preferencias, sección del dispositivo, tarjeta contextual de permiso), rutas `app/notifications/{index,settings}.tsx`. Sin repositorio mock: en la demo no hay campana. Dependencia nueva: `expo-notifications ~58.1.12` (con `npx expo install`; añade `expo-application`, `badgin`, `abort-controller`, `event-target-shim`).

## Revisión independiente (subagente C) y correcciones

| Hallazgo | Gravedad | Resolución |
|---|---|---|
| C-01 Las fuentes por fecha releían la última medida o apelación; tras purgar su evento (30 días) el aviso se recreaba cada mes | Alta (reproducido) | **Corregido**: horizonte de captura de 29 días (`capture_horizon`) para todas las fuentes. Prueba `test_facts_beyond_the_capture_horizon_are_never_captured` |
| C-02 «Cerrar sesión» sin red deja la sesión y el dispositivo vivos | Media | **Documentado** (ADR 0027 §Limitaciones). Atenuado por C-03 |
| C-03 La comprobación de sesión viva ignoraba la caducidad por inactividad (30 días) | Media (reproducido) | **Corregido** en la fachada `identity.application.notification_facts.active_session_ids` (`last_seen_at` dentro de `refresh_idle_days`). Prueba `test_a_session_idle_past_the_limit_stops_receiving` |
| C-04 `cupid.impact` llegaba segundos después del match (cronología, contra ADR 0020 §10) | Media | **Corregido**: resumen diario a las 18:00 UTC, ≥ 6 h después; todos los del día se agrupan. Pruebas de dominio y de captura; E2E lo comprueba |
| C-05 La bandeja del sistema conservaba avisos de la cuenta anterior | Baja | **Corregido**: al cerrar sesión se vacía la bandeja y el número del icono (`clearDelivered`). Prueba en `registration.test.ts` |
| C-06 a) Un dispositivo invalidado no se vuelve a registrar hasta reiniciar; b) carrera al marcar `signed_out` | Baja | b) **Corregido**: la actualización exige la misma sesión leída (envío y mantenimiento). a) Documentado |
| C-07 El push de contraseña cambiada o suspensión casi nunca llega (sesiones revocadas) | Baja | **Documentado**: centro + correo de la identidad |
| C-08 «Marcar todas» usaba `updatedAt` | Baja | **Corregido**: el mayor `createdAt` visto (prueba actualizada) |
| C-09 Tamaños literales en la campana; `components` depende de `features` | Baja | Tamaños **corregidos** (tokens `iconSizes` y `countBadge`). La importación de `ScreenHeader` se **acepta** (documentada en el propio fichero para evitar un ciclo) |
| C-10 El cursor del chat no avanza si todo está leído | Info | Documentado (coste) |
| C-11 Una excepción al preparar un envío aborta el lote | Info | Documentado |
| C-12 En modo detallado, `cupid.impact` delataba el rol de Cupido en la pantalla de bloqueo | Info | **Corregido**: Cupido, logros y recompensas siempre neutros en push. Prueba de dominio |

## Resultados reales (2026-12-25)

**Automatizado (entorno cloud, PostgreSQL 16 + PostGIS reales)**
- `ruff check`, `ruff format --check` (636 ficheros) y `mypy --strict` (621 ficheros): limpios.
- `tests/notifications`: **136 passed (49 de dominio, 87 con PostgreSQL)** (dominio puro + PostgreSQL + adaptador Expo con `httpx.MockTransport` + proveedor simulado). Ningún push real.
- Suite de los módulos afectados (identidad, conexiones, chat, reputación, moderación, seguridad, migraciones, OpenAPI, configuración), informe A: 1425 passed.
- pytest de la API, suite completa: **2380 passed, 0 failed** (1 h 18 min; ejecutada antes de las correcciones de la revisión, que solo tocan `notifications` y la fachada de identidad para notificaciones: esas pruebas se repitieron después, 136/136).
- `make contracts-check`: contratos y tipos TS al día.
- Móvil: ESLint, Prettier, `tsc` limpios; Jest **1273/1273** (107 suites; antes de la fase 1199/102). `npx expo export --platform web` compila.
- `npm audit`: 29 avisos (22 moderados y 7 altos). Los 7 altos (`parse5`, `css-select`, `domutils` vía `jest-expo`/`jsdom` y `react-native-svg`) son avisos nuevos sobre versiones que ya estaban: el lockfile solo añade `expo-notifications` y sus 4 dependencias. Sin corregir (actualizar exige cambiar Expo/Jest; fuera de alcance).

**Emulado (Chromium de escritorio con ventana/UA de iPhone 13; no es Safari ni un iPhone)**
- `infra/e2e/phase12_app_browser.js` contra la API real sobre `cupid_e2e12` recién creada (escenario de conexiones, Lucía pre-acepta): **48/48**. Recomendación y nuevo inicio de sesión capturados; match real por la segunda aceptación ⇒ una sola notificación por persona aunque se procese dos veces; «Mi impacto» no inmediato y programado a las 18:00 UTC sin id del match; sin ids, correos ni nombres de terceros; un mensaje no crea entrada ni guarda su texto; IDOR (leer, marcar, dispositivos) ⇒ 404; ninguna ruta crea notificaciones; cursor inválido, paginación, contador; preferencias (versión, 409, zona inválida, pausa, aislamiento entre cuentas); dispositivos (sin tokens en respuestas, token inválido, cambio de cuenta en el teléfono, baja); 401/403; en la app: campana con insignia, centro, abrir la conexión la marca leída, «Marcar todas», preferencias, «push no disponible en el navegador», interruptor guardado en el servidor; tras un bloqueo, «Ya no está disponible» sin mencionar el bloqueo y sin avisar a nadie; 320×568 con el pie visible; demo sin campana.
- El registro de la API no contiene errores 500, texto de mensajes ni tokens.
- Capturas en `docs/phases/screenshots/12/`.

**Dispositivo físico**: ⏳ pendiente (batería N1–N22 del README). **Push real: no probado** (sin `projectId` de EAS, credenciales APNs/FCM ni *development build*).

## Limitaciones y deuda técnica

- **Push real sin validar**: requiere cuenta de Expo/EAS (`EXPO_PUBLIC_EAS_PROJECT_ID`), credenciales de Apple (APNs) y Google (FCM) y una *development build*. Expo Go en Android no admite push remoto desde el SDK 53; en iOS no está confirmado para el SDK 58; la web no tiene push.
- Una sola instancia probada del bucle (el diseño admite varias: `SKIP LOCKED`, cursores bloqueados).
- Sin benchmark de volumen (captura, procesamiento, envío).
- Hora del resumen de «Mi impacto» en UTC, no en la zona de cada persona.
- Limitaciones aceptadas de la revisión: C-02, C-06a, C-07, C-10, C-11 (ADR 0027 §Limitaciones).
- Recarga completa de `/recommendations` en la web emulada termina en «Perfil» (observado en el E2E; preexistente, no investigado en esta fase).
- Textos de los avisos pendientes de revisión de producto; sin revisión jurídica de la información sobre notificaciones.

## Cómo validar

1. Automatizado: `make check` (requiere `make services`).
2. Emulado: crear `cupid_e2e12` (PostGIS), `alembic upgrade head`, `SYNTHETIC_PASSWORD=… python -m cupid_api.devtools.connections.scenario setup --yes --pre-accept Lucía`, levantar la API con `NOTIFICATIONS_INTERVAL_SECONDS=0 REPUTATION_INTERVAL_SECONDS=0 MATCHMAKING_GENERATION_INTERVAL_SECONDS=0` y `CORS_ORIGINS='["http://localhost:8081"]'`, la web exportada (`EXPO_PUBLIC_API_URL=http://localhost:8000 npx expo export --platform web`, servida en `:8081`) y `SYNTHETIC_PASSWORD=… node infra/e2e/phase12_app_browser.js`.
3. Dispositivo: batería N1–N22 del README.

## Registro

- **2026-12-24 · 12A.** Auditoría; dominio y 47 pruebas en verde (ruff y mypy limpios); esquemas, rutas, ajustes y `make contracts`; ADR 0027 y contrato 12. Subagentes A y B lanzados en paralelo.
- **2026-12-25 · 12B/12C.** Backend (informe A: 132 pruebas de notificaciones; 1425 de los módulos afectados) y móvil (informe B: Jest 1273/1273) integrados; contratos al día (se retira `too_many_devices` del cliente).
- **2026-12-25 · 12D.** Revisión C (12 hallazgos, uno alto): 8 corregidos con prueba, el resto documentado. E2E emulado 48/48 tras ajustar el script (pestaña anterior montada debajo; reintento de socket tras la CLI; «Mi impacto» diferido). Sin commit (no autorizado). No se empieza la Fase 13.
