# Árbol funcional y técnico de cupii

> Dónde está cada cosa, para qué sirve y en qué fase apareció. Actualizar cuando se añadan módulos o funcionalidades. El *cómo* detallado está en [ARCHITECTURE](ARCHITECTURE.md); el *porqué*, en los [ADR](decisions/README.md).
> Leyenda: ✅ existe · 🟡 parcial (demo/local o solo contrato) · 🔜 futuro (sin código). Fase entre corchetes.

## 1. Mapa funcional

```
cupii
├── Identidad y acceso ............ ✅ [3]  REAL (PostgreSQL): registro, verificación por código, login, sesiones con refresh rotatorio, recuperación, edad declarada, consentimientos, cuenta y seguridad, eliminación
│     ├── Apple / Google .......... 🟡 [3]  verificación de ID tokens en el servidor (probada con JWKS de prueba); Apple en la app tras `EXPO_PUBLIC_APPLE_SIGN_IN`; Google en la app 🔜 (development build)
│     ├── Edad .................... ✅ [3→15] declarada 18+ en servidor, inmutable, bloqueo tras intento de menor, corrección auditada por CLI; verificación real 🔜
│     └── Privacidad .............. ✅ [15] historial de consentimientos, exportación de datos, eliminación en la app y en la web (/cuenta/eliminar/)
├── Modo demostración ............. ❌ [3→14] retirado en la Fase 14: la app arranca siempre en el acceso real
├── Cuentas de prueba controladas  ✅ [14] `*full@example.com`: marca `is_test_account` + `CHECK`, solo por CLI, sin correos, cohorte aislada, nunca en producción ([TEST_ACCOUNTS](TEST_ACCOUNTS.md))
├── Correo transaccional .......... ✅ [3→14] SMTP STARTTLS/TLS, plantillas HTML de marca, reintentos sin duplicados, supresión de cuentas de prueba; sin proveedor contratado ([AUTH_PROVIDERS](AUTH_PROVIDERS.md))
├── Google / Apple ................ 🟡 [3→14] API OIDC lista; app: Google (web y *development build*) y Apple (iOS); inactivos sin credenciales
├── Perfiles ....................... ✅ [2→4] asistente, edición, vista previa; en cuentas, en PostgreSQL (`/me/*` reales, `expectedVersion`, borrador del asistente, elegibilidad) [4]
│     ├── Ciudad ................... ✅ [4]  catálogo de 8.132 municipios (GeoNames ES, INE), sin GPS
│     └── Consentimiento sensible .. ✅ [4]  `sensitive_profile_data` para «Busco pareja», género y preferencias; su retirada los borra
├── Preferencias ................... ✅ [2→4] géneros / «cualquier género», edad 18–99, distancia 5–300 km, todo límite estricto; sin intenciones [2E]; privadas, en servidor con versión propia [4]
├── Roles de usuario ............... ✅ [1→4] Cupido / Busco pareja independientes; en cuentas, `PUT /me/roles` en el servidor [4]
├── Fotografías .................... ✅ [1C→4] galería y recorte [1C]; gestor y editor de encuadre 4:5 [2→2E]; subida real con progreso, WebP sin metadatos, máx. 6, URL firmadas, mantenimiento y copias [4]; S3 🔜
├── Generación de parejas .......... ✅ [5]  REAL: índice de candidatos visibles, compatibilidad recíproca estricta (género, edad, distancia), búsqueda acotada PostGIS, cubos afinidad/exploración/exposición, invalidación dirigida
├── Asignación a Cupidos ........... ✅ [5]  reservas temporales (actual + precarga), sin duplicados ni autoevaluación, topes por pareja/persona, exposición por periodo (+ «evaluada» [6]), fotos solo por URL ligadas a una asignación abierta; selección por recogida abierta, ciclo y prioridad como desempate [6]; `preview-skip` retirado [6]
├── Datos sintéticos y simulación .. 🟡 [5→6] solo desarrollo/pruebas: generador de cuentas (`dev_synthetic_accounts`), escenarios de aceptación, simuladores, benchmarks; votos sintéticos y limpieza selectiva [6]
├── Evaluaciones de Cupidos ........ ✅ [6]  REAL: voto binario definitivo sobre una asignación autorizada, idempotente (`operationId`), transaccional, sin autoevaluación (restricciones de BD); cola de envío con reintentos en la app
│     ├── Respaldo comunitario ..... ✅ [6]  agregados por pareja y ciclo, regla híbrida (mínimos + Wilson), estados, política versionada y auditada, reconciliación; interfaz para la Fase 7 sin ruta HTTP
│     ├── Ciclos de evaluación ..... ✅ [6]  reevaluación solo por cambios materiales (huellas con hashes), intervalo mínimo y máximo de ciclos
│     ├── Mi actividad (Cupido) .... ✅ [6]  contadores del servidor (total, hoy, 7/30 días, 14 días)
│     └── Antiabuso ................ 🟡 [6]  límites por minuto (memoria) y diario (BD), señales sin bloqueo, invalidación auditada; reputación 🔜
├── Recomendaciones («Para ti») .... ✅ [7]  reales (la versión simulada de la demo se retiró en la Fase 14)
├── Matches ........................ ✅ [7]  aceptación mutua real, «Mis conexiones», finalizar
├── Chat ........................... ✅ [9]  REAL: una conversación por match accesible, mensajes de texto persistentes (`seq`, idempotencia), lectura y no leídos, WebSocket con revalidación (una instancia), denuncia de conversación o mensaje, bloqueo
├── Ranking y niveles .............. 🔜 [9–10]
├── Recompensas .................... 🔜 [10]
├── Notificaciones ................. 🔜 [11]
└── Seguridad y moderación ......... ✅ [8]  bloqueo (sin aviso ni elusión), denuncias, centro de seguridad, restricciones y suspensión, medidas, apelaciones, panel /admin/ (roles solo por CLI), auditoría encadenada; moderación de fotos (pre_review en producción); MFA administrativa 🔜
```

## 2. Árbol de directorios relevante

```
cupid/
├── README.md · CLAUDE.md · Makefile (`make help`)            punto de entrada, reglas, comandos
├── contracts/                                              [2] contratos generados desde Python (no editar a mano salvo validation-cases)
│   ├── openapi.json            OpenAPI completo (/auth, /account, /me/*, /catalog, /media, /cupid/* [5])
│   ├── profile-catalog.json    vocabulario con ids estables + límites
│   └── validation-cases.json   casos compartidos pytest/Jest
├── apps/api/                                               FastAPI (monolito modular)
│   ├── src/cupid_api/
│   │   ├── main.py             create_app (factory) ← punto de entrada (uvicorn cupid_api.main:app)
│   │   ├── core/               [1] config (entornos, guardas, ajustes de medios [4]), db (`hide_parameters` [4]), errores RFC 9457, logs, middleware (request id, cabeceras, límite de cuerpo 413 [4]), account_changes.py (hub de cambios de cuenta entre módulos [5])
│   │   │   (Fase 13)           [13] config: `APP_ENV` obligatorio, claves de evasión, timeouts de BD · db: `statement/lock/idle_in_transaction` + `set_local_timeouts` · jobs.py: latidos de bucles (en `/health/ready`) y bucles de un solo ejecutor
│   │   │   └── llm/            [S1] puerto `TextGenerator` + adaptadores `disabled`, `fake` (solo test) y `anthropic` (SDK oficial), factoría desde `LLM_*` — ADR 0030
│   │   ├── api/v1/router.py    build_api_router(settings): health + catálogo + /me/* + fotos + /media [4] + /cupid/* y /media/assignments [5]
│   │   ├── health/             [1] liveness / readiness
│   │   ├── contracts.py        [2] export/check de contracts/*.json
│   │   ├── modules/identity/   [3] identidad REAL (PostgreSQL) — ADR 0013
│   │   │   ├── domain/         vocabulary (enums, códigos de error), email, passwords (+ common_passwords.txt), age, documents, requirements
│   │   │   ├── application/    service (casos de uso transaccionales), ports, dependencies (`current_account`, `require_ready_account`), rate_policy, views
│   │   │   ├── infrastructure/ models + repository (SQLAlchemy), hasher Argon2id, tokens JWT, oidc (JWKS), email_senders (smtp/memory/console) + plantillas, rate_limiter (memoria), breached (HIBP, apagado)
│   │   │   ├── presentation/   schemas (contrato), routers (/auth, /account, /legal), cookies + CSRF, errors, mapping
│   │   │   └── bootstrap.py · maintenance.py · cli.py (disable | enable | purge)
│   │   │   (application/ también publica facts.py `account_facts` y lifecycle.py oyentes de cuenta [4])
│   │   ├── modules/profiles/   [2→4] perfiles en PostgreSQL — ADR 0015
│   │   │   ├── domain/         catalog.py (enums, ids, límites; intereses planos `interests-2` [S1]), models.py, rules.py (validación, completitud, elegibilidad, proyecciones), localities.py, errors.py
│   │   │   ├── application/    service.py (ProfileService transaccional, borrador, consentimiento bajo bloqueo), ports.py (PhotoDirectory), lifecycle.py (oyente de cuenta)
│   │   │   ├── infrastructure/ models.py (+ tipo Geography), repository.py, localities_loader.py, data/localities_es.csv (+ README, CC BY 4.0)
│   │   │   ├── presentation/   schemas.py (contratos), mapping.py, routers.py (/me/profile, roles, preferences, onboarding-draft, /catalog/localities), errors.py
│   │   │   └── bootstrap.py · cli.py (localities-sync)
│   │   ├── modules/matchmaking/ [5] motor de emparejamiento — ADR 0016, contrato 05
│   │   │   ├── domain/         puro: model (tipos), config (EngineConfig versionada + JSON opcional), compatibility (recíproca, ventanas de nacimiento), affinity (aff-2 [S1]), selection (cubos, rank_for_cupid), exposure (periodos), sparks (chispas de conexiones), quips + quip_fallbacks (frases de Cupido, política quip-1, respaldo local) [S1]
│   │   │   ├── application/    sync (índice + invalidación dirigida, oyente del hub y de identity), generation (run_generation acotado), assignment (reservas, topes, authorize_assignment para la Fase 6), serving (vista para el Cupido), media (firma ligada a la asignación), pairs, queries (stats), quips (reclamo, generación, reutilización y respaldo) [S1], context, errors
│   │   │   ├── infrastructure/ models.py (5 tablas), quip_models.py (matchmaking_pair_quips) [S1], search.py (predicado recíproco único + búsqueda acotada)
│   │   │   ├── application/    + evaluation_hooks.py [6] (única vía de escritura de evaluations sobre parejas y asignaciones) · connection_hooks.py [7] (validación en vivo de parejas y `recommendation_lock` para connections)
│   │   │   ├── presentation/   schemas.py, routers.py (/cupid/assignments…, /cupid/assignments/{id}/quip [S1], /media/assignments/…), mapping.py, errors.py
│   │   │   └── bootstrap.py (bucle de generación y expiración) · cli.py (generate | stats | reconcile | expire)
│   │   ├── modules/evaluations/ [6] evaluaciones comunitarias y respaldo — ADR 0017/0018, contrato 06
│   │   │   ├── domain/         puro: model (tipos), policy (política versionada y presets), support (Wilson, decide, apply_vote ≡ replay, prioridad), cycles (huellas con hashes, cambio material, nuevo ciclo)
│   │   │   ├── application/    record (voto idempotente y transaccional), aggregates, cycles, activity, support_queries (Fase 7), lifecycle, reconcile, invalidation, policy (registro auditado), queries (stats y señales), context, errors
│   │   │   ├── infrastructure/ models.py (evaluations, ciclos, actividad diaria, políticas, señales, auditoría)
│   │   │   ├── presentation/   schemas.py, routers.py (/cupid/assignments/{id}/evaluation, /cupid/evaluations…, /cupid/activity)
│   │   │   └── bootstrap.py (oyentes y barrido de ciclos) · cli.py (stats | reconcile | cycles | invalidate | policy)
│   │   ├── modules/connections/ [7] recomendaciones, decisiones, matches y conexiones — ADR 0019/0020, contrato 07
│   │   │   ├── domain/         puro: policy (política versionada `rec-1`/`attr-1` y presets), rules (estados, decide, deshacer, cierre, caducidad, prioridad)
│   │   │   ├── application/    generation (generación híbrida acotada, distribución bilateral), feed («Para ti» + generación perezosa), decisions (decidir, deshacer; ÚNICO punto que crea matches), operations (idempotencia), matches (lista, detalle, finalizar, celebración), authorization (`authorize_match` para la Fase 9), safety (`can_connect`), revalidation, expiry, lifecycle (eliminación, desactivación, consentimiento), impact («Mi impacto», agregados), media (firma propia), serving, events (outbox), stats, reconcile, context, errors, views
│   │   │   ├── infrastructure/ models.py (oportunidades, participaciones, matches, evidencias, operaciones, eventos)
│   │   │   ├── presentation/   schemas.py, routers.py (/recommendations…, /matches…, /cupid/impact, /media/connections/…), errors.py, mapping.py
│   │   │   └── bootstrap.py (bucle de generación y caducidad, oyente de ciclo de vida) · cli.py (generate | expire | stats | reconcile | purge)
│   │   ├── devtools/connections/ [7] SOLO desarrollo: simulate (distribución, caducidad, decisiones), scenario / seed / clean / bench (siempre por las reglas reales; nunca inserta matches)
│   │   ├── devtools/matchmaking/ [5] SOLO desarrollo: population (población sintética), simulate (estrategias A/B/C), seed / clean / scenario / bench (BD de pruebas)
│   │   ├── devtools/evaluations/ [6] SOLO desarrollo: simulate (reglas de respaldo), seed / clean / scenario / bench
│   │   │   (profiles/application/matchmaking_facts.py es la interfaz de profiles para el motor [5]; identity `account_facts_many` y photos `ready_photo_refs_many` / `read_ready_variant` [5])
│   │   ├── modules/safety/     [8] seguridad transversal — ADR 0021, contrato 08
│   │   │   ├── (Fase 13)       [13] application/evasion.py: guarda contra la evasión de suspensiones (HMAC versionado ligado a la restricción, purga, comprobación de claves) — ADR 0028
│   │   │   ├── domain/         vocabulary (capacidades, restricciones, objetivos, contextos), policy (reglas puras: DENIES, REQUIRES, enfriamiento 90 días), errors, content (normas, consejos y ayuda; borrador)
│   │   │   ├── application/    policy.py (POLÍTICA CENTRAL: authorize_pairs, authorize_cupid_members, safety_of_many, fragmentos SQL not_blocked/restricted_accounts; sin caché) · locks.py (consultivos) · blocks.py · restrictions.py (aplicar/revocar/conciliar; suspensión revoca sesiones) · targets.py + ports.py (manijas, resolutores y oyentes registrados por otros módulos) · events.py (outbox `safety_events`) · stats.py
│   │   │   ├── presentation/   /safety/blocks, /safety/status, /safety/center · dependencies.member(capability) (403 account_suspended / capability_restricted)
│   │   │   └── cli.py          safety stats | reconcile
│   │   ├── modules/moderation/ [8] denuncias, casos, evidencias, medidas, apelaciones, permisos y auditoría — ADR 0022/0023
│   │   │   ├── domain/         categories (catálogo, prioridad, familia), cases (máquina de estados), actions (medidas → restricciones, permisos), permissions (roles), abuse (señales)
│   │   │   ├── application/    reports, cases, evidence, actions, appeals, grants, audit (SHA-256 encadenado), accounts, stats, retention, lifecycle (eliminación de cuenta)
│   │   │   ├── presentation/   usuario: /reports, /reports/categories, /me/measures[/{id}/appeal] · admin: /admin/* (require_admin por petición, reautenticación, guarda MFA) · panel.py (monta apps/admin en /admin/)
│   │   │   └── cli.py          grant | revoke | list | stats | reconcile | purge | audit-verify (concesión de roles SOLO aquí)
│   │   ├── modules/chat/       [9] chat privado entre matches — ADR 0024, contrato 09
│   │   │   ├── domain/         text.py (normalización, vista previa), policy.py (`chat-1`: límites y tiempos), reading.py (lectura monótona)
│   │   │   ├── application/    authorization (en vivo por `chat_access`), conversations (lista, materialización, resumen), messages (historial por `seq`, envío idempotente), reading, limits, notify/ports (`ChatNotifier`), safety_hooks (resolutores conversation/message), moderation (evidencia de un mensaje), lifecycle (eliminación de cuenta), reconcile
│   │   │   ├── infrastructure/ models.py (`chat_conversations`, `chat_messages`)
│   │   │   ├── presentation/   /conversations…, schemas, mapping, errors
│   │   │   └── realtime/       WebSocket /chat/socket: hub en memoria, protocolo y frames, revalidación, outbox, señales
│   │   ├── modules/reputation/ [10] reputación, niveles, insignias y ranking de Cupidos — ADR 0025, contrato 10 (último módulo; nadie lo importa) · [11] recompensas y «Descubrir Cupidos» — ADR 0026, contrato 11: domain/rewards.py (`rewards-1`), domain/spotlight.py (`rwd-1`), application/rewards.py, spotlight.py, rewards_service.py
│   │   │   ├── domain/         vocabulary, policy.py (`rep-1`: coeficientes y umbrales), scoring (hechos → resultado → estadísticas + reglas antiabuso), levels (histéresis), badges.py (catálogo `badges-1`), ranking (elegibilidad, bandas, posiciones), messages
│   │   │   ├── application/    service (casos de uso de las rutas), recompute (recálculo idempotente por Cupid), processing (captura con cursores, cola, barrido), ranking (ejecuciones materializadas), lifecycle (eliminación de cuenta), operator (CLI: reproceso, anomalías, revocación, estadísticas, purga), store, context, errors
│   │   │   ├── infrastructure/ models.py (`cupid_reputation`, `reputation_badges`, `reputation_feedback`, `reputation_anomalies`, `reputation_dirty`, `reputation_cursors`, `reputation_snapshots`, `reputation_ledger`, `reputation_ranking_runs`, `reputation_ranking_entries`; [11] `reputation_rewards`, `reputation_spotlight_runs`, `reputation_spotlight_entries`)
│   │   │   ├── presentation/   /cupid/reputation…, /cupid/badges, /cupid/ranking…, /matches/{id}/recommendation-feedback; [11] /cupid/rewards…, /cupid/spotlight-participation, /cupid/discover, /cupid/public/{handle}; schemas, errors
│   │   │   └── bootstrap.py (bucle `REPUTATION_INTERVAL_SECONDS`, oyente de identidad) · cli.py (`make reputation-*`)
│   │   │   Fachadas de lectura [10]: connections/chat/evaluations/profiles `application/reputation_facts.py`
│   │   ├── modules/notifications/ [12] notificaciones — ADR 0027, contrato 12 (último módulo; nadie lo importa)
│   │   │   ├── domain/         catalog.py (`ntf-cat-1`: 16 tipos, categorías, prioridades, destinos), rendering.py (textos del centro y del push), policy.py (`ntf-1`: topes, silencio, reintentos, retención, resumen de impacto, horizonte), preferences.py, devices.py
│   │   │   ├── application/    capture (outbox → eventos), cursors, processing, dispatch (envío y recibos), maintenance, runner, service, preference_store, lifecycle, operator, ports (`PushProvider`), context, errors
│   │   │   ├── infrastructure/ models.py (`notifications`, `notification_events`, `notification_deliveries`, `notification_devices`, `notification_preferences`, `notification_cursors`), expo.py (Expo Push Service con httpx), fake.py (pruebas)
│   │   │   ├── presentation/   /me/notifications…, /me/notification-preferences…, /me/devices…, /admin/notifications/stats; schemas, errors
│   │   │   └── bootstrap.py (bucle `NOTIFICATIONS_INTERVAL_SECONDS`, proveedor según `PUSH_PROVIDER`) · cli.py (`make notifications-*`)
│   │   │   Fachadas de lectura [12]: identity/connections/chat/reputation/moderation `application/notification_facts.py`
│   │   ├── modules/privacy/      [15] exportación de datos (acceso/portabilidad) — ADR 0036 (último módulo; nadie lo importa): POST /account/data-export
│   │   │   Fachadas de lectura [15]: los 11 módulos `application/privacy_facts.py` (solo datos del solicitante)
│   │   │   Fase 15 en otros módulos: moderation `application/{mfa,withholding}.py`, `domain/{mfa,justification,service_levels}.py` (TOTP, retención CSAE, `sla-1`); identity `application/{web_deletion,age_support,history}.py` (eliminación web y recibos, corrección de fecha por CLI, historial de consentimientos); safety `application/moderation_facts.py`; core `content_scan/` (puerto de escaneo) y `public_pages.py` (monta apps/public-web)
│   │   ├── devtools/moderation/ [8] SOLO desarrollo: seed / scenario / clean (solo sintéticos) / bench
│   │   ├── devtools/people.py  [9] SOLO desarrollo: personas de prueba (maria1@…) para las cuentas del propietario (`make personas`) y borrado de datasets (`escenario-purge`)
│   │   ├── devtools/showcase.py  SOLO desarrollo: las 10 cuentas de prueba `*full@example.com` con actividad real (`make cuentas-prueba`, [TEST_ACCOUNTS](TEST_ACCOUNTS.md))
│   │   ├── modules/identity/domain/test_accounts.py  [14] patrón único de cuentas de prueba · application/test_accounts.py (alta/adopción por CLI) · infrastructure/email_senders.py, email_templates.py (SMTP, supresión, plantillas)
│   │   ├── modules/identity/domain/phone.py  [14B] E.164 y móviles de regiones permitidas · application/methods.py (teléfono, vincular/quitar métodos, añadir correo, primera contraseña) · infrastructure/sms_senders.py (memory/file/twilio tras el puerto SmsSender), sms_templates.py
│   │   └── modules/photos/     [4] fotos — ADR 0014 · [8] application/moderation.py (estados de moderación, retenciones), visibilidad según PHOTO_PUBLICATION_POLICY
│   │       ├── domain/         errors.py, crop.py
│   │       ├── application/    service.py (reserva, subida, sustitución, encuadre, orden, borrado), signing.py (HMAC), queries.py (para profiles), maintenance.py, lifecycle.py, ports.py, container.py
│   │       ├── infrastructure/ storage.py (LocalFileStorage ⇐ ObjectStorage), processing.py (Pillow → WebP), models.py
│   │       ├── presentation/   routers.py (/me/photos…, /media/photos/{id}/{variant}), errors.py, mapping.py
│   │       └── bootstrap.py (bucle de mantenimiento) · cli.py (maintenance | check)
│   ├── migrations/             [1] Alembic: 0001_baseline · 0002_identity [3] (9 tablas) · 0003_profiles [4] (PostGIS, municipios, perfiles, preferencias, borrador) · 0004_photos [4] · 0005_matchmaking [5] (candidatos, parejas, asignaciones, exposición, marca de cuentas sintéticas) · 0006_evaluations [6] (votos, ciclos, actividad, políticas, señales, auditoría) · 0007_connections [7] (oportunidades, participaciones, matches, evidencias, operaciones, eventos; `recommendation_lock`) · 0009_chat [9] (conversaciones y mensajes; `uq_matches_id_members`; evidencia `message_snapshot`) · 0010_reputation [10] (reputación, insignias, feedback, anomalías, cola, cursores, historial, ledger solo inserción, ranking) · 0011_rewards [11] (concesiones de recompensas, ejecuciones de «Descubrir», consentimiento) · 0012_notifications [12] (centro, eventos, envíos, dispositivos, preferencias, cursores) · 0008_trust_safety [8] (bloqueos, restricciones, eventos de seguridad, denuncias, casos, historial, notas, evidencias, medidas, apelaciones, permisos administrativos, auditoría solo inserción, avisos de perfil; estados de moderación de fotos y retenciones)
│   ├── var/media/              [4] fotos en desarrollo (ignorado por Git)
│   └── tests/                  pytest con PostgreSQL real; tests/profiles/ [2→4]; tests/identity/ y tests/security/ (+ review2/ [3], phase4/: revisión D [4]); tests/photos/ [4]; test_request_hardening.py [4]; tests/matchmaking/ [5] (domain/ sin BD; índice, equivalencia SQL ≡ dominio, generación, invalidación, asignación, API, media, casos); tests/security/phase5/ [5]; tests/devtools/ [5→6]; tests/evaluations/ [6] (domain/ sin BD); tests/security/phase6/ [6]; tests/connections/ [7] (domain/ sin BD; motor, decisiones, concurrencia, deshacer, matches, ciclo de vida, fotos, API); tests/security/phase7/ [7]; tests/safety/ [8]; tests/moderation/ [8]; tests/security/phase8/ [8]; tests/chat/ [9] (+ realtime/: WebSocket con uvicorn real); tests/reputation/ [10→11] (domain/ sin BD; db/: recálculo, procesamiento, ranking, antiabuso, API, migración, recompensas, «Descubrir»); tests/notifications/ [12] (domain/ sin BD; db/: captura, procesamiento, envío, adaptador Expo simulado, API, operaciones)
├── prototypes/redesign/        [R1] prototipo de rediseño UX/UI independiente (sin dependencias, sin backend): index.html · src/{app,screens,directions,notes,data,icons,markdown}.js · styles.css · assets/{current,fonts} · PROPUESTA.md · `npm run dev` → :5180. No lo importa la app
├── apps/public-web/            [15] páginas públicas estáticas servidas por la API (CSP estricta, sin JS de terceros): legal/{privacidad,terminos,normas,seguridad-infantil}/ (borradores con [PENDIENTE]) · cuenta/eliminar/ (eliminación web con código) · assets/public.css
├── apps/admin/                 [8] panel de moderación: SPA estática sin compilación, servida por la API en /admin/ (CSP estricta, solo textContent, token en memoria) · js/{main,api,dom,ui,labels}.js · js/views/ (overview, cases, case, account, appeals, photos, audit, stats) · tests/admin.e2e.mjs + setup-e2e.sh (Playwright contra uvicorn real)
├── apps/mobile/                                            Expo + React Native
│   ├── app.config.ts           configuración Expo (permiso de fotos [2])
│   ├── patches/                [2E] react-native-web+0.21.4.patch (patch-package; `postinstall`)
│   ├── scripts/                sync-demo-photos.mjs [1C] · generate-contracts.mjs [2]
│   ├── assets/demo-photos/     [1C] 26 fotos sintéticas + manifest.json
│   └── src/
│       ├── app/                rutas finas (Expo Router) ← punto de entrada `expo-router/entry`
│       │   ├── _layout.tsx     proveedores: Query, DataSource, Session, fuentes
│       │   ├── index.tsx       redirección: bienvenida / asistente [2] / tutorial / pestañas
│       │   ├── auth/           [3] acceso, register, verify, login, forgot, requirements, expired, disabled, legal
│       │   ├── account/        [3→15] cuenta y seguridad, password, sessions, privacy, delete (con recibo y estado), export (descargar mis datos, web) [15], consents (historial) [15]
│       │   ├── welcome.tsx · onboarding.tsx   (welcome = elegir modo, tras la identidad)
│       │   ├── (tabs)/         cupid · recommendations («Para ti») · messages [9] · reputation («Logros», R3) [10] · profile
│       │   ├── chat/           [9] [id] (conversación)
│       │   ├── reputation/     [10] badges · ranking (`?tab=discover` abre «Descubrir»; la raíz `/reputation` es la pestaña «Logros», R3) · cupid/[handle] (perfil público de reputación)
│       │   ├── rewards/        [11] index (centro de recompensas) · [rewardId] (detalle) · history
│       │   ├── notifications/  [12] index (centro de notificaciones) · settings (preferencias)
│       │   ├── profile/        [2] setup · preview · edit/[section]
│       │   ├── connections/    [7] index («Mis conexiones») · [id] (detalle de una conexión)
│       │   └── safety/         [8] index (Centro de seguridad) · blocked · guide (normas, consejos, ayuda) · reports · measures (medidas y apelación)
│       ├── features/           pantallas y hooks por funcionalidad
│       │   ├── auth/           [3] pantallas de acceso, guardas (AuthGate/AppGate/AccountGate), ScopedProviders; social/ (puerto + Apple; Google no configurado)
│       │   ├── account/        [3→15] cuenta y seguridad; eliminación con consecuencias completas y recibo; historial de consentimientos y exportación [15]
│       │   ├── legal/          [15] contactos configurables (`/legal/contacts`) y enlaces a las páginas públicas
│       │   ├── onboarding/     [1B] bienvenida, tutorial
│       │   ├── cupid/          [1B–1C] ¡Flechazo! (la baraja demo se retiró en la Fase 14); [5→6] AssignmentScreen + useAssignmentDeck (cuentas: asignaciones reales, precarga, votos reales), evaluationQueue (cola en memoria, reintentos con el mismo operationId) [6], CupidActivityCard + useCupidActivity («Mi actividad» del servidor) [6]
│       │   ├── recommendations/[1B–1C] Para ti, Revisadas; [7] una sola pantalla (recomendaciones reales, decisiones con cola, deshacer, recuperar)
│       │   ├── connections/    [7] MatchMoment («¡Habéis conectado!», una vez), Mis conexiones, detalle y finalizar, ImpactCard («Mi impacto»), decisionQueue (cola en memoria por ámbito, mismo operationId), useCelebration
│       │   ├── profile/        [1B→2] pestaña Perfil: cabecera, completitud, mi perfil, actividad, conexiones, modos, configuración
│       │   ├── profile-editor/ [2] asistente (5 pasos desde S1: sin preguntas), edición por secciones, `steps/InterestPicker` (10 intereses, máx. 5) [S1], vista previa, hooks, mensajes de error
│       │   │                   [4] sync, autosave, consent (tarjeta de consentimiento), localImport, saveErrors
│       │   ├── profile-photos/ [2→2E] PhotoManager, PhotoCropEditor + cropEditorMath [2E], operaciones puras, selector del dispositivo; [4] subida al servidor (hooks); [8] aviso de fotos propias no visibles
│       │   ├── chat/           [9] ConversationsScreen (lista), ConversationScreen (historial, compositor, scroll, lectura), MessageBubble, Composer, outbox (cola en memoria, mismo clientMessageId), cache, useKeyboardInset, hooks
│       │   ├── reputation/     [10] ReputationCard (Perfil), ReputationScreen (pestaña «Logros», R3: nivel y meta, camino, insignias, clasificación), LevelMedallion, BadgeMedal, PathTrack, LogrosSheets (ajustes y «Cómo se gana»), recognitions (novedades locales por cuenta), BadgesScreen (cuadrícula + detalle), RankingScreen («General | Descubrir», posición propia fija), PublicCupidScreen, RecommendationFeedback (detalle de conexión), parts (Monogram, ProgressBar, RequirementRow, BadgeTag, LinkCard), hooks
│       │   ├── rewards/        [11] RewardsScreen («Tu camino», R3), RewardDetailScreen, RewardHistoryScreen, RewardCelebration (celebración única, R3), SpotlightToggle, DiscoverCupids (pestaña «Descubrir» de la clasificación), RewardCard, parts (marcas públicas), hooks
│       │   ├── notifications/  [12] NotificationBell (cabecera de las pestañas), NotificationsScreen + NotificationRow, SettingsScreen, DevicePushSection, PushPrompt (permiso contextual), hooks
│       │   └── safety/         [8] SafetyMenu («⋯» en Cupido, Para ti y conexión) + SafetySheet (bloquear / denunciar en pasos), Centro de seguridad, bloqueados, guía, mis denuncias, medidas y apelación, SuspendedScreen + SuspensionGuard (dentro de AppGate), hooks, mensajes
│       ├── components/         reutilizables [1B–1C] (AppText, Button, Screen, ProfilePhoto, PhotoGallery, ProfileDetailSheet, Sheet [R3: hoja inferior común], Icon + iconPaths [R2: iconos propios]…) + form/ [2→2E: SelectField(.web), OptionRows, Slider, RangeSlider, SliderBase, sliderMath; 4: CityField]
│       ├── platform/           [2E] viewportGuard (teclado/scroll) y focusVisible (foco solo con teclado), con variantes `.web`
│       ├── push/               [12] native (único contacto con `expo-notifications`, carga diferida; canales de Android), registration (registro/baja del dispositivo; token solo en memoria), useDevicePush, PushBridge (navegación desde push, contador)
│       ├── domain/             auth/ [3] (tipos, resolveAuthRoute, validación, mensajes); reglas puras: roles, afinidad, etiquetas [1–1C]; profile/ [2] (tipos, catálogo, edad, fechas y `crop` [2E], validación, completitud, vista pública)
│       ├── contracts/          [2] *.generated.ts (tipos y catálogo desde contracts/)
│       ├── data/               repositorios (interfaces) + DataSourceProvider y createRepositories (siempre api [14]); api/ [4] (transporte, repositorio de perfil, mapeadores, errores; apiCupidRepository [5]); mock/ (SOLO pruebas desde la Fase 14: catálogo sintético [1C], myProfileRepository [2], `FIXTURE_SCOPE`); http/ y auth/ [3] (cliente API + subida XHR [4], tokenStore, SessionManager); storageScope.ts [3]; apiChatRepository [9]; apiNotificationsRepository [12]; realtime/ [9] (chatSocket: WebSocket con auth en el primer frame, backoff y recuperación; chatRealtime → caché; frames con tipos generados)
│       ├── session/            [1B] SessionProvider: roles, actividad, tutorial (AsyncStorage, por ámbito [3]); [3] AuthProvider + authContext (estado de identidad)
│       ├── design/ · lib/ · config/   tokens [1B] · swipe, motion, háptica · entorno y marca
│       └── test/               utils.tsx (render con proveedores), fakeApi.ts [4], phase4Security.test.ts [4]
├── infra/postgres/init/        [1] 01: crea cupid_test · [5] 02: cupid_bench y cupid_e2e5 (con PostGIS; solo en volúmenes nuevos)
├── infra/scripts/              [3] dev-env.sh (`make env`) · [4] backup.sh / restore.sh (BD + fotos + manifiesto), build-localities.py (CSV de municipios)
├── infra/e2e/                  [4] phase4_multidevice.py (E2E real de API: dos cuentas, reinicio, eliminación) · [5] phase5_matchmaking.py (motor + asignaciones + invalidación) · [7] phase7_connections.py (aceptación mutua y match de extremo a extremo) · [8] phase8_trust_safety.py (bloqueos, denuncias, medidas, apelaciones, administración, reinicio) y phase8_bench.py (1k–100k bloqueos) · [15] phase15_readiness.py (batería P1–P22: categorías `mod-2`, contenido retenido, justificación, retrasos, MFA, edad, consentimientos, exportación, contactos, páginas legales, eliminación en app y web por correo y teléfono, evasión)
├── infra/e2e/run_all.sh        [13] ejecuta los E2E de API (4–8 + chat) con BD recreadas (`make e2e`; job `e2e` de CI)
├── infra/load/                 [13] load_test.py (carga HTTP + WebSocket con cuentas sintéticas, `make load-test`) · RESULTS.md (resultados medidos)
├── docker-compose.yml          [1] PostGIS 16 + API · [3] Mailpit (127.0.0.1:1025/8025) · [4] volumen `cupii_media`
├── .github/workflows/ci.yml    [1] API, contratos [2], app, Docker
└── docs/                       PRODUCT · ARCHITECTURE · PROJECT_TREE · ROADMAP · DESIGN_SYSTEM · CHANGELOG · QUALITY · DEMO_CATALOG
    ├── phases/                 INDEX + un documento por fase + contracts/ (contratos de trabajo)
    ├── matchmaking/            [5] simulations.md (estrategias A/B/C) · performance.md (benchmark y cómo repetirlo)
    ├── operations/             [13] DEPLOYMENT.md (guía de despliegue preparado) · BACKUP_RESTORE.md (copias, restauración, recuperación)
    └── decisions/              ADR 0001–0028
```

## 3. Relación entre capas

```
Pantalla (app/ → features/) ──hooks TanStack Query──▶ Repositories (data/repositories.ts)
                                                         ├─ mock (data/mock, AsyncStorage por ámbito)  ← solo pruebas automatizadas [14]
                                                         └─ api  (data/api, HTTP /api/v1)             ← cuentas [4]
features ──▶ components (presentación) · domain (reglas puras) · session (estado local)
domain/profile ──tipos──▶ contracts/*.generated.ts ◀── generate-contracts.mjs ◀── contracts/*.json ◀── apps/api (Pydantic + catálogo)
apps/api: presentation ──▶ application ──▶ domain ;  application ──puerto──▶ infrastructure (identity [3], profiles y photos [4]: PostgreSQL; photos: ficheros tras ObjectStorage)
Entre módulos [4]: profiles ──queries/PhotoDirectory──▶ photos.application · profiles, photos ──account_facts / oyentes──▶ identity.application
Motor [5]: matchmaking ──matchmaking_facts──▶ profiles.application · ──account_facts_many──▶ identity.application · ──ready_photo_refs_many / read_ready_variant──▶ photos.application
           profiles, photos ──publish──▶ core.AccountChangeHub ──▶ matchmaking.sync (misma transacción) · identity ──oyentes──▶ matchmaking (eliminación, consentimiento)
           Nadie importa matchmaking (sin dependencias circulares); el motor puede extraerse con su índice propio.
Conexiones [7]: connections ──connection_hooks──▶ matchmaking.application · ──support_queries──▶ evaluations.application · ──account_facts_many / ready_photo_refs──▶ identity, photos · identity ──oyentes──▶ connections.lifecycle
           Nadie importa connections salvo chat, solo por `connections.application.chat_access` [9].
Chat [9]: chat ──chat_access──▶ connections.application · ──policy/locks──▶ safety.application · resolutores y oyente ──▶ safety · oyente ──▶ identity
           moderation ──message_evidence──▶ chat.application · hub (realtime) ◀── notifier tras commit; app: data/realtime/chatSocket ──▶ caché TanStack Query
Reputación [10]: reputation ──reputation_facts──▶ connections, chat, evaluations, profiles (application) · ──policy──▶ safety.application · oyente ──▶ identity
           Nadie importa reputation salvo notifications [12], solo por `reputation.application.notification_facts`.
Notificaciones [12]: notifications ──notification_facts──▶ identity, connections, chat, reputation, moderation (application) · ──policy──▶ safety.application · ──PushProvider──▶ infrastructure/expo|fake
           Nadie importa notifications; app: push/ (único contacto con expo-notifications) ──▶ data/api/apiNotificationsRepository
Seguridad [8]: identity ◀── safety ◀── {profiles, photos, matchmaking, evaluations, connections} ◀── moderation
           safety no importa a nadie salvo identity; matchmaking y connections registran resolutores (manijas) y oyentes (efectos de bloqueos y medidas) al arrancar.
           moderation aplica medidas solo por safety.application.restrictions y retira contenido por photos/profiles application (moderation.py).
Identidad: pantallas ──useAuth()──▶ AuthProvider ──▶ SessionManager (single-flight) ──▶ AuthApi ──▶ http client ──HTTPS──▶ /api/v1/auth|account
           AuthProvider.scope ──▶ DataSourceProvider / SessionProvider (claves `cupii.scope.<id>.*`)
```

Reglas de dependencia: las pantallas no importan `data/mock` (ESLint + `isolation.test.ts`); un módulo backend solo usa otro a través de `application`; `domain` no depende de React, FastAPI ni SQLAlchemy.

## 4. Componentes reutilizables clave

| Componente | Fase | Uso |
|---|---|---|
| `Screen` (`footer` fijo), `ScreenHeader`, `AppText`, `Button`, `IconButton`, `Chip`, `ToggleRow`, `StatTile` | 1B | Toda pantalla |
| `ProfilePhoto`, `PhotoGallery`, `photoCrop` | 1C | Única vía de carga de imágenes; recorte por foco |
| `ProfileDetailSheet` | 1B–1C | Perfil completo; reutilizado en la vista previa del perfil propio [2] |
| `FlechazoMark` | 1C | Símbolo de ¡Flechazo! |
| `form/`: `TextField`, `DateOfBirthField`, `ChoiceChips`, `NumberStepper`, `StepProgress`, `FormSection`, `FieldErrorText` | 2 | Formularios del perfil |
| `form/`: `SelectField`, `OptionRows`, `Slider`, `RangeSlider` · `IconButton` talla `xs` | 2E | Fecha (Día/Mes/Año), género buscado, edad y distancia; botón «⋯» compacto |
| `PhotoManager` | 2 | Gestión de fotos (añadir, principal, mover, sustituir, eliminar, ver) |
| `PhotoCropEditor` | 2E | Encuadre 4:5 con arrastre y pellizco; guarda `crop` sobre el original |
| `form/PasswordField` | 3 | Contraseña con mostrar/ocultar accesible y autocompletado de gestores |
| `form/CityField` | 4 | Municipio del catálogo del servidor (búsqueda por prefijo, sin texto libre) |
| `ConsentCard` (`features/profile-editor/consent`) | 4 | Consentimiento de datos sensibles (bienvenida, asistente, perfil) |
| `MatchMoment`, `ImpactCard`, `ConnectionsSummary` (`features/connections`) | 7 | Celebración de un match real, «Mi impacto» y resumen de conexiones en el Perfil |
| `ConversationsScreen`, `ConversationScreen`, `MessageBubble`, `Composer` (`features/chat`) | 9 | Lista de mensajes y conversación (burbujas, estados, compositor en el pie) |
| `ReputationCard`, `Monogram`, `ProgressBar`, `RequirementRow`, `BadgeTag`, `HistoryChart`, `RecommendationFeedback` (`features/reputation`) | 10 | Reputación en el Perfil, insignias, clasificación, perfil público y feedback de una conexión |
| `NotificationBell`, `NotificationRow`, `PushPrompt`, `DevicePushSection` (`features/notifications`) | 12 | Campana con insignia, filas del centro, permiso contextual y estado del push del dispositivo |
| `SafetyMenu`, `SafetySheet`, `SafetyPage`, `SuspendedScreen` (`features/safety`) | 8 | Menú «⋯» contextual, hoja de bloquear/denunciar, páginas del Centro de seguridad y pantalla de cuenta suspendida |

## 5. Pruebas, migraciones y contratos

| Qué | Dónde |
|---|---|
| Pruebas API | `apps/api/tests/` (PostgreSQL real `cupid_test`); perfiles en `tests/profiles/`, fotos en `tests/photos/`, seguridad Fase 4 en `tests/security/phase4/` |
| E2E de API | `infra/e2e/phase4_multidevice.py` (API real + Mailpit) · `infra/e2e/phase5_matchmaking.py` [5] · `infra/e2e/chat_e2e.py` (`make chat-e2e`) [9] · navegador contra la API real: `infra/e2e/phase8_app_browser.js` [8], `infra/e2e/phase9_app_browser.js` [9], `infra/e2e/phase10_app_browser.js` (+ fixture `phase10_seed.py`) [10], `infra/e2e/phase11_app_browser.js` [11], `infra/e2e/phase12_app_browser.js` [12] |
| Recorrido completo y guarda de BD | `apps/api/tests/e2e/` (alta → match → chat → bloqueo → suspensión → eliminación → B-01; guarda: el nombre de la BD debe contener `test`) [13] |
| Pruebas del chat | `apps/api/tests/chat/` (HTTP, dominio, integración Fases 7/8) y `tests/chat/realtime/` (WebSocket con uvicorn real) [9] |
| Simulación y rendimiento del motor | `apps/api/src/cupid_api/devtools/matchmaking/` → informes en `docs/matchmaking/` [5] |
| Simulación y rendimiento de evaluaciones | `apps/api/src/cupid_api/devtools/evaluations/` → informes en `docs/evaluations/` [6] |
| Simulación y rendimiento de conexiones | `apps/api/src/cupid_api/devtools/connections/` → informes en `docs/connections/` [7] |
| Pruebas app | junto al código (`*.test.ts(x)`), utilidades en `src/test/utils.tsx` |
| Casos compartidos cliente/servidor | `contracts/validation-cases.json` |
| Migraciones | `apps/api/migrations/versions/` (esquema de perfiles y fotos en ARCHITECTURE §8; motor en §9 [5]) |
| Contratos | `contracts/*.json` → `apps/mobile/src/contracts/*.generated.ts` (`make contracts`, `make contracts-check`) |
| Fixtures de pruebas (antes datos de demo) | `apps/mobile/src/data/mock/catalog/`, `assets/demo-photos/` ([DEMO_CATALOG](DEMO_CATALOG.md)); nunca importadas por la app |
| Cuentas de prueba y proveedores | [TEST_ACCOUNTS](TEST_ACCOUNTS.md), [AUTH_PROVIDERS](AUTH_PROVIDERS.md) |

## 6. Dependencias entre fases (lo que cada fase deja preparado)

| De | Para | Qué deja preparado |
|---|---|---|
| 2 / 2E | 3 | Contratos Python → TS, validación de fecha y edad, sandbox aislado |
| 3 | 4 | `require_ready_account` para las rutas `/me/*` reales; almacenamiento local por ámbito de cuenta (a migrar a la API); consentimiento `sensitive_profile_data`; política de eliminación a extender a perfiles y fotos |
| 4 | 5 | Perfiles, preferencias (GIN), municipios con GiST y elegibilidad calculada; proyecciones `to_cupid_view` / `to_recipient_view`; fotos `ready` por `photos.application.queries` |
| 5 | 6 | Asignación autorizada (`authorize_assignment`, estado `completed` reservado), `UNIQUE (pareja, Cupido)`, revalidación en vivo, versión del motor en cada asignación |
| 5 | 7 | Par canónico único (`account_low < account_high`) para un solo match por pareja; exposición por periodo para la exposición mínima |
| 5 | 11 | Prioridad de exposición configurable (participación como Cupido) sin cambiar el modelo |
| 3 | 6–8 | `account.id` estable como clave de Cupidos, evaluaciones y matches; `security_events` para señales antiabuso |
| 7 | 9 | `authorize_match` como única autorización de una conexión; `connection_events` (outbox) para avisos; `MatchDetail.chat` |
| 8 | 9 | `InteractionContext.CHAT`, objetivos `message`/`conversation`, `SafetyListener`, `member(capability)` |
| 9 | 10, 12, 13 | Conversación recíproca medible sin leer el contenido (señal de calidad para la Fase 10); `ChatNotifier` como punto de enganche de push (Fase 12); `LISTEN/NOTIFY` y pruebas de carga del socket (Fase 13) |
| 10 | 11 | Nivel, insignias, reputación interna y ranking voluntario consultables por `reputation.application` (sin ventajas en la Fase 10); ledger para auditar cualquier recompensa futura |
| 3 | 12–13 | Límites de frecuencia a mover a almacenamiento compartido; verificación de edad real; textos legales definitivos; exclusión del catálogo sintético del paquete de producción |
