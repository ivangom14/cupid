# CLAUDE.md — instrucciones permanentes (cupii / repo `cupid`)

Nombre comercial **cupii** (minúsculas, centralizado en `apps/mobile/src/config/brand.json` y `APP_NAME` de la API). Nombre técnico: `cupid`.
**Lee siempre primero [README.md](README.md)**: estado actual, fase, comandos y próxima tarea. Histórico por fases en [docs/phases/](docs/phases/INDEX.md).

## Protocolo de sesión (pensado para trabajar con `/clear` frecuente)
**Mapa documental (sin duplicar):** README = punto de entrada y estado · CLAUDE.md = reglas · `docs/phases/` = histórico detallado por fase · PRODUCT (qué) · ARCHITECTURE (cómo) · PROJECT_TREE (dónde está cada cosa) · ROADMAP (cuándo y criterios) · `decisions/` (por qué) · QUALITY (estrategia y estado de pruebas) · CHANGELOG (resumen por fecha).

1. **Recuperar contexto:** README → CLAUDE.md → [docs/phases/INDEX.md](docs/phases/INDEX.md) → documento de la **fase activa** (y su contrato en `docs/phases/contracts/`). Consultar fases anteriores, ARCHITECTURE, PROJECT_TREE o ADR **solo** si la tarea los toca. `git status`, rama y últimos commits.
2. **Identificar** la última fase completada y la fase **aprobada** por el propietario. Nunca avanzar de fase sin aprobación explícita.
3. **Al empezar una fase:** crear `docs/phases/NN-nombre.md` con la plantilla de INDEX (estado 🛠) y, si hay subagentes, su contrato en `docs/phases/contracts/` (archivos exclusivos por subagente).
4. **Durante el trabajo** (no solo al final): actualizar progresivamente el documento de la fase activa al cerrar cada bloque (estado, archivos, decisiones, resultados reales). Decisión nueva relevante ⇒ ADR. Implementar solo el alcance aprobado → `make check` → corregir → revisar regresiones.
5. **Al cerrar un bloque o la fase:** actualizar README (estado, punto de control, próxima tarea), ROADMAP, PROJECT_TREE (si cambian módulos o funcionalidades), CHANGELOG, QUALITY (estado actual) e INDEX. Registrar resultados **reales** distinguiendo automatizado, emulado y dispositivo físico; dar comandos y pruebas manuales.
6. **Dejar instrucciones para continuar tras `/clear`**: el README indica la próxima tarea concreta y el documento de fase lo pendiente. Indicar si se puede hacer `/clear`.
7. **Esperar validación.** No commit/push/merge sin autorización explícita.

## Arquitectura (detalle en docs/ARCHITECTURE.md)
- Monorepo: `apps/mobile` (Expo + RN + TS estricto + Expo Router + TanStack Query), `apps/api` (FastAPI + Pydantic + SQLAlchemy async/psycopg3 + Alembic), `infra/`, `docs/`.
- Backend: monolito modular. Módulos nuevos en `src/cupid_api/modules/<m>/{domain,application,infrastructure,presentation}`, creados solo cuando tengan funcionalidad. Entre módulos, solo a través de `application`.
- Móvil: `app/` (rutas finas) → `features/` → `data/` (repositorios) → `domain/`. Las pantallas nunca importan `data/mock`.
- PostgreSQL es la fuente de verdad. Sin Redis/colas/K8s/microservicios sin necesidad medida (ADR).

## Convenciones
- API REST versionada `/api/v1`, JSON camelCase (`ApiModel`), errores `application/problem+json`, paginación por cursor.
- Python: Ruff + mypy --strict + pytest. TS: ESLint + Prettier + tsc strict + Jest/RNTL.
- Reglas de negocio en el servidor con restricciones de BD, transacciones e idempotencia; el cliente solo valida por UX.
- Pruebas que dependan de PostgreSQL usan PostgreSQL real (`cupid_test`), nunca SQLite.
- Textos de UI en español. Sistema de diseño: tokens en `apps/mobile/src/design/tokens.ts` y guía en [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md); evitar rosas/corazones típicos.
- UI móvil:
  - sin colores, tamaños ni espaciados literales en pantallas: usar `@/design` y `@/components`, y `AppText` para todo texto;
  - acciones principales en `Screen footer`, visibles a 320×568;
  - «¡Flechazo!» y «Me interesa» nunca son un match.
  - Cupido es binario (`fit` / `no_fit`) y **sin deshacer** (votos definitivos): no se reintroducen dudas, saltos, motivos ni deshacer sin aprobación. «Para ti» sí tiene deshacer.
  - Las imágenes de perfil solo se cargan con `ProfilePhoto` / `PhotoGallery` (respaldo ilustrado, recorte por `focus` sin deformar). El símbolo de Flechazo es siempre `FlechazoMark`.
  - Sin apellidos ni distancias en el modo Cupido.
  - **Sin intenciones sentimentales** (retiradas en la 2E, [ADR 0011](docs/decisions/0011-sin-intenciones-y-preferencias-como-limites.md)): no se reintroducen, ni como filtro invisible, sin aprobación. Edad y distancia de las preferencias son **límites estrictos**; una lista vacía de géneros **no** equivale a «cualquiera» (`anyGender` es explícito y exclusivo).
  - Foco: el anillo solo se pinta con foco de teclado (`useFocusVisible` / `pressFeedback(..., focusVisible)`), nunca al tocar. Estados accesibles con props `aria-*` (`aria-checked/selected/disabled/expanded`), no `accessibilityState` (RNW lo ignora).
  - Web: campos con fuente ≥ 16 px (evita el zoom de Safari) y viewport sin `user-scalable=no` ni `maximum-scale` (el zoom de accesibilidad se conserva).
  - Fotos: se guarda el original + metadatos `crop` normalizados (4:5); nunca recortes horneados ni doble recorte ([ADR 0012](docs/decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md)).
  - `react-native-web` está parcheado con `patch-package` (`apps/mobile/patches/`); no retirar el parche sin comprobar `src/test/touchIdentifiers.test.ts`.
- `apps/mobile/tsconfig.json` lo reescribe Expo CLI (excluido de Prettier); no formatearlo a mano.
- Dependencias nuevas: justificar en el informe/CHANGELOG; versiones fijadas por lockfile (npm, uv).
- Documentación sin duplicar (ver mapa documental arriba).
- Contratos: la fuente de verdad es Python (`apps/api`) → `contracts/*.json` → tipos TS generados en `apps/mobile/src/contracts/` (`make contracts`). Nunca editar a mano los `*.generated.ts` ni duplicar tipos de la API en TS.

## Seguridad y privacidad
- Nunca secretos en Git (`.env` ignorado; solo `.env.example`). Nunca datos personales reales ni en logs.
- Autorización siempre en el servidor. Validar toda entrada. No criptografía propia.
- Datos públicos del perfil separados de preferencias privadas e internos; ubicación exacta nunca expuesta. Clasificación de datos y quién ve qué: [ARCHITECTURE §7](docs/ARCHITECTURE.md).
- **Perfiles y fotos en el servidor (Fase 4, [ADR 0014](docs/decisions/0014-almacenamiento-de-fotos.md), [ADR 0015](docs/decisions/0015-persistencia-de-perfiles-y-sincronizacion.md)):** `/api/v1/me/*` son rutas reales con `require_ready_account`; el sandbox y `X-Dev-User-Id` están retirados y no se reintroducen. En cuentas, la app usa **solo** los repositorios `api` (nunca cae al mock); el mock es solo para la demo.
  - Fecha de nacimiento: única fuente, la cuenta (`account_facts`); `profiles` no la guarda ni la acepta.
  - «Busco pareja», género y preferencias exigen el consentimiento vigente `sensitive_profile_data`, comprobado **bajo el bloqueo de fila** (también en el borrador, que descarta `gender`/`preferences` sin él); retirarlo los borra (texto provisional, revisión jurídica pendiente).
  - Escrituras de perfil y preferencias con `expectedVersion` (409 `version_conflict`); completitud y elegibilidad se calculan, no se guardan.
  - Fotos: ficheros fuera de la BD tras el puerto `ObjectStorage`; solo se sirven por URL firmadas **y** comprobación en BD (foto `ready`, cuenta activa); WebP reencodado sin metadatos (EXIF/GPS fuera); HEIC lo convierte el cliente; límite de 6 bajo `pg_advisory_xact_lock`. Claves de almacenamiento y rutas de fichero nunca salen de la API.
  - Errores 500 sin datos del usuario en logs (`hide_parameters`, `log_unhandled`); cuerpos JSON > 256 KiB ⇒ 413. No relajar estas guardas.
- **Identidad (Fase 3, [ADR 0013](docs/decisions/0013-identidad-integrada-en-el-backend.md)):** la identidad de una petición sale **solo** del token de acceso (`current_account` / `require_ready_account` del módulo `identity`), nunca de ids enviados por el cliente ni de `X-Dev-User-Id`. Nada de criptografía propia: Argon2id (`argon2-cffi`), PyJWT, `secrets`, HMAC/SHA-256 estándar.
  - Tokens y códigos: nunca en logs, URLs, AsyncStorage ni `localStorage`. Nativo: refresh en `expo-secure-store`; web: cookie `HttpOnly; Secure; SameSite=Strict`; acceso solo en memoria.
  - Sin enumeración de cuentas (registro, reenvío y recuperación responden igual). Nunca vincular cuentas por coincidencia de correo.
  - Edad **declarada** ≠ verificada. No reintroducir `ageStatus = verified` sin un procedimiento real aprobado.
  - Guardas de configuración (secreto de tokens, cookie `Secure`, backend de correo) no se relajan para demos: en local se usa HTTPS con `tailscale serve` (`make env TS_HOST=…`, `make tailnet`); todos los servicios escuchan solo en `127.0.0.1` y nunca se usa `tailscale funnel`.
  - Datos locales de la app siempre por ámbito (`cupii.scope.<accountId|demo>.*`, `data/storageScope.ts`); al cambiar de cuenta se vacía la caché de TanStack Query.
  - Textos legales provisionales: marcados como borrador; no redactar textos definitivos sin revisión jurídica.
- **Motor de emparejamiento (Fase 5, [ADR 0016](docs/decisions/0016-motor-de-emparejamiento-hibrido-acotado.md)):** la elegibilidad sigue centralizada en `compute_eligibility`; `matchmaking` solo lee otros módulos por su `application` (`matchmaking_facts`, `account_facts_many`, consultas de fotos) y nadie importa `matchmaking`.
  - Compatibilidad **recíproca y estricta** con un único predicado SQL (`infrastructure/search.py`) equivalente al dominio (`check_pair`, `birth_date_window`); nunca relajar restricciones, nunca todos contra todos, siempre presupuestos y cursor.
  - Toda entrega revalida en vivo; el índice `matchmaking_candidates` es interno (datos sensibles) y se borra con la cuenta y con la retirada del consentimiento. Cambios de perfil/fotos se publican en `core.account_changes` antes del commit.
  - La afinidad es interna (nunca porcentajes en la UI) y no usa fotos, nombres ni características protegidas. Fotos de terceros solo por `/media/assignments/…` ligadas a una asignación abierta.
  - Cuentas sintéticas solo con `devtools/matchmaking` y `devtools/evaluations` (marcadas en `dev_synthetic_accounts`, nunca en staging/producción).
- **Evaluaciones comunitarias (Fase 6, [ADR 0017](docs/decisions/0017-evaluaciones-comunitarias-y-respaldo.md), [ADR 0018](docs/decisions/0018-ciclos-de-evaluacion.md)):** un voto solo se registra sobre una asignación autorizada en vivo (`authorize_assignment`), con identidad del token, y es **inmutable** para el Cupido (sin deshacer encubierto por la API; solo la invalidación autorizada y auditada lo cambia).
  - Idempotencia por `operationId` y unicidad (pareja, Cupido, ciclo) en PostgreSQL; voto, asignación, agregado y actividad en una transacción. Agregados reconstruibles con la misma función de dominio (`replay`); no editar contadores a mano.
  - Umbrales solo en la política versionada (`evaluations/domain/policy.py`); cambiar parámetros exige cambiar la versión. Todos los votos pesan lo mismo; no penalizar votar «No encajan».
  - El Cupido nunca ve votos, contadores, estado ni confianza de una pareja, ni nada de otros Cupidos; los candidatos tampoco. Sin porcentajes de rechazo por persona. La confianza interna nunca se muestra.
  - La app solo incrementa contadores con la confirmación del servidor; la cola de envío es en memoria y por ámbito de cuenta. `preview-skip` está retirado y no se reintroduce.
  - Un Flechazo o una pareja `supported` nunca son un match; la Fase 7 debe revalidar todo antes de proponer.
- **Recomendaciones, decisiones y matches (Fase 7, [ADR 0019](docs/decisions/0019-oportunidades-de-conexion-y-recomendaciones.md), [ADR 0020](docs/decisions/0020-decisiones-matches-y-conexiones.md)):** módulo `connections`. Una oportunidad compartida por (pareja, ciclo) con dos participaciones; el id público es el de la participación. Solo se genera desde un ciclo `supported` revalidado en vivo (`connection_hooks`, `can_connect`).
  - Decisiones privadas «Me interesa»/«Descartar»: ninguna respuesta, orden, caducidad ni cierre revela lo que hizo la otra persona (un descarte no cierra antes la oportunidad). Idempotencia por `operationId` (`connection_operations`).
  - El match nace **solo** en `decisions._create_match`, en la misma transacción que la segunda aceptación, tras `FOR UPDATE` (orden de bloqueo: oportunidad → participaciones → match → pareja) y con `UNIQUE(account_low, account_high)` para siempre. Ninguna herramienta (devtools incluidas) inserta matches directamente.
  - `recommendation_lock` en `matchmaking_pairs` saca la pareja de Cupido y de nuevos ciclos. Deshacer solo en «Para ti» (política versionada en `connections/domain/policy.py`; cambiarla exige nueva versión). Un match terminado no se reabre ni se recrea.
  - Fotos de la otra persona solo por `/media/connections/…` (clave derivada propia y comprobación en BD en cada petición). El acceso al chat pasa por `authorize_match` (vía `connections.application.chat_access`).
  - Eventos en `connection_events` (solo ids). «Mi impacto» solo con agregados; nunca nombres, parejas concretas ni estados. «Enviar mensaje» solo en el detalle de la conexión (nunca en la celebración); avisos solo por el módulo `notifications` (Fase 12).
- **Seguridad y moderación (Fase 8, [ADR 0021](docs/decisions/0021-seguridad-transversal-y-bloqueos.md), [ADR 0022](docs/decisions/0022-moderacion-denuncias-medidas-y-administracion.md), [ADR 0023](docs/decisions/0023-publicacion-y-moderacion-de-fotos-y-perfiles.md)):**
  - Toda autorización entre personas pasa por `safety.application.policy` (`authorize_pairs`, `authorize_cupid_members`, `safety_of_many`, `not_blocked`, `restricted_accounts`): sin caché; vigencia en lectura; bloqueos consultivos de `safety` primero (`lock_interaction`/`lock_scope`). `safety` solo importa `identity`; los módulos registran resolutores y oyentes; `moderation` aplica medidas solo por `safety.application.restrictions`.
  - El cliente nunca envía ids de cuenta de otras personas: bloqueos y denuncias usan manijas (asignación+lado, recomendación, match; foto/perfil vía una de ellas) en vivo o en la ventana de 30 días.
  - Bloqueo ⇒ match `ended` (`safety`) para siempre, oportunidad cerrada, pareja invalidada, asignaciones incompatibles cerradas, fotos revalidadas en cada petición; nadie recibe aviso; desbloquear no restaura nada (enfriamiento de 90 días).
  - Denuncia ≠ infracción: nada sanciona automáticamente; denunciar nunca registra un voto (la salida sin voto de Cupido existe solo dentro de bloquear/denunciar); denunciante seudónimo también para moderadores y nunca visible para el denunciado.
  - Suspensión: quita todas las capacidades y revoca sesiones, pero conserva cuenta, privacidad, eliminación, centro de seguridad, medidas y apelación. Las restricciones se comprueban en rutas (`member(capability)`) **y** en servicios.
  - Roles administrativos separados de los funcionales, **solo por CLI** (`make admin-grant/revoke/list`); `require_admin` consulta la BD en cada petición; alto impacto exige inicio de sesión reciente; sin MFA, la API admin responde 503 en staging/producción. Sin endpoints de concesión, de escritura genérica ni exportaciones masivas.
  - Auditoría solo inserción (trigger) y encadenada con SHA-256; sin PII, tokens ni contenido. No afirmar que sea inmune a un superusuario de la BD.
  - Conflicto de interés: nadie del equipo ve ni actúa sobre casos de los que es sujeto o denunciante, ni resuelve apelaciones de medidas propias. La cola de fotos solo abre y decide fotos pendientes; nunca reinstaura lo retirado por una medida.
  - E2E y herramientas: nunca contraseñas fijas en Git para cuentas con rol (`SYNTHETIC_PASSWORD` o una clave aleatoria por ejecución).
  - Fotos: `PHOTO_PUBLICATION_POLICY` `post_review` solo en desarrollo; `pre_review` obligatorio en staging/producción. Estados `rejected/restricted/removed/needs_review` nunca visibles para terceros. Sin reconocimiento facial, biometría ni estimación de edad.
- **Chat privado (Fase 9, [ADR 0024](docs/decisions/0024-chat-privado-y-tiempo-real.md)):** módulo `chat`; dependencias `identity ← safety ← connections ← chat ← moderation`; el chat solo entra en conexiones por `connections.application.chat_access`.
  - Una conversación por match (id = id del match, FK compuesta); el emisor es un **lado** (`low|high`), nunca un id; la API nunca devuelve ids de cuenta (`sentByMe`). Identidad solo del token.
  - No miembro ⇒ 404 idéntico a id desconocido; miembro sin acceso ⇒ 410 sin motivo. Autorización en vivo en cada operación (HTTP y WebSocket) con `lock_interaction` en las escrituras.
  - Envío idempotente por `clientMessageId` (`UNIQUE(conversation, side, client_message_id)`); `seq` por `UPDATE … RETURNING`; lectura monótona y contadores en la misma transacción. **Persistir antes de notificar** (avisos solo tras el commit).
  - WebSocket `/api/v1/chat/socket`: token **solo** en el primer frame (nunca en la URL), `Origin` contra `cors_origins`, revalidación antes de entregar, límites de la política `chat-1` (`chat/domain/policy.py`; cambiarla exige nueva versión) y `--ws-max-size 65536`. Una instancia (hub en memoria); varias ⇒ `LISTEN/NOTIFY`, no Redis.
  - **Nunca contenido de mensajes en logs, métricas, eventos, auditoría ni analítica.** Texto plano en la UI (sin HTML, Markdown ni enlaces). Denunciar un mensaje guarda **solo ese mensaje** (`message_snapshot`), nunca el historial; denunciar ≠ bloquear.
  - Bloqueo, fin del match, restricción `contact`, suspensión o eliminación ⇒ chat inaccesible al momento para ambos, sin motivos. No se borra nada automáticamente sin una política aprobada (plazo pendiente de revisión jurídica).
  - Sin fotos, audio, vídeo, GIF, ubicación, ficheros, grupos, editar, borrar para ambos, reacciones, búsqueda, «en línea»/«escribiendo» ni push sin aprobación. **No** afirmar cifrado de extremo a extremo ni improvisarlo.
  - App: lectura solo con la pantalla enfocada, en primer plano y el final visible; fusión en vivo solo contigua (si hay hueco, se recupera por HTTP); cola de envío y socket en memoria por ámbito de cuenta.
- **Reputación, niveles, insignias y ranking (Fase 10, [ADR 0025](docs/decisions/0025-reputacion-niveles-insignias-y-ranking.md)):** módulo `reputation`, último de la cadena; lee a los demás solo por sus fachadas `application/reputation_facts.py` y `safety.application.policy`; nadie importa `reputation`.
  - Todo se calcula en el servidor desde los datos de origen (función pura y reprocesable). **Sin puntos por acción**: votar, Flechazos o mensajes no suman por sí mismos; `no_fit` nunca penaliza. Coeficientes y umbrales solo en `reputation/domain/policy.py` (`rep-1`) y condiciones de insignias solo en `domain/badges.py` (`badges-1`); cambiarlos exige nueva versión.
  - La puntuación interna nunca sale de la API; requisitos de conversaciones y feedback solo como cumplido/pendiente (umbral ≥ 3). La conversación recíproca es un booleano: nunca se lee `body` ni se cuentan mensajes. El estado posterior del match no cambia el valor de un acierto (revelaría un bloqueo).
  - Niveles con histéresis (descenso tras 14 días sin sostener el nivel; nunca por inactividad). Insignias una sola vez, históricas, revocables solo de forma trazable; una revocada no se reconcede automáticamente.
  - Ranking **voluntario** (opt-in, handle aleatorio rotado al entrar; nunca ids de cuenta ni fotos), con elegibilidad estricta, bandas y posiciones compartidas, mínimo de participantes; sin rankings por ciudad, género o edad sin aprobación.
  - Antiabuso: neutralizar `close_contact`, `reciprocal_credit` y `person_concentration`; anomalías ⇒ revisión humana, nunca sanción automática. `evaluate` denegado ⇒ reputación congelada (también en el bucle asíncrono).
  - Feedback «¿Te pareció una buena recomendación?»: privado, uno por (match, lado), solo suma, separado de denuncias.
  - Ledger `reputation_ledger` solo inserción, sin PII ni puntuación exacta.
- **Recompensas y visibilidad (Fase 11, [ADR 0026](docs/decisions/0026-recompensas-y-visibilidad-de-cupidos.md)):** dentro de `reputation` (catálogo `rewards-2` en `domain/rewards.py`, solo nombres sobre `rewards-1` —ADR 0031—, política `rwd-1` en `domain/spotlight.py`; cambiarlos exige nueva versión).
  - Condiciones solo sobre nivel e insignias de la Fase 10; sin segunda puntuación ni actividad bruta. Concesión solo en `recompute_cupid` (mismo bloqueo y transacción), única por `(cupid, recompensa, ocurrencia)`; congelado ⇒ nada; revocada ⇒ nunca se reconcede; 90 días sin concesiones tras fraude.
  - Permanentes no se pierden por bajar de nivel; condicionadas `inactive`; temporales en UTC, sin pausar ni acumular; caducidad en segundo plano y estado calculado en lectura. Al usuario solo un motivo general de revocación.
  - La visibilidad **nunca** toca motor, Cupido, «Para ti», preferencias ni el orden del ranking: solo «Descubrir Cupidos» (rol Cupido), voluntario (`spotlight_opt_in`), por turnos con topes, filtro en vivo de bloqueos y restricciones; sin fotos ni cifras. No registrar quién vio a quién.
  - Sin monedas, créditos, compras, transferencias ni regalos. Operaciones administrativas solo por CLI (`make rewards-revoke`, `rewards-stats`, `spotlight-rebuild`).
- **Notificaciones (Fase 12, [ADR 0027](docs/decisions/0027-notificaciones-y-comunicaciones.md)):** módulo `notifications`, último de la cadena; lee a los demás solo por `*/application/notification_facts.py` y `safety.application.policy`; nadie lo importa y ningún productor sabe que existe.
  - Solo hechos reales: se capturan de los outbox existentes (cursor + solape + `dedupe_key` única + horizonte `capture_horizon` < retención de eventos). No inventar eventos (p. ej. «evaluaciones pendientes» no existe). Ninguna ruta ni cliente crea notificaciones.
  - Catálogo `ntf-cat-1` (`domain/catalog.py`) y política `ntf-1` (`domain/policy.py`); cambiarlos exige nueva versión. Nunca se notifica un bloqueo, descarte, voto, denuncia, caso, fin de match, caducidad de recomendación ni `no_violation`. «Mi impacto» solo como resumen diario (sin cronología, ADR 0020 §10).
  - En la BD solo ids, códigos, nombres del catálogo, recuentos y fechas; textos compuestos al leer o enviar. **Nunca** el texto de un mensaje en push, ni nombres en recomendaciones; push genérico por defecto; «detallado» solo añade el nombre de pila en mensajes y conexiones; Cupido, logros, recompensas, seguridad y moderación siempre neutros en la pantalla de bloqueo. Nada de contraseñas, códigos, tokens, motivos ni denuncias.
  - Revalidación en vivo al procesar **y** justo antes de enviar (cuenta, sesión viva —no revocada, no caducada ni inactiva—, preferencias, destino disponible). Dispositivos ligados a la sesión; tokens solo como `token_hash` y huella de 8 hex: nunca en respuestas, logs ni almacenamiento de la app (solo el id del dispositivo).
  - Estados de envío `pending/processing/sent/accepted/failed/cancelled/invalid_token`: **nunca** afirmar que el usuario lo recibió o vio. `PUSH_PROVIDER=disabled` por defecto, `fake` solo en `test`, `expo` exige `EXPO_ACCESS_TOKEN` en staging/producción; sin push reales en pruebas. No afirmar que el push funciona en un teléfono sin probarlo (requiere EAS, APNs/FCM y *development build*, no contratados).
  - Permiso del sistema solo tras explicar el beneficio (tarjeta contextual o preferencias), nunca al abrir la app. El cliente valida el destino (lista cerrada) y la pantalla vuelve a autorizar. Correos de la identidad separados; sin correos de actividad, campañas ni marketing.
- **Endurecimiento para la beta (Fase 13, [ADR 0028](docs/decisions/0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md)):**
  - `APP_ENV` es obligatorio y sin valor por defecto; el secreto integrado solo vale en `test`. No reintroducir respaldos a desarrollo ni desactivar en staging/producción la puerta de MFA (`ADMIN_MFA_ENFORCED_ENVS`) o los límites de tasa; producción no sirve `/admin/` ni `openapi.json`.
  - Guarda contra la evasión de suspensiones (`safety/application/evasion.py`): al eliminar una cuenta con **suspensión en vigor** se guarda solo un HMAC-SHA-256 versionado (`EVASION_HMAC_KEYS`, independiente de los demás secretos) del correo normalizado y de `proveedor:sujeto`, ligado a la restricción (FK a `account_restrictions`, nunca a la cuenta). Bloquea el registro solo mientras la suspensión esté en vigor; revocar la libera; plazo **provisional** de 180 días tras el fin, **pendiente de revisión jurídica**. Nunca el correo ni el HMAC en logs; respuesta de alta idéntica; sin guardas para cuentas sin suspensión ni por bloqueos ordinarios. Rotación: añadir versiones, nunca reutilizar un nombre con otro secreto (la API no arranca si falta una versión necesaria).
  - Códigos de un solo uso: presupuesto de fallos por (cuenta, finalidad, origen) más respaldo por cuenta; no volver a un tope solo por cuenta (permitía bloquear al titular).
  - PostgreSQL con `statement_timeout`/`lock_timeout`/`idle_in_transaction_session_timeout` por conexión; quien necesite más usa `SET LOCAL`. Bucles de fondo: solo el tipo de excepción en logs y latido en `core/jobs.py` (visible en `/health/ready`).
  - Las pruebas solo se ejecutan contra BD cuyo nombre contenga `test` (guarda en `tests/conftest.py`).
- **Perfil simplificado y frases de Cupido (S1, [ADR 0029](docs/decisions/0029-perfil-simplificado-sin-preguntas.md), [ADR 0030](docs/decisions/0030-frases-de-cupido-generadas-por-llm.md)):**
  - «Sobre ti» = `bio`, `occupation` e `interests` (catálogo plano `interests-2` de 10 ids estables en `profiles/domain/catalog.py`, **máx. 5**, sin categorías). Preguntas, estilo de vida y rasgos están **eliminados**: no se reintroducen (ni ocultos) sin aprobación. Los textos visibles nunca son ids.
  - Afinidad `aff-2` (intereses + proximidad) solo prioriza; los intereses nunca filtran ni pesan más que preferencias y elegibilidad. Ciclos `cyc-2`.
  - Frases: el cliente **nunca** llama al proveedor; solo el backend por el puerto `core/llm`. Generación **desactivada por defecto** (`LLM_ENABLED=false`, `LLM_PROVIDER=disabled`); `fake` solo en `test`; nada de llamadas reales de pago en desarrollo ni pruebas sin autorización expresa. La clave solo en el entorno.
  - Una frase por pareja canónica (`matchmaking_pair_quips`), reclamo atómico con `claim_token`, llamada fuera de transacciones; regeneración solo si cambian nombre, bio, ocupación o intereses. Cambiar el prompt o las reglas de la frase exige nueva versión de la política (hoy `quip-3`: el prompt pide ≤ 200 caracteres; se limpia la forma y se rechaza el contenido). Las salidas rechazadas solo se guardan en la BD (`rejected_output`, ≤ 1000, con `QUIP_STORE_REJECTED`, por defecto solo en desarrollo), nunca en logs ni en la API.
  - Contexto enviado: solo **nombre de pila** (desde `quip-3`, decisión del propietario), bio (sin contactos), ocupación e intereses; el prompt prohíbe deducir el género del nombre y usar palabras con género. **Nunca** apellidos, edad, ciudad, ubicación, género, preferencias, fotos, ids, votos, mensajes, denuncias ni moderación; nunca el contexto ni el texto en logs. Un fallo del proveedor nunca bloquea la evaluación: respaldo local determinista.
  - La frase es entretenimiento: nunca una puntuación, porcentaje ni recomendación; el Cupido decide.
- No usar contenido de chats para puntuar. No exponer rechazos individuales ni rankings de atractivo.
- Datos simulados solo en desarrollo y siempre etiquetados; prohibidos en producción.
- Perfiles de demo: el catálogo ficticio está en `data/mock/catalog` y las fotos en `assets/demo-photos` (manifiesto + `npm run demo-photos:sync`). Nunca se usan fotos de personas reales; reglas en [docs/DEMO_CATALOG.md](docs/DEMO_CATALOG.md).
- No contratar servicios de pago, ni desplegar públicamente, ni acciones destructivas sin autorización.

## Subagentes (Sonnet)
- El orquestador define contratos y asigna **archivos exclusivos** por subagente; integra y valida al final.
- Reparto típico: móvil (`apps/mobile/**`), backend/infra (`apps/api/**`, `docker-compose.yml`, `infra/**`), calidad (pruebas, CI `.github/**`, revisión).
- Paralelizar solo tareas independientes. Pedir resúmenes concisos: archivos tocados, resultados reales de pruebas.
- No afirmar que algo está probado si no se ha ejecutado.
