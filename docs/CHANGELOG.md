# Changelog

Formato: fecha · fase · cambios relevantes (no cada commit).

## 2027-01-01 · Fase 15 — Batería P1–P23 y cierre técnico

Detalle: [phases/15 §Batería](phases/15-production-readiness.md#batería-p1p23-resultados-reales-2027-01-01).
- **P23 Docker**: imagen construida con las páginas públicas, Compose `healthy`, `/cuenta/eliminar/` y `/legal/*` servidas en desarrollo, staging y producción, eliminación web dentro del contenedor, fallo seguro sin variables obligatorias. Aviso en el `Dockerfile` para no declarar una etapa `publicweb` (la caché de BuildKit reutilizaba una capa vacía).
- **Nuevo E2E** `infra/e2e/phase15_readiness.py` (`make e2e TARGETS=phase15`, incluido en `make e2e`): 73 comprobaciones de P1–P6, P8–P18, P21, P22 y registros; `make e2e` 415/415. Sin dependencias nuevas.
- Pendiente: validación manual en app y panel, P19 en dispositivo, P20 jurídica y configuración externa. No apta para publicar.

## 2027-01-01 · Fase 15 — Validación final

Detalle: [phases/15 §Validación final](phases/15-production-readiness.md#validación-final-2027-01-01).
- **Segunda revisión de seguridad**: páginas públicas copiadas en la imagen Docker (contexto `publicweb`) y arranque rechazado en staging/producción si faltan; fotos denunciadas en categorías restringidas fuera de la cola y de las decisiones de quien no puede verlas; el comprobante de eliminación ya no delata evidencias retenidas; bloqueo de MFA escalado (15 min → 24 h); la exportación no fecha el fin de un match hecho por la otra persona; `.env.example` con las variables de la Fase 15.
- **Pruebas**: suite completa **2726/2726**, `make e2e` 342/342, panel 26/26, Jest 1305/1305, migraciones (BD limpia y `0018` con datos) y contratos. Corregido un fallo previo, dependiente de la fecha, de `devtools/showcase.py` (edad un año menor entre el 1 de enero y el cumpleaños).
- **Riesgos documentados con alternativas** (sin decidir): bloqueo de edad tras eliminar, bloqueos tras eliminar, tokens push en claro, purgas, copias cifradas, eliminación web de cuentas OIDC sin correo, escáner → caso. Matriz de publicación con columna «Naturaleza» (técnico, externo, negocio, legal).

## 2026-12-31 · Fase 15 — Preparación para producción (confianza, edad, privacidad, eliminación)

Detalle: [phases/15](phases/15-production-readiness.md), ADR [0034](decisions/0034-mfa-administrativa-totp.md), [0035](decisions/0035-moderacion-mod-2-justificacion-y-escaner.md), [0036](decisions/0036-privacidad-exportacion-contactos-y-eliminacion-web.md), [RELEASE_CHECKLIST](RELEASE_CHECKLIST.md). Sin commit.
- **Auditoría inicial** del código real (denuncias, bloqueos, fotos, mensajes, panel, edad, privacidad, eliminación, tiendas).
- **MFA administrativa TOTP** (alta solo por CLI, secreto cifrado, códigos de recuperación, sesión elevada): el panel deja de responder 503 en staging.
- **Moderación `mod-2`**: categorías graves (dos restringidas), contenido CSAE retenido en el panel, justificación interna obligatoria, objetivos `sla-1` y «retrasado», recuentos en la ficha de cuenta, puerto de escaneo desactivado.
- **Edad**: bloqueo tras un intento de menor; corrección auditada por CLI.
- **Privacidad**: módulo `privacy` (exportación JSON), historial de consentimientos con contexto, contactos configurables, páginas públicas (`apps/public-web/`), documentación en `docs/privacy/` (inventario, art. 9, conservación, derechos, proveedores, EIPD preliminar), procedimientos de incidentes, estudio de verificación de edad y matriz de Apple/Google.
- **Eliminación**: página web `/cuenta/eliminar/` con código por correo o SMS, recibos con estado, mismo núcleo que la app; MFA borrada con la cuenta.
- **Revisión de seguridad**: corregidas la exposición de medidas restringidas en la ficha de cuenta, la revisión de fotos con denuncias restringidas y la conservación del factor MFA tras eliminar la cuenta.
- Migración `0019_production_readiness`. Sin dependencias nuevas.

## 2026-12-31 · Fase 14 — Cierre con solo correo y teléfono

Detalle: [phases/14 §Cierre](phases/14-real-auth-and-demo-removal.md#cierre-de-la-fase-14-solo-correo-y-teléfono-2026-12-31), [ADR 0033 (adenda)](decisions/0033-telefono-y-vinculacion-de-metodos.md#adenda-2026-12-31-solo-correo-y-teléfono-visibles-al-cerrar-la-fase-14).
- **Solo correo y teléfono en la app**: Apple/Google ocultos con un interruptor (`config/authMethods.ts`), sin cambios en la API; una identidad ya vinculada se puede seguir quitando.
- **Portada sin desplazamiento**: teléfono y correo en el pie fijo; la escena animada se ajusta al hueco libre (176–300 px) o se omite.
- **Log de SMS**: código de error de Twilio (`provider_code`) y sin la URL de `httpx` con el Account SID. Twilio *trial* no admite texto propio (572006).
- Sin dependencias nuevas.

## 2026-12-31 · Fase 14 (bloque 14B) — Teléfono con código SMS y vinculación de métodos de acceso

Sin commit (pendiente de validación). Detalle: [phases/14 §14B](phases/14-real-auth-and-demo-removal.md#bloque-14b--teléfono-sms-y-vinculación-de-métodos-de-acceso-encargo-del-2026-12-31), [ADR 0033](decisions/0033-telefono-y-vinculacion-de-metodos.md).
- **Teléfono + SMS**: alta e inicio en un único flujo (`/auth/phone/code`, `/auth/phone/verify`), E.164, solo móviles de regiones permitidas, códigos de 6 dígitos de un solo uso guardados como HMAC, 10 min, 5 intentos; límites por IP, número y par, enfriamiento de reenvío y topes diarios persistentes por número y globales; sin enumeración; número y códigos nunca en logs.
- **Proveedor SMS tras un puerto** (`SmsSender`): `disabled` por defecto, `memory` (pruebas), `file` (desarrollo, buzón local) y `twilio` (listo, sin credenciales, probado solo con transporte simulado). **Ningún SMS real enviado ni servicio contratado.**
- **Vinculación**: añadir/cambiar/quitar teléfono, añadir correo (+ contraseña), primera contraseña de cuentas Apple/Google, quitar contraseña; conflictos `phone_in_use`/`email_in_use` sin fusionar nunca cuentas; regla única de «nunca sin método»; una cuenta con correo sin verificar y otro método ya no se borra ni por OIDC ni por la purga. Guarda B-01 también para números.
- **App**: portada con Apple, Google, Teléfono, «o», correo (desactivado lo no operativo; en pantallas muy bajas se omite la escena para que los métodos se vean); flujo `/auth/phone`; «Métodos de acceso» en «Cuenta y seguridad» (`/account/phone`, `/account/email`, `/account/create-password`).
- Migración `0018_phone_sign_in`. Dependencia nueva en la API: `phonenumbers` (metadatos de libphonenumber para validar y normalizar números; evita reglas propias por país). Ninguna nueva en la app.

## 2026-12-30 · Fase 14 — Autenticación real, retirada del modo demo y cuentas de prueba controladas

Sin commit (pendiente de validación). Detalle: [phases/14](phases/14-real-auth-and-demo-removal.md), [ADR 0032](decisions/0032-cuentas-de-prueba-controladas-y-retirada-de-la-demo.md).
- **Demo retirada** de la app: botón «Probar la demo sin cuenta», ámbito `demo`, baraja local, registro local de votos, fotos de prueba, importación local, etiquetas «Demo»/«Simulado», reinicio y salida de la demo. La app arranca siempre en el acceso real y usa solo la API. Las fixtures (`data/mock`) quedan **solo para pruebas** (ESLint + `noDemoInRuntime.test.ts`); el bundle web baja de 15 MB a 5,4 MB.
- **Cuentas de prueba controladas** `*full@example.com`: patrón único, marca `accounts.is_test_account` con `CHECK` (migración `0017`), creación solo por CLI (`make test-account`, `test-account-password`, `test-accounts`; `make demo-completa*` pasa a `make cuentas-prueba*`), alta pública rechazada (`email_reserved`), sin correos, cohorte aislada en seguridad, emparejamiento, ranking y «Descubrir», excluidas de las estadísticas de negocio; nunca en producción y con contraseña propia en staging. `docs/DEMO_USERS.md` → `docs/TEST_ACCOUNTS.md`.
- **Correo real** preparado: SMTP con STARTTLS o TLS implícito, tiempo de espera, reintentos solo transitorios con el mismo `Message-ID`, plantillas HTML de marca, `Reply-To`; staging/producción exigen remitente de dominio real. Guía de proveedores: [AUTH_PROVIDERS](AUTH_PROVIDERS.md).
- **Google en la app** con `expo-auth-session` (web: `id_token` con nonce; iOS/Android: PKCE, requiere *development build*); sin credenciales no se muestra.
- Dependencias nuevas (app, versiones del SDK 58 por `npx expo install`): `expo-auth-session ~58.0.21` (OAuth/OIDC estándar con PKCE; evita implementar el protocolo a mano), `expo-crypto ~58.0.9` (requisito de `expo-auth-session` para PKCE) y `expo-web-browser ~58.1.0` (navegador del sistema para el inicio de sesión). Ninguna en la API.
- ROADMAP: la antigua Fase 14 («Beta privada y publicación») pasa a Fase 15, no empezada.
- Acceso: «Continuar con Apple/Google» visibles siempre; desactivados con aviso «Muy pronto…» mientras no haya credenciales (sin simular proveedores).
- Portada del acceso animada (escena ilustrada en bucle: proponen → ¡Flechazo! → tú decides; respeta «reducir movimiento») y casillas legales sin la línea de versión (que sigue en «Leer los documentos»).

## 2026-12-30 · S1 — Frases `quip-3` con nombres y dos arreglos de la app

- Frases: al modelo se le envía el **nombre de pila** de cada persona y el prompt le pide llamarlas por su nombre, sin deducir el género ni usar palabras con género (antes confundía «él/ella»). La huella incluye el nombre. ADR 0030 (revisión `quip-3`) y `CLAUDE.md` actualizados.
- Cupido: la pareja siguiente, que se pinta debajo de la actual, queda invisible hasta que la tarjeta se mueve (`useSwipeCard.underStyle`, en la demo `CupidScreen` y con cuenta `AssignmentScreen`), así que ya no asoma detrás.
- Cupido: se retira el pie fijo «Una ocurrencia para animar la cita · decides tú» de la frase (decisión del propietario; ADR 0030).
- Detalle del perfil: el bloque destacado muestra la **bio completa** una sola vez; antes mostraba un extracto cortado con «…» y debajo la bio repetida. Las bios largas usan `title` en lugar de `h2`.

## 2026-12-30 · S1 — Frases `quip-2`: límites en el prompt, validación más laxa y análisis de rechazos

- El prompt pide 12–30 palabras y **≤ 200 caracteres** en una sola línea de texto plano. Los números salen de `QuipPolicy` (`system_prompt(policy)`).
- Validación: se limpian la forma (viñetas, «Frase:», `* _ \` #`, comillas; con varias líneas se toma la primera válida) y se aceptan 6–45 palabras (≤ 280 caracteres). El contenido se rechaza igual que antes: enlaces, cifras, «compatib…» y términos vetados.
- Cada rechazo lleva su regla (`empty/length/markup/link/score/blocked`). Va al log sin el texto y a `make quips-stats` como `byRejectedRule`.
- Migración **0016**: `rejected_output` (≤ 1000), `rejected_rule` y `rejected_at` guardan la última salida rechazada para analizarla, solo con `QUIP_STORE_REJECTED` (por defecto en desarrollo y pruebas). Nunca en logs ni en la API.
- Las frases `quip-1` se regeneran al abrirlas. ADR 0030 (revisión `quip-2`). Sin dependencias nuevas.

## 2026-12-30 · S1 — Generación anticipada de frases de Cupido

- `make quips-backfill [LIMIT=N]` (CLI `quips-backfill`, `matchmaking/application/quip_backfill.py`): genera las frases que faltan de las parejas con asignaciones abiertas, una por pareja y en secuencia. Cada pareja se revalida en vivo con `authorize_assignment` (sin marcarla como entregada) y pasa por `get_or_generate`, así que se aplican el mismo reclamo, el tope diario, los reintentos y el respaldo. Solo muestra recuentos. Con el LLM desactivado no hace nada.
- Sin dependencias nuevas, sin cambios en la BD ni en los contratos. Prueba nueva en `tests/matchmaking/quips/test_service.py`; 60/60 pruebas de frases.

## 2026-12-29 · R3 — Pestaña «Logros» (rediseño de Ranking, insignias y recompensas)

- Estudio y propuesta (`prototypes/ranking-redesign/`); el propietario aprueba la alternativa A · «Tu camino» ([ADR 0031](decisions/0031-pestana-logros-y-catalogo-rewards-2.md)).
- App: la pestaña «Ranking» pasa a **«Logros»** con cuatro bloques. Son el nivel y la meta (medallón con anillo por requisito, solo lo que falta y lo que se gana al subir), Tu camino, Insignias (vitrina 3 + siguiente) y Clasificación (secundaria, con posición compartida y solo subidas).
  - «Tu camino» (`/rewards`) muestra los 6 niveles en vertical.
  - Insignias es una cuadrícula con el detalle en una hoja.
  - La clasificación tiene las pestañas «General | Descubrir»; «Cupidos destacados» pasan a «Descubrir».
  - Los ajustes voluntarios van en «⋯».
  - Las novedades se agrupan en una **celebración única**, con un solo `PUT /seen`. El nivel y las insignias se detectan en local por cuenta.
  - Hay microanimaciones sobrias, ninguna con «reducir movimiento».
  - Se retira `HistoryChart`. Nuevo componente común `Sheet`.
- API: catálogo **`rewards-2`**, que solo cambia los nombres: «Marco de nivel», «Temporada en Descubrir» y «Promesa de Cupido». Las secciones se titulan «En temporada» y «Promesas», y el tramo de calidad se muestra como «Calidad: …». Sin cambios de reglas, BD, contratos ni rutas.
- Sin dependencias nuevas. App Jest 1300/1300; API 2538/2538; contratos al día. Detalle: [phases/R3](phases/R3-ranking-rewards-redesign-proposal.md).

## 2026-12-28 · Demo completa: 10 usuarios con actividad (solo desarrollo)

- `devtools/showcase.py` + `make demo-completa[-show|-clean]`: 10 cuentas ficticias (30-43 años, `…full@example.com`, contraseña común de desarrollo `123456ivan` con Argon2id) con perfil completo y fotos de la demo; votos, recomendaciones, decisiones, 4 matches, 22 mensajes, valoraciones, caducidad, reputación, insignias, recompensas, ranking (5 Cupidos, posiciones compartidas) y «Descubrir Cupidos», todo por los servicios del producto. Idempotente. Guía: [DEMO_USERS](DEMO_USERS.md).
- Sin cambios de producto. Pruebas: `tests/devtools/test_showcase.py` (4).

## 2026-12-28 · S1 — Perfil simplificado y frases de Cupido (commit `1112b5d`)

- Perfil: «Sobre ti» = bio, a qué te dedicas y ≤ 5 de 10 intereses planos (`interests-2`); **eliminados** preguntas, estilo de vida y rasgos en API, BD, motor, evaluaciones, conexiones, moderación, devtools, app, demo y pruebas. Asistente de 5 pasos. Migración `0014_simplified_profile` (mapeo de intereses, pérdida irreversible documentada). Afinidad `aff-2`, ciclos `cyc-2` ([ADR 0029](decisions/0029-perfil-simplificado-sin-preguntas.md)).
- Cupido: «Chispas en común» sustituidas por una frase graciosa por pareja: puerto `core/llm`, tabla `matchmaking_pair_quips` (`0015`), `GET /cupid/assignments/{id}/quip`, respaldo local, `make quips-stats`; **proveedor desactivado por defecto** ([ADR 0030](decisions/0030-frases-de-cupido-generadas-por-llm.md)).
- Dependencia nueva: `anthropic>=2.25.0` (SDK oficial del proveedor, solo en el adaptador; errores tipados y reintentos sin reimplementarlos).
- Corrección: en iOS/Android las miniaturas de «Tus fotos» salían achatadas (`width: '31%'` + `aspectRatio` en una fila con salto de línea cae a la altura mínima); ahora la rejilla se mide y cada celda recibe ancho y alto explícitos 4:5 (`PhotoManager`, prueba de regresión).
- API 2534/2534, app 1284/1284. Detalle: [phases/S1](phases/S1-simplified-profile-and-quips.md).

## 2026-12-27 · R2 — Verbena en la app (bloques 2 y 3)
- «Para ti», celebración y detalle de conexión, chat (burbujas y campo), notificaciones, perfil «Tú» y estados vacío/error/carga con el lenguaje Verbena (pegatinas, bloques noche/lila, filos de tinta). Sin cambios de comportamiento, textos ni `testID`.
- Iconos propios en SVG (`components/iconPaths.ts`) con los mismos nombres; `@expo/vector-icons` deja de importarse (sin dependencias nuevas: `react-native-svg` ya estaba). `durations.base` 260 ms.
- `make check-mobile` ✅ (1293 pruebas); revisión en Chromium emulado. Detalle: [phases/R2](phases/R2-verbena-implementation.md).

## 2026-12-27 · R2 — Verbena en la app (bloque 1)

- Tokens Verbena + Lavanda (mismos nombres semánticos; nuevos `primaryInk`, `onStrong`, `lilac`, `stroke`, sombras de pegatina). Botones, barra inferior flotante, chips, veredictos de Cupido, `PairCard` en polaroid y `ProfileDetailSheet` rediseñada con pestañas de la pareja, chispas y voto desde la ficha ([phases/R2](phases/R2-verbena-implementation.md), [DESIGN_SYSTEM](DESIGN_SYSTEM.md)). Sin dependencias nuevas; sin cambios en la API ni la BD.

## 2026-12-27 · R1 — Propuesta de rediseño UX/UI (prototipo independiente; elegida Verbena + Lavanda)

- `prototypes/redesign/`: prototipo navegable sin dependencias (`npm run dev`), 14 pantallas en 3 direcciones (A Sobremesa, **B Verbena recomendada**, C Nocturna) + capturas reales de la versión actual, comparación, sistema de diseño y documento [PROPUESTA.md](../prototypes/redesign/PROPUESTA.md) ([phases/R1](phases/R1-redesign-proposal.md)). No toca `apps/`, la API ni la BD; fuentes OFL incluidas en el prototipo.

## 2026-12-25 · Fase 13 — Hardening y preparación para beta cerrada (implementada; pendiente de validación; commit `722ae95`)

- Auditoría integral A–D ([phases/13](phases/13-hardening-beta-readiness.md)): sin críticos; 2 altos (B-01, CI roja), 16 medios.
- **B-01** guarda contra la evasión de suspensiones ([ADR 0028](decisions/0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md)): HMAC-SHA-256 versionado (`EVASION_HMAC_KEYS`) del correo normalizado y de `proveedor:sujeto`, ligado por FK a la suspensión, solo si está en vigor al eliminar la cuenta; alta con respuesta idéntica; liberación al revocar; purga; plazo provisional de 180 días **pendiente de validación jurídica**. Migración `0013_hardening` (reversible).
- **B-02** presupuesto de códigos erróneos por origen (20/día) + respaldo por cuenta (60/día); emisión 10/h por correo y 4/h por (correo, IP). **B-03/B-04** `APP_ENV` obligatorio, secreto integrado solo en `test`, MFA admin y límites de tasa no desactivables en staging/producción, sin panel ni `openapi.json` en producción. B-05 (solo tipo de excepción en logs), B-07 (techo de sockets sin autenticar), B-08 (auditoría filtrada por conflicto de interés y casos restringidos).
- Operación: timeouts de PostgreSQL por conexión, `core/jobs.py` con latidos (`jobs` en `/health/ready`), bucles de retención automáticos, índice parcial de entregas push en curso.
- App: cierre de sesión y arranque sin red, reintento de fotos, chat virtualizado (`FlatList` invertida), builds de release sin variables rechazados, textos de permisos, miniaturas en avatares, borrado de notificaciones al eliminar la cuenta, reintento del token del socket.
- QA: E2E de Fases 6 y 7 corregidos, recorrido completo en pytest, guarda de BD de pruebas, `make e2e` y job `e2e` en CI (sin ejecutar en GitHub), `make load-test` con resultados medidos ([infra/load/RESULTS.md](../infra/load/RESULTS.md)).
- Documentación: [DEPLOYMENT](operations/DEPLOYMENT.md), [BACKUP_RESTORE](operations/BACKUP_RESTORE.md) (simulacro real), matriz de preparación y plan de beta. Sin dependencias nuevas.

## 2026-12-25 · Fase 12 — Notificaciones y comunicaciones (implementada; pendiente de validación; commit `c6ee04a`)

- Módulo `notifications` ([ADR 0027](decisions/0027-notificaciones-y-comunicaciones.md), [phases/12](phases/12-notifications.md)), último de la cadena; fachadas de solo lectura `notification_facts.py` en `identity`, `connections`, `chat`, `reputation` y `moderation`. Ningún productor cambia: las filas de los outbox existentes son el outbox (cursor + solape de 2 min + `dedupe_key` única + horizonte de 29 días).
- Catálogo `ntf-cat-1` (16 tipos, 7 categorías) y política `ntf-1` (topes 6/h y 20/día, baja 2/día, gracia de chat 20 s, enfriamiento 3 min, reintentos 30 s–1 h, recibos a los 15 min, retención 180/365 días). «Mi impacto» como resumen diario (18:00 UTC). Nunca bloqueos, descartes, votos, denuncias ni fin de match.
- Centro in-app persistente, preferencias por categoría con `expectedVersion`, horario de silencio con zona IANA, pausa; dispositivos ligados a la sesión (tokens solo como hash y huella); push por el puerto `PushProvider` con adaptador Expo (`httpx` pasa a dependencia de ejecución) y proveedor simulado; `PUSH_PROVIDER=disabled` por defecto, `fake` solo en pruebas, `expo` exige token en staging/producción.
- Migración `0012_notifications`; 12 rutas en `/api/v1` (ninguna crea notificaciones) + estadísticas administrativas agregadas; CLI `make notifications-{process,stats,failures,retry,purge}`.
- App: campana con insignia en las pestañas, centro, preferencias, sección del dispositivo, tarjeta contextual de permiso en «Mensajes», navegación desde push validada por el cliente, baja del dispositivo y vaciado de la bandeja al cerrar sesión. Dependencia nueva: `expo-notifications ~58.1.12` (necesaria para push nativo; con `npx expo install`). Tokens de diseño `iconSizes` y `countBadge`.
- Revisión independiente C: 12 hallazgos (1 alto: avisos de moderación recreados cada mes tras la purga); corregidos con prueba C-01, C-03, C-04, C-05, C-06b, C-08, C-12 y los tamaños de C-09; el resto documentado.
- Pruebas: `tests/notifications` 136/136; suite completa de la API **2380 passed, 0 failed** (1 h 18 min; ejecutada antes de las correcciones de la revisión, que solo tocan `notifications` y la fachada de identidad para notificaciones: esas pruebas se repitieron después, 136/136); app **1273/1273** (107 suites); Chromium emulado **48/48**. **Push real sin probar** (sin credenciales ni *development build*). Sin probar en el iPhone.

## 2026-12-24 · Fase 11 — Recompensas y ventajas de visibilidad (implementada; pendiente de validación; commit `45a5bf4`)

- Dentro de `reputation` ([ADR 0026](decisions/0026-recompensas-y-visibilidad-de-cupidos.md), [phases/11](phases/11-rewards-and-visibility.md)): catálogo `rewards-1` de 5 recompensas ligadas solo al nivel y las insignias de la Fase 10 (permanentes, condicionadas y temporales en UTC); política `rwd-1`. Sin segunda puntuación, monedas, compras, transferencias ni regalos.
- Concesión en `recompute_cupid` (mismo bloqueo y transacción), única por `(cupid, recompensa, ocurrencia)`; congelado ⇒ nada; revocación trazable (`make rewards-revoke`), nunca reconcedida, 90 días de espera tras fraude; caducidad en segundo plano; estado calculado en lectura; motivo general al usuario.
- «Descubrir Cupidos» (pestaña «Ranking»): voluntario (`spotlight_opt_in`), por turnos cada 6 h, topes semanales, descanso entre turnos, diversidad de niveles, filtro en vivo de bloqueos y restricciones, sin fotos ni cifras; no toca motor, Cupido, «Para ti», preferencias ni el orden del ranking. Entrar en la clasificación rota siempre el alias.
- Migración `0011_rewards`; 7 rutas nuevas en `/api/v1` y tipos TS generados; CLI `make rewards-stats`, `rewards-revoke`, `spotlight-rebuild`.
- App: centro de recompensas, detalle, historial, celebración una sola vez (sin push), interruptor «Aparecer en Descubrir Cupidos», sección Descubrir y marcas en la tarjeta pública; solo cuentas con Cupido. Icono `star` añadido. Sin dependencias nuevas.
- Revisión independiente C: 9 hallazgos (ninguno alto); C-01, C-02, C-03, C-04, C-06, C-08, C-09 corregidos con prueba; C-05 y C-07 aceptados y documentados.
- Pruebas: API **2248 passed, 0 failed** (30 min 28 s, código final); app **1199/1199** (102 suites); Chromium emulado **38/38**. Sin probar en el iPhone.

## 2026-12-24 · Fase 10 — Pestaña «Ranking» en la barra inferior (petición del propietario)

- Nueva pestaña «Ranking» (icono trofeo) entre «Mensajes» y «Perfil», solo para cuentas con Cupido; oculta en la demo y sin Cupido. Es la raíz `/reputation` (sin «Atrás»), con «Tu posición» arriba y la clasificación justo después del nivel. Sustituye a la ruta apilada `app/reputation/index.tsx`.
- Pruebas: Jest 1170/1170; E2E emulada 30/30 (comprobación nueva de la pestaña a 320×568). Sin cambios en la API. Sin probar en el iPhone.

## 2026-12-24 · Fase 10 — Reputación, niveles, insignias y ranking de Cupidos (implementada; pendiente de validación; commit `1495890`)

- Módulo `reputation` ([ADR 0025](decisions/0025-reputacion-niveles-insignias-y-ranking.md), [phases/10](phases/10-ranking-levels-badges.md)): reputación calculada en el servidor desde datos de origen (`rep-1`): aciertos = aceptación mutua, conversación recíproca (booleano, nunca se lee el contenido) y feedback voluntario; puntuación conservadora para muestras pequeñas, nunca visible; sin puntos por acción ni penalización por «No encajan».
- 6 niveles con histéresis (descenso tras 14 días sin sostener el nivel; nunca por inactividad); 11 insignias (`badges-1`) únicas, históricas y revocables solo de forma trazable.
- Clasificación voluntaria con alias rotatorio, bandas, posiciones compartidas, mínimo de 5 participantes, ejecuciones cada hora y sin fotos; perfil público de Cupido.
- Feedback privado «¿Te pareció una buena recomendación?» en el detalle de la conexión.
- Antiabuso (`close_contact`, `reciprocal_credit`, `person_concentration`) con revisión humana; congelación con `evaluate` denegado; ledger solo inserción.
- Migración `0010_reputation`; bucle en proceso (`REPUTATION_INTERVAL_SECONDS`); CLI `make reputation-*`; 7 rutas nuevas en `/api/v1` y tipos TS generados.
- App: tarjeta «Mi reputación» en Perfil, pantallas Mi reputación, Insignias, Clasificación y Perfil público de Cupido; solo cuentas (no en la demo).
- Revisión independiente C: 16 hallazgos; corregidos con prueba C-01 (alto: la barra de progreso revelaba requisitos ocultos), C-03, C-05, C-06, C-09, C-10, C-11, C-13, C-15, C-16; el resto documentado o aceptado.
- Pruebas: API **2199 passed, 0 failed** (39 min 32 s); app 1167/1167 (101 suites); Chromium emulado 29/29. `expo-doctor` 19/20 (parches de Expo posteriores al lockfile; preexistente). Sin dependencias nuevas. Sin probar en el iPhone.

## 2026-12-23 · Fase 9 — Chat del iPhone siempre en «Reconectando…»

- Causa probable: el iPhone (React Native) abre el socket con `Origin` = la propia API (`https://TS_HOST:8443`), en contra de lo que suponía el comentario del servidor. `make env` solo añade ese origen desde la Fase 8 y nunca reescribe un `apps/api/.env` existente, así que en un `.env` anterior el socket se rechaza (1008) y la app reintenta sin fin. Los mensajes siguen saliendo por HTTP.
- Solución en la instalación: añadir `"https://TS_HOST:8443"` a `CORS_ORIGINS` y reiniciar la API. No se relaja la comprobación.
- Diagnóstico: la API registra `chat socket refused: origin not in CORS_ORIGINS` con el origen rechazado (nunca contenido ni tokens). `make env` avisa si al `.env` existente le falta ese origen. Comentario del servidor corregido.
- Pruebas: `tests/chat` 123 passed; ruff y mypy limpios. Sin probar en el iPhone.

## 2026-12-23 · Fase 9 — Correcciones durante la validación (iPhone del propietario)

- **Aviso al cerrar sesión** («Cannot update a component (`TabsNavigator`) while rendering `DataSourceProvider`»). Al cambiar de ámbito, el proveedor de datos desecha los repositorios durante el render; el socket del chat avisaba entonces de su estado `stopped` a la pantalla. Ahora `dispose` suelta antes a los suscriptores (`data/realtime/chatRealtime.ts`). Prueba nueva: `chatRealtime.test.ts`.
- **«Demasiadas peticiones seguidas» en Cupido.** La app pedía parejas dos veces por voto (al ocultar la tarjeta y al confirmarse el voto) y el servidor admite 20 peticiones por minuto, así que votando deprisa se llegaba al 429 y se quedaba en la pantalla de error. Ahora pide una vez por voto (solo repone si falta reserva). Ante un 429 al pedir parejas, la app muestra «cargando», espera lo que indica el servidor y vuelve a pedir sola, una vez por cada 429. El límite del servidor no cambia. Pruebas nuevas en `AssignmentScreen.test.tsx` (2): sin la corrección hacía 5 peticiones para 3 votos, con ella 3.
- **`make personas` con una cuenta que aún no es candidata:** ahora se niega antes de crear nada y dice qué falta (Busco pareja, campos del perfil, foto, consentimiento, edad o una medida de moderación), con las mismas reglas del motor. `personas-show` lo indica también. Prueba nueva en `test_people.py` (8 en total).
- Resultados: app 99 suites / 1130 tests; tsc, ESLint y Prettier limpios. API: ruff, formato y mypy (520 ficheros) limpios; `tests/devtools/test_people.py` 8 passed. Sin probar en el iPhone.

## 2026-12-22 · Herramienta de desarrollo — Personas de prueba para tus cuentas (sin cambios en la app ni en la API)

A petición del propietario: sustituir el escenario `mm-escenario-N` por personas con correos legibles que lleguen a sus cuentas de prueba.
- `cupid_api/devtools/people.py` y `make personas / personas-show / personas-clean / escenario-purge` (README, «Personas de prueba»).
  - Dataset `personas`: `maria1@example.com`, `javier1@…`, `elena1@…`; `COUNT` entre 1 y 200; contraseña `SYNTHETIC_PASSWORD`; ambos roles; fotos de la demo.
  - Para cada cuenta de `PARA`: el motor crea sus parejas con estas personas (`seed_one`, preferencias de la cuenta sin relajar). Ellas las respaldan con votos reales (`top_up` + `record_evaluation`; con `on_demand_seeds=0` mientras votan, para que solo reciban esas parejas) y `generate_for_account` abre «Para ti». `INTERESADAS=1`: `decisions.decide` «Me interesa».
  - Después, la generación normal crea las parejas entre ellas para Cupido; ningún voto las toca.
  - Limpieza en cadena: conexiones → votos → denuncias sintéticas → devolución de la exposición semanal a las cuentas reales → cuentas (cascada). Comprobado sobre una copia del escenario antiguo, con match, chat, bloqueo y denuncia incluidos.
- Hallazgo: el tope semanal de exposición (150) es un contador; antes, borrar un dataset dejaba gastada la exposición de las cuentas reales. `personas-clean` / `escenario-purge` la devuelven ahora. El tope no cambia.
- Pruebas: `tests/devtools/test_people.py` (7, PostgreSQL real). Ejecución manual sobre una BD local de prueba con cuentas propias simuladas: 20 personas → 10/10 parejas respaldadas y 10 recomendaciones por cuenta, 190 parejas para Cupido. 50 personas → 18 respaldadas por cuenta, exposición 95/150. Sin probar en el iPhone.

## 2026-12-20 · Fase 9 — Corrección durante la validación: no salir del asistente con el perfil vacío

Detectado por el propietario en el iPhone: con una cuenta nueva, «Guardar y seguir luego» llevaba a las pestañas sin datos (cabecera «, 34», Cupido «no activado» con el modo encendido, actividad sin cargar).
- «Guardar y seguir luego» exige ahora «Lo básico» completo (nombre, fecha, ciudad y, con «Busco pareja», género); si falta algo, se queda en ese paso con sus errores y un aviso. Además guarda esos datos en el perfil (antes solo en el borrador, que las pestañas no leen); el resto del asistente sigue en el borrador.
- Las pestañas comprueban el mínimo del perfil igual que el arranque: sin él, vuelven al asistente.
- Pruebas: 3 del asistente reescritas/añadidas y `tabsGuard.test.tsx` (3). App: 98 suites / 1127 tests OK; lint, formato y tipos limpios. Sin probar en el iPhone ni contra la API real.

## 2026-12-20 · Fase 9 — Chat privado entre matches (pendiente de validación del propietario; commit autorizado)

Detalle: [phases/09](phases/09-private-chat.md) · [ADR 0024](decisions/0024-chat-privado-y-tiempo-real.md) · [contrato e informes](phases/contracts/09-contract.md).

- **Backend: módulo nuevo `chat`, migración `0009_chat`.**
  - Una conversación por match (id del match, FK compuesta), emisor guardado como lado (`low|high`), `seq` por conversación, idempotencia por `clientMessageId`, lectura monótona y contadores de no leídos en la misma transacción; `reconcile_counters`.
  - API `/api/v1/conversations` (lista, resumen, detalle, mensajes con `before`/`after`, enviar, marcar leído); 404 idéntico para terceros, 410 sin motivo sin acceso; política de límites `chat-1`.
  - Texto normalizado (NFC, sin controles ni bidi, sin cuerpos invisibles), máximo 2000 caracteres; nunca en logs.
  - Integración: acceso por `authorize_match` vía `connections.application.chat_access`; `MatchDetail.chat.available` real; denuncias de conversación y mensaje con evidencia `message_snapshot` (solo ese mensaje); bloqueos, restricciones `contact`, suspensión y eliminación de cuenta.
- **Tiempo real:** WebSocket `/api/v1/chat/socket` con autenticación en el primer frame, comprobación de `Origin`, revalidación por operación y antes de entregar, barrido periódico, lector del outbox `connection_events`, señal de identidad tras `revoke_sessions` y oyente de safety tras el commit. Frames en OpenAPI y tipos TS generados. `--ws-max-size 65536` en `make api` y `entrypoint.sh`. `make chat-e2e-db` / `make chat-e2e`.
- **App:** pestaña «Mensajes» con insignia; conversación con separadores de fecha, estados, cola de envío en memoria, reintentos sin duplicados, recuperación tras reconexión, lectura solo al ver; «Enviar mensaje» en el detalle de la conexión; denunciar y bloquear desde el chat; demo con estado vacío.
- **Revisión independiente (D):** 9 hallazgos; D-01 (medio-alto, hueco en la fusión en vivo), D-02, D-03, D-04, D-06 y D-07 corregidos con prueba; D-05 aceptado y documentado; D-08 y D-09 informativos.
- **Pruebas:** `make check` salida 0 → API **2088 passed** (antes 1965), app **1123/1123** (97 suites; antes 1033/89), contratos al día; `make chat-e2e` 32/32; navegador (Chromium emulado, dos cuentas contra la API real) 28/28 (`infra/e2e/phase9_app_browser.js`). Sin Safari real, Expo Go ni dispositivo.
- **Documentación:** README (estado, novedades del servidor, batería M1–M17; la S1–S24 pasa al anexo de phases/08), CLAUDE.md, PRODUCT §6.4, ARCHITECTURE §13, DESIGN_SYSTEM §7.4, PROJECT_TREE, ROADMAP, QUALITY, INDEX (Fase 8 con sus commits `69677b5`, `e64b63c`), ADR 0024.
- **Dependencias nuevas:** ninguna (`websockets` ya venía con `uvicorn[standard]`).

## 2026-12-20 · Fase 8 — Seguridad, bloqueo, denuncias y moderación (validada suficientemente al autorizar la Fase 9; commits `69677b5`, `e64b63c`)

Detalle: [phases/08](phases/08-trust-safety-and-moderation.md) · [ADR 0021](decisions/0021-seguridad-transversal-y-bloqueos.md) · [ADR 0022](decisions/0022-moderacion-denuncias-medidas-y-administracion.md) · [ADR 0023](decisions/0023-publicacion-y-moderacion-de-fotos-y-perfiles.md) · [operación](trust-safety/operations.md) · [normativa](trust-safety/regulatory.md) · [rendimiento](trust-safety/performance.md) · [RELEASE_CHECKLIST](RELEASE_CHECKLIST.md).

- **Backend: módulos nuevos `safety` y `moderation`, migración `0008_trust_safety`.**
  - Política central de autorización entre personas:
    - sin caché y sin N+1;
    - vigencia evaluada al leer;
    - bloqueos consultivos en orden.
  - Bloqueos por manijas (nunca ids de cuenta):
    - idempotentes y sin aviso;
    - terminan el match, cierran la oportunidad, invalidan la pareja y liberan las asignaciones sin voto;
    - desbloquear no restaura nada; enfriamiento de 90 días.
  - Restricciones `publish`, `evaluate`, `discover`, `contact` y `suspension`; la suspensión revoca las sesiones. Se comprueban en rutas y en servicios.
  - Denuncias con catálogo de 13 categorías, topes y señales de abuso, sin sanción automática. El denunciante es seudónimo.
  - Casos agrupados por familia, con estados y prioridades, evidencias con retención, 11 tipos de medida y apelaciones con otro revisor.
  - Roles administrativos solo por CLI. `require_admin` consulta la BD en cada petición; las acciones de alto impacto piden reautenticación; sin MFA responde 503 en staging/producción.
  - Auditoría de solo inserción, encadenada con SHA-256.
- **Fotos y perfiles:**
  - publicación `post_review` (desarrollo) y `pre_review` (obligatoria en staging/producción);
  - estados de moderación nunca visibles para terceros;
  - retención como evidencia sin copias;
  - los textos públicos rechazan enlaces y correos.
- **Integración:** motor, evaluaciones, recomendaciones, matches, fotos firmadas y consentimientos. La eliminación de cuenta borra los bloqueos de la cuenta.
- **Panel `apps/admin`** (servido por la API en `/admin/`, solo en la tailnet):
  - pantallas: resumen, cola, caso, cuenta, apelaciones, fotos bajo demanda, auditoría y estadísticas;
  - CSP estricta, sin `innerHTML`.
- **App:**
  - menú «⋯» en Cupido, «Para ti» y conexiones;
  - hojas de bloquear y denunciar en pasos;
  - Centro de seguridad (bloqueados, normas, consejos, ayuda, mis denuncias, mis medidas y apelación);
  - pantalla de cuenta suspendida;
  - errores de restricción y de texto;
  - aviso de fotos propias no visibles.
- **Herramientas** (`make`): `admin-grant`, `admin-revoke`, `admin-list`, `admin-panel`, `moderation-stats`, `moderation-reconcile`, `moderation-purge`, `moderation-audit-verify`, `safety-stats`, `moderation-seed`, `moderation-scenario`, `moderation-clean` (solo sintéticos), `moderation-bench-db`, `moderation-bench` y `moderation-e2e`.
- **Revisión de seguridad independiente:** 57 pruebas adversariales. Hallazgos D-01..D-07 (tres altos: conflicto de interés del moderador, autoapelación y reinstauración de fotos retiradas), todos corregidos con regresión. E2E real 69/69.
- **Investigación normativa con fuentes:** RGPD, LOPDGDD, DSA, LSSI, menores, App Store y Google Play; verificación de edad; checklist de lanzamiento.
- **Dependencias nuevas:** ninguna.

## 2026-12-19 · Fase 7 — Recomendaciones comunitarias, aceptación mutua y matches reales (pendiente de validación del propietario; commit `1517ca0`)

Detalle: [phases/07](phases/07-recommendations-and-matches.md) · [ADR 0019](decisions/0019-oportunidades-de-conexion-y-recomendaciones.md) · [ADR 0020](decisions/0020-decisiones-matches-y-conexiones.md) · [simulaciones](connections/simulations.md) · [rendimiento](connections/performance.md).

- **Backend (módulo nuevo `connections`, migración `0007_connections`):**
  - oportunidad compartida por pareja y ciclo `supported`, con dos participaciones;
  - generación híbrida: bucle con candado más generación perezosa;
  - topes por persona, prioridad `rec-1`, caducidad de 14 días, memoria de rechazo y revalidación en vivo.
- **Decisiones y matches:**
  - decisiones privadas idempotentes;
  - deshacer, retirar y recuperar, con límites;
  - match atómico en la segunda aceptación, con `UNIQUE(account_low, account_high)`;
  - celebración una vez por persona; finalizar de forma unilateral; `authorize_match` para la Fase 9;
  - atribución `attr-1` y «Mi impacto»;
  - eliminación de cuenta y retirada del consentimiento;
  - fotos firmadas `/media/connections/…`;
  - outbox `connection_events`;
  - CLI `generate`, `expire`, `stats`, `reconcile`, `purge`.
- **Otros módulos:**
  - `matchmaking`: `recommendation_lock` y `connection_hooks`; la asignación a Cupidos omite las parejas bloqueadas;
  - `evaluations`: `support_queries` (`cycle_support`, `supported_pairs(only_unlocked)`, `cupid_supported_pairs`); los ciclos omiten las parejas bloqueadas.
- **App:**
  - «Para ti» real con origen comunitario sin cifras, cola de decisiones en memoria por ámbito, «Deshacer», «Retirar interés» y «Recuperar»;
  - «¡Habéis conectado!» (`MatchMoment`), «Mis conexiones» con detalle y «Finalizar conexión», y «Mi impacto»;
  - la demo no cambia y no hay dependencias nuevas;
  - se retira el texto provisional de la Fase 6 en «Mi actividad».
- **Herramientas (`devtools/connections`):** simulación, escenario del iPhone, semilla, limpieza (solo sintéticas) y benchmark; `make connections-*`; E2E `infra/e2e/phase7_connections.py`. Nunca insertan matches.
- **Seguridad:** revisión D con 99 pruebas adversarias. Corregidos:
  - D-06: la generación omite las parejas bloqueadas;
  - D-01: una cuenta inactiva pausa la recomendación sin cerrarla;
  - D-05: falso positivo de `reconcile`.
- **Pruebas:**
  - `make check`: API 1770 passed, app 998/998;
  - prueba de migración desde `0006` con datos;
  - E2E 83/83;
  - Chromium emulado 25/25;
  - benchmark de 1k a 100k (1M sin ejecutar).
- **Documentación:**
  - ADR 0019 y 0020, contrato e informes 07;
  - ARCHITECTURE §11, PRODUCT (R-REC, R-CONN, R-IMPACT), ROADMAP (numeración 8–14 confirmada), DESIGN_SYSTEM §7.2 y CLAUDE.md (reglas de la Fase 7);
  - README con la batería R1–R20; V1–V21 pasa al anexo de phases/06.

## 2026-12-19 · Fase 6 — Ajuste: «sin parejas» vuelve a buscar solo

- App (Cupido en cuentas): sin parejas, la app vuelve a preguntar al servidor cada 60 s (solo con la pestaña visible y la app en primer plano) y al volver a la pestaña o a la app; añade «deslizar hacia abajo» y el botón «Buscar parejas». Antes había que recargar la app.
- Pruebas: Jest 926/926; Chromium emulado contra la API real 5/5. Detalle en [phases/06](phases/06-community-evaluations.md).

## 2026-12-13 · Fase 6 — Evaluaciones comunitarias, votaciones y respaldo de parejas (pendiente de validación del propietario; sin commit)

Detalle: [phases/06](phases/06-community-evaluations.md) · [ADR 0017](decisions/0017-evaluaciones-comunitarias-y-respaldo.md) · [ADR 0018](decisions/0018-ciclos-de-evaluacion.md) · [simulaciones](evaluations/simulations.md) · [rendimiento](evaluations/performance.md).

- **Backend (`modules/evaluations`, migración `0006_evaluations`):**
  - Voto real sobre asignaciones autorizadas en vivo: idempotente por `operationId`, único por pareja, Cupido y ciclo, inmutable para el Cupido y en una sola transacción con la asignación, el agregado y la actividad.
  - Respaldo comunitario con regla híbrida (mínimos + límite inferior de Wilson), política versionada y registrada con SHA-256 (`sup-1`, preset `small-community`); estados `pending`/`collecting`/`supported`/`not_supported`/`inconclusive`; confianza solo interna.
  - Ciclos de reevaluación por cambios materiales del perfil (huellas, ADR 0018).
  - Antiabuso: límites por minuto y diario, y señales que nunca bloquean solas. Invalidación auditada y conciliación (`replay`).
  - Rutas `POST /cupid/assignments/{id}/evaluation`, `GET /cupid/evaluations/operations/{id}`, `GET /cupid/activity`, `GET /cupid/evaluations`. `preview-skip` retirado.
  - Interfaz de solo lectura para la Fase 7 (`support_queries`).
  - Corrección encontrada por el benchmark: instante del voto monótono por ciclo, con el ciclo bloqueado antes de escribir.
- **`identity`:** `AccountFacts.created_at` (la señal de cuenta nueva ya no lee `accounts` directamente).
- **App:** Cupido real en cuentas con gesto y botones, cola de envío en memoria por ámbito (reintento con el mismo `operationId` solo ante red o 5xx), avance optimista, contadores solo con la confirmación del servidor y «Mi actividad» real. La demo no cambia. Sin dependencias nuevas.
- **Herramientas (`devtools/evaluations`):** simulador, semilla, limpieza selectiva, escenario del iPhone, benchmark; `make evaluations-*`; E2E `infra/e2e/phase6_evaluations.py` y base `cupid_e2e6`. El E2E de la Fase 5 ya no usa `preview-skip`.
- **Seguridad:** revisión D1 con 52 pruebas adversariales; corregidos `extra="forbid"` en la petición de voto y el CHECK `ck_evaluations_pair_needs_assignment`.
- **Pruebas:** `make check` con 1480 passed y app 923/923; E2E 61/61 y 34/34; Chromium emulado 13/13; benchmark hasta 1M votos con conciliación limpia.
- **Documentación:** ADR 0017 y 0018, contrato e informes 06, ARCHITECTURE §10, PRODUCT (R-EVAL), ROADMAP (Fase 6 y numeración de reputación/recompensas en las Fases 10/11, pendiente de confirmar), README con la batería V1–V20 (Q1–Q21 pasa al anexo de phases/05).

## 2026-12-12 · Fase 5 — Motor de emparejamiento y parejas candidatas (pendiente de validación del propietario; commit `2c9f91e`, CI ✅)

Detalle: [phases/05](phases/05-matchmaking-engine.md) · [ADR 0016](decisions/0016-motor-de-emparejamiento-hibrido-acotado.md) · [simulaciones](matchmaking/simulations.md) · [rendimiento](matchmaking/performance.md).

- **Backend (`modules/matchmaking`, migración `0005_matchmaking`):**
  - Índice interno de candidatos sincronizado en la misma transacción (hub `core.account_changes`, oyentes de identity, `reconcile`).
  - Búsqueda recíproca y estricta en una sola consulta PostGIS acotada, con cursor.
  - Generación híbrida acotada: bucle cada 60 s, CLI y reposición bajo demanda, con un solo generador (*advisory lock*).
  - Parejas canónicas `UNIQUE` con invalidación dirigida y reactivación.
  - Asignaciones temporales a Cupidos con topes y exposición por periodo.
  - Revalidación en vivo en cada entrega; fotos solo por URL firmadas ligadas a la asignación.
  - Afinidad interna `aff-1` (nunca en la UI) y chispas solo con datos reales.
  - Rutas `/cupid/assignments*` y `/media/assignments/*`; `preview-skip` es solo de pruebas e imposible en producción.
- **App:**
  - La pestaña Cupido en cuentas muestra parejas reales (`AssignmentScreen`, `apiCupidRepository`, `useAssignmentDeck`), con precarga, renovación de URL y todos los estados.
  - Sin votos en cuentas: «Las valoraciones llegarán pronto» y «Ver otra pareja · prueba, no cuenta».
  - La demo sigue intacta.
- **Herramientas de desarrollo (`devtools/matchmaking`):**
  - Simulador de estrategias A/B/C.
  - Generador sintético con *dry-run*, confirmación, idempotencia, limpieza selectiva por dataset y protección de producción.
  - Escenario de aceptación del iPhone y benchmark sobre PostgreSQL real.
  - Objetivos `make matchmaking-*`, E2E `infra/e2e/phase5_matchmaking.py` y bases `cupid_bench`/`cupid_e2e5` (`infra/postgres/init/02`).
- **Seguridad:** revisión D3 con 4 hallazgos corregidos:
  - limpieza completa al eliminar la cuenta;
  - rechazo de firmas basura sin consultar la BD;
  - la cuenta del Cupido también debe estar activa para servir medios;
  - renovación de URL en la app.

  Además, 16 pruebas adversariales.
- **Rendimiento:**
  - Medido de 100 a 10.000 registrados (y la tanda de 100.000).
  - Corregida una clave foránea sin índice de la Fase 4 (`profile_photos.replaces_photo_id`) que hacía O(fotos²) el borrado de cuentas.
  - No se afirma capacidad no medida.
- **Configuración:** `selection_window` pasa de 60 a 200 y la exploración queda en 0,25, ambas por la simulación. Variables `MATCHMAKING_*` en `.env.example`.
- **Dependencias:** ninguna nueva.
- **Pruebas:**
  - API: de 926 a 1161; app: de 837 a 869 (78 suites).
  - E2E real 33/33 (con reinicio de la API) y Chromium emulado contra la API real.
  - Corregido en la validación: orden estable de las asignaciones abiertas (la pareja visible ya no cambia al recargar).
  - Safari, Expo Go y iPhone pendientes del propietario.
- **Docs:**
  - phases/05, con contrato e informes A, B, C, D1, D2 y D3; ADR 0016; `docs/matchmaking/`.
  - README: Fase 5 en Ubuntu y batería Q1–Q21. La batería P1–P24 pasa al anexo de phases/04.
  - CLAUDE.md, ARCHITECTURE (Fase 5 y §9), PRODUCT, PROJECT_TREE, ROADMAP (Fase 4 ✅), QUALITY e INDEX.

## 2026-12-11 · Fase 4 — Persistencia de perfiles, fotos e integración (pendiente de validación del propietario; commit `3e98ecc`)

Detalle: [phases/04](phases/04-profile-persistence-and-storage.md) · [ADR 0014](decisions/0014-almacenamiento-de-fotos.md) · [ADR 0015](decisions/0015-persistencia-de-perfiles-y-sincronizacion.md) (sustituye a 0010).

- **Backend:**
  - `modules/profiles` en PostgreSQL (`0003_profiles`: PostGIS, 8.132 municipios de GeoNames ES, perfiles, listas, preferencias, borrador) con `/me/*` reales, `expectedVersion`, consentimiento `sensitive_profile_data` para «Busco pareja» y elegibilidad calculada.
  - `modules/photos` (`0004_photos`): reserva idempotente, subida en *streaming*, Pillow → WebP sin metadatos, límite de 6 concurrente, URL firmadas + comprobación en BD, borrado diferido, mantenimiento.
  - `identity` publica `account_facts` y oyentes de ciclo de vida (eliminación de cuenta con ficheros, retirada del consentimiento). **Sandbox `/me` y `X-Dev-User-Id` retirados.**
- **App:**
  - Repositorios `api` por ámbito (las cuentas nunca usan el mock) y roles del servidor.
  - Bienvenida y asistente con consentimiento, `CityField`, fecha de nacimiento de solo lectura, autoguardado, aviso de conflicto e importación del perfil local previo.
  - Subida de fotos con progreso y cancelación, elegibilidad en Perfil, estados vacíos en Cupido y «Para ti»; la insignia DEMO solo aparece en la demo.
- **Seguridad:** revisión D con 10 hallazgos corregidos (consentimiento bajo bloqueo y en el borrador, entradas hostiles ⇒ 422, cuerpos > 256 KiB ⇒ 413, 500 sin datos del usuario en logs, límite de 6 tras sustituciones, sustituciones concurrentes, credenciales solo hacia la API, `dispose()` sin peticiones posteriores). Corregido también en E2E: subida a una foto ajena ⇒ 404 antes de validar cabeceras.
- **Infra:**
  - Volumen `cupii_media`; `make photos-check`, `photos-maintenance`, `backup` y `restore DIR=…` (con modo mixto: BD en Docker + fotos de `make api` en disco); `make api-sandbox` retirado.
  - `infra/e2e/phase4_multidevice.py` y `infra/scripts/{backup,restore}.sh` y `build-localities.py`; `REQUEST_BODY_MAX_BYTES` y ajustes de medios en `.env.example`.
- **Dependencias:** Pillow 13.0.0 (API); datos GeoNames (CC BY 4.0). Ninguna nueva en la app.
- **Pruebas:** API 792 → 926, app 769 → 836 (76 suites); E2E real de API con reinicios; Chromium con dos contextos contra la API real; imagen Docker construida. Safari, Expo Go y dispositivo físico pendientes del propietario.
- **Corrección tras la primera prueba en iPhone:** el registro ya no muestra «No hemos podido cargar tu cuenta.» tras la fecha de nacimiento (los roles del servidor solo se piden con la cuenta sin requisitos pendientes).
- **Docs:** phases/04 (+ contrato e informes A–D), README (Fase 4 en Ubuntu, copias, batería P1–P24; la A1–A27 pasa al anexo de phases/03), CLAUDE.md, ARCHITECTURE (§2 Fase 4, §7, §8), PRODUCT §6.2, PROJECT_TREE, ROADMAP, QUALITY, ADR 0014/0015 (+ anexos), `apps/api/README.md`.

## 2026-12-09 · Fase 3 — Identidad, autenticación y seguridad de acceso (aceptada de forma general el 2026-12-10)

- **Backend:** módulo `identity` persistido en PostgreSQL (migración `0002_identity`, 9 tablas): registro, verificación por código, login, refresh rotatorio con detección de reutilización, logout, recuperación, edad declarada, consentimientos versionados, sesiones, vinculación explícita Apple/Google (validación OIDC con JWKS), eliminación de cuenta, límites de frecuencia, eventos de seguridad sin PII, Mailpit en Compose, CLI `identity-*`. [ADR 0013](decisions/0013-identidad-integrada-en-el-backend.md).
- **App:** acceso, registro, verificación, inicio de sesión, recuperación, requisitos, sesión caducada, cuenta deshabilitada, documentos; «Cuenta y seguridad» (sesiones, contraseña, privacidad, eliminación); `PasswordField`; `Button variant="danger"`; sesión segura (SecureStore / cookie HttpOnly) con renovación *single-flight*; almacenamiento local aislado por cuenta; modo demo separado.
- **Seguridad:** revisión adversarial (175 pruebas) y correcciones F-01 (pre-secuestro), F-03, F-05, F-06, F-09; revisión final independiente E: E-01 (enumeración por el tope de códigos), E-02 (renovación en vuelo tras cerrar sesión), E-03 (fotograma con caché de otra cuenta), E-04 (destinatario en logs SMTP), E-05 (STARTTLS obligatorio), E-06 (recuperación de cuenta sin verificar), E-07 (la demo no llama a la API de identidad).
- **Entorno del servidor:** `make env` (`infra/scripts/dev-env.sh`: `.env` y `apps/api/.env` con secreto aleatorio y CORS de la tailnet, permisos 600, nunca sobrescribe), `make services/api/app/tailnet/tailnet-off/status/stop` (sin borrar volúmenes); Compose lee `apps/api/.env`; Metro solo en `127.0.0.1` y Expo Go por `https://<TS_HOST>` (`EXPO_PACKAGER_PROXY_URL`); retirados `api-auth`, `api-tailnet`, `mobile-tailnet`, `mail-up/down`, `mobile-dev`, `db-down`, `db-logs`, `down`. Pruebas de la API herméticas frente a `apps/api/.env`.
- **Dependencias:** `argon2-cffi`, `pyjwt[crypto]`, `email-validator`, `expo-secure-store`, `expo-apple-authentication`; parches de Expo SDK 58 alineados (`expo install --fix`).
- **Pruebas:** API 792 (0 omitidas), app 768/768, E2E Chromium contra la API real, Docker + Mailpit reales. Safari/Expo Go/Tailscale pendientes del propietario.
- **Docs:** [phases/03](phases/03-identity-and-authentication.md), contrato e informes A–E, README (Tailscale + HTTPS, batería A1–A27), ARCHITECTURE, PRODUCT §6.1, ROADMAP, PROJECT_TREE, QUALITY, DESIGN_SYSTEM §7.1, CLAUDE.md.

## 2026-12-08 · Fase 2E — Refinamiento de la experiencia (pendiente de validación; base `eac792f`)

Detalle: [phases/02E](phases/02E-ux-refinement.md). Decisiones: ADR 0011 y 0012 (nuevos), notas en 0008 y 0009.

- **Safari/táctil:** parche de `react-native-web` 0.21.4 contra la colisión de identificadores de toque (error «Cannot find single active touch»); un arrastre cancelado ya no vota; viewport sin zoom accidental pero sin bloquear el zoom de accesibilidad; campos a 16 px; sin desplazamiento lateral; pie visible al cerrar el teclado; foco visible solo con teclado; estados `aria-*`.
- **Asistente de 6 pasos** (Lo básico, Fotografías, Sobre ti, Preferencias, Preguntas personales, Vista previa). Fecha de nacimiento con selectores Día/Mes/Año (nunca corrige en silencio), «Siguiente» desactivado con línea de ayuda.
- **Sin intenciones sentimentales** en ningún punto (API, contratos, UI, chispas, recomendaciones, completitud). Preferencias: `{ genders, anyGender, ageMin, ageMax, maxDistanceKm }`, deslizadores de edad (18–99) y distancia (5–300 km), todo límite estricto. Migración de claves v1 → v2 sin ampliar límites.
- **Fotos:** selector nativo directo, menú «⋯», editor de encuadre 4:5; original + metadatos `crop`; `PATCH /api/v1/me/photos/{photoId}` (solo sandbox).
- **Contratos:** 94 → 132 casos de validación compartidos.
- **Dependencia nueva:** `patch-package` 8.0.1 (versión exacta, `devDependency`) con `"postinstall": "patch-package"` en `apps/mobile/package.json`; aplica `patches/react-native-web+0.21.4.patch` (corrige la colisión `identifier % 20` de RNW en Safari iOS; ADR 0012). Ninguna otra dependencia nueva.
- **Pruebas (reales):** API 189 → 243; app 397 → 601 (46 suites); `make check` salida 0; expo-doctor 20/20; export web OK; Playwright Chromium emulado 85/85 en 4 tamaños. **No probado:** WebKit/Safari real, Expo Go, selector y cámara nativos, VoiceOver.

## 2026-12-08 · Fase 2 — Revisión técnica final (commit y push autorizados)

Detalle: [phases/02 § Revisión técnica final](phases/02-profiles-and-preferences.md#revisión-técnica-final). Decisiones: ADR 0010 (nuevo), anexo de ADR 0008.

- **Seguridad (D-3):** el sandbox `/api/v1/me/*` queda desactivado por defecto; exige `APP_ENV` explícito `development`/`test` **y** `DEV_SANDBOX_ENABLED=true`; valores ambiguos detienen el arranque; imposible en staging/producción; aviso en el log. Nuevo `make api-sandbox`; `make api-dev` y Compose arrancan sin sandbox.
- **Fotos en web:** limitación documentada (URI `blob:`) con aviso en el gestor de fotos; sin almacenamiento provisional ni dependencias.
- **Generador de contratos:** revisado sin cambios de implementación; 3 pruebas nuevas (rechazos, determinismo, `--check` con archivo desfasado); motivos y criterios de sustitución en ADR 0008.
- **Pruebas:** app 393 → 397; API 167 → 189; Playwright 69/69 en 4 tamaños (emulado).

## 2026-12-08 · Fase 2 — Perfiles, roles y preferencias (pendiente de validación)

Detalle: [phases/02](phases/02-profiles-and-preferences.md). Decisiones: ADR 0008 y 0009.

- **Documentación por fases:** `docs/phases/` (INDEX, un documento por fase, contratos de trabajo), `docs/PROJECT_TREE.md`; QUALITY pasa a estrategia y estado actual (los registros detallados de 1–1C se trasladan a sus fases); ROADMAP enlaza al histórico; CLAUDE.md con el protocolo para trabajar con `/clear`.
- **Contratos:** Python como fuente de verdad → `contracts/openapi.json`, `contracts/profile-catalog.json` → tipos TS generados (`make contracts`, comprobado en CI); 94 casos de validación compartidos por pytest y Jest.
- **API:** módulo `profiles` (dominio, servicio, almacén en memoria); `GET /api/v1/catalog/profile`; `/api/v1/me/*` solo en el sandbox de desarrollo (`X-Dev-User-Id`, nunca en staging/producción); topes anti-abuso en las entradas.
- **Catálogo:** 60 intereses en 12 categorías, 13 opciones de estilo de vida, 10 rasgos, 6 intenciones (nueva: «Ver qué surge»), 4 géneros (privados), 6 preguntas; ids estables.
- **App:**
  - asistente de 7 pasos con borrador (autoguardado y recuperación); solo Cupido completa únicamente el paso 1;
  - edición por secciones con cancelar/guardar y vista previa «así te ven» (sin fecha exacta, género ni preferencias);
  - gestor de fotos (6 máx.; fotos de prueba ficticias o del dispositivo, sin subir nada; principal, mover, sustituir, eliminar);
  - pestaña Perfil con cabecera propia, completitud, «Ver como me ven» y avisos de roles;
  - componentes de formulario reutilizables (`components/form`).
- **Dependencia nueva:** `expo-image-picker` ~58.0.10.
- **Pruebas:** app 174 → 393; API 26 → 167; Playwright 69/69 en 4 tamaños (emulado).

## 2026-12-07 · Fase 1C — Cierre: fotos fotorrealistas y pulido (pendiente de validación)

Sin cambios en el backend ni dependencias nuevas.

- **Fotos:** 26 fotos sintéticas (IA, aportadas por el propietario) de 10 identidades ficticias. Siete ya existían (Álvaro, Diego, Hugo, Javier, Lucía, Nuria, Rocío) y tres son nuevas (Irene, Marcos, Sara).
  - Se optimizaron de 10,0 MB a 4,85 MB en WebP: 1280 px, calidad 68–80, sin EXIF, ≤ 285 KB por foto.
  - El manifiesto guarda dimensiones, foco de la cara y procedencia; `demo-photos:sync` valida dimensiones reales, numeración `01…` y que no haya duplicados ni URL.
  - Javier pasa a 42 años, por coherencia con sus fotos.
- **Datos de demo:**
  - 17 parejas; las 7 primeras tienen fotos en ambas personas.
  - 8 propuestas en «Para ti», 5 de ellas con fotos.
  - La elegibilidad no cambia.
- **Recorte por punto de interés** (`photoCrop.ts`): no deforma, mantiene la cara visible y centra las miniaturas en la cara. La galería tiene indicadores dinámicos y fundido cruzado, monta solo la foto visible y precarga la siguiente.
- **Cupido:**
  - La tarjeta ocupa toda la altura disponible, medida en su contenedor (Safari) y no en la ventana. Las fotos ocupan el 67–85 % de la tarjeta.
  - Conector más pequeño, menos sombras y bordes.
  - Se eliminan los intereses propios de la tarjeta.
- **Sin deshacer en Cupido:** se eliminan el botón, la tecla U, Ctrl/Cmd+Z, `retractEvaluation`, `retractVerdict` y el historial del reducer. Quedan dos botones simétricos. «Para ti» conserva «Deshacer».
- **Nuevo `FlechazoMark`:** corazón sólido, flecha de Cupido con punta y plumas, y destello (ver DESIGN_SYSTEM §8 bis).
  - Nueva animación de unos 700 ms: corazón → flecha que une las fotos → destello → salida. Sin texto de celebración.
- **Chispas:**
  - el orden es intención → aficiones → hábito → objetivo → cercanía;
  - no se repiten;
  - «Viven cerca» sustituye a los km;
  - cada tipo tiene su color e icono.
- **Tutorial:** una sola pantalla con práctica, los dos botones reales y sin deshacer.

## 2026-12-07 · Fase 1C — Refinamiento visual y funcional (pendiente de validación)

El backend no cambia (`apps/api` intacto). No hay dependencias nuevas.

- **Cupido binario:**
  - solo «¡Flechazo!» (derecha) y «No encajan» (izquierda);
  - se eliminan «¿Por qué? (opcional)», «Tengo dudas», «Saltar» y sus estadísticas;
  - deshacer pasa a ser secundario;
  - teclado: → ← y U / Ctrl+Z.
  - Las parejas evaluadas no reaparecen tras recargar. Los datos antiguos de dudas o saltos se ignoran sin convertirse en votos.
- **Símbolo propio de ¡Flechazo!** (`FlechazoMark`): un corazón de dos curvas atravesado por una flecha.
  - Celebración no bloqueante: la flecha recorre un arco entre las dos fotos y estalla en un destello coral/lima/violeta, con el texto «No es un match».
  - Con «reducir movimiento», solo un fundido.
  - Háptica: éxito en ¡Flechazo!, ligera en No encajan.
- **Tarjeta de pareja:**
  - dos fotos grandes con «Nombre, edad» y ciudad;
  - 1–2 intereses propios por persona sin repetir las «Chispas en común»;
  - sin apellidos y sin «Pareja N»;
  - cabecera compacta; cabe sin scroll en 375×667 y 390×664.
- **Perfil individual:**
  - galería con indicadores y navegación por toque;
  - barra superior fija con cerrar, de modo que el botón no tapa el texto;
  - preguntas con tipografía protagonista y menos tarjetas;
  - la distancia solo aparece en Para ti («A unos N km de ti»).
- **Para ti:**
  - foto grande con galería, «N Cupidos creen que encajáis» arriba y nombre abajo;
  - propuestas ordenadas por apoyo;
  - swipe derecha = Me interesa, izquierda = Descartar, con botones equivalentes;
  - aviso con «Deshacer»; «Recuperar» en Revisadas;
  - mensajes naturales; los motivos se derivan de los datos.
- **Mi perfil:** Mi actividad como Cupido (evaluadas, flechazos enviados) · Mis conexiones (recomendaciones recibidas, propuestas que me interesan) · Mis modos · Configuración.
- **Catálogo sintético:** 24 identidades ficticias (22–58 años, 8 ciudades, varias orientaciones e intenciones), 14 pares mutuamente elegibles por escenario y 6 propuestas para «Ana».
  - Manifiesto de fotos (2–4 por identidad: apariencia fija, escenas, prompts y procedencia).
  - `npm run demo-photos:sync`, guía en [DEMO_CATALOG](DEMO_CATALOG.md) y [ADR 0007](decisions/0007-perfiles-sinteticos-e-imagenes.md).
  - **Fotos aún no generadas:** se usa el retrato ilustrado como respaldo.
- **Pruebas:** 140 pruebas móviles en 20 suites (antes 99 en 15). Detalle en [QUALITY](QUALITY.md).

## 2026-12-07 · Fase 1B — Rediseño UX/UI e interacciones locales (pendiente de validación)

Sin cambios en el backend (`apps/api` intacto). Todo sigue siendo local y simulado.

- **Identidad:**
  - colores: violeta de marca, crema, coral («¡Flechazo!») y lima («chispas»);
  - tipografías Bricolage Grotesque y Plus Jakarta Sans;
  - logo «cupii» en el que las dos «i» son dos personas unidas por un arco;
  - tokens ampliados y [docs/DESIGN_SYSTEM.md](DESIGN_SYSTEM.md).
- **Componentes** (`src/components`):
  - AppText, Button, IconButton, Icon, Chip, Card, Logo, ConnectorMark, Portrait;
  - Screen (con `footer` fijo), ScreenHeader, DemoBadge, SimulatedTag, StatTile, ToggleRow, ProfileDetailSheet, TabBar;
  - estados vacío, error y carga.
- **Bienvenida:** eslogan, ilustración de dos personas conectadas, 3 tarjetas de modo y aviso 18+. Tutorial de swipe la primera vez como Cupido, que se puede saltar.
- **Cupido:**
  - una tarjeta doble que se decide como una unidad: derecha = ¡Flechazo!, izquierda = No encajan; «Tengo dudas» y «Saltar» se distinguen; Deshacer restaura tarjeta, contador y motivos;
  - umbral con vuelta en muelle; los mismos resultados con gesto, botones, teclado (← → ↑ ? s z) y ratón;
  - momento «¡Flechazo!», que no es un match; «Chispas en común» y motivos opcionales fieles a los datos;
  - triple bloqueo contra evaluaciones duplicadas.
  - Integración: el par siguiente se ve debajo (inerte y oculto a lectores de pantalla), sin hueco vacío al salir la tarjeta.
- **Para ti:**
  - una tarjeta grande con retrato, «N Cupidos creen que encajáis» y una explicación (no es una probabilidad);
  - intereses compartidos y motivos; navegación entre propuestas; pestaña Revisadas;
  - Me interesa / Descartar en barra fija. Aceptar muestra «Esperando su respuesta», nunca un match.
- **Perfil:** estilo social; dos interruptores de modo independientes y persistentes; «Mi impacto» con actividad local real frente a cifras de ejemplo etiquetadas; las estadísticas de citas se ocultan si no aplican.
- **Navegación:** `TabBar` propia con zonas seguras; nombres cortos Cupido / Para ti / Perfil; sin pestañas vacías. Plantilla `public/index.html` (`viewport-fit=cover`, `100dvh`) para corregir el recorte en Safari de iOS.
- **Datos de demostración:**
  - 12 parejas coherentes geográficamente (incluidas parejas mujer–mujer y hombre–hombre, y parejas con poca afinidad);
  - 6 propuestas en Madrid; perfiles con frase, «Qué busca», plan ideal y preguntas;
  - etiquetas «Demo», «Simulado» y «Ejemplo» más discretas; las guardas de producción no cambian.
- **Persistencia local:** `cupii.roles.v1`, `cupii.activity.v1`, `cupii.onboarding.v1`, `cupii.demo.recommendations.v1`.
- **Dependencias nuevas** (instaladas con `npx expo install` y fijadas por el lockfile; ver ADR 0006):

  | Dependencia | Versión | Para qué |
  |---|---|---|
  | `react-native-gesture-handler` | ~3.3 | Gesto de swipe |
  | `react-native-reanimated` | 4.7.1 | Animaciones en el hilo de UI |
  | `react-native-worklets` | 0.13.0 | Dependencia *peer* obligatoria de Reanimated 4 |
  | `react-native-svg` | 15.16 | Logo, conector y retratos ilustrados |
  | `expo-haptics` | ~58.0 | Respuesta háptica opcional |
  | `expo-asset` | ~58.0 | Requerido por `expo-font` para cargar las fuentes |
  | `@expo-google-fonts/bricolage-grotesque` | ^0.4 | Tipografía de títulos (OFL) |
  | `@expo-google-fonts/plus-jakarta-sans` | ^0.4 | Tipografía de texto (OFL) |
- **Pruebas:** 99 pruebas móviles en 15 suites; antes eran 31 en 8.
  - Las 31 originales se adaptaron a los nuevos textos y componentes, conservando lo que comprueban: roles, guardas, repositorios, contador, aceptación ≠ match, etiquetas de simulación.
  - Se añadieron pruebas de swipe, baraja, deshacer, afinidad, fixtures, tutorial, Para ti, Perfil y componentes.
  - La API mantiene sus 26 pruebas, sin cambios.

## 2026-12-05 · Fase 1 — revisión previa al commit

- Corregido el temporizador abierto en las pruebas Jest (`gcTime` de *mutations* en el cliente de pruebas); la suite ya no se cuelga con `--runInBand`.
- `.gitattributes` (LF) y `COPY --chmod=0755 entrypoint.sh` para compatibilidad con Windows/WSL.
- Clasificación de `npm audit` y registro de pruebas en `docs/QUALITY.md`; instrucciones para WSL 2 + Docker Desktop en el README.

## 2026-12-04 · Fase 1 — Fundamentos técnicos y primera interfaz (pendiente de validación)

- Monorepo: `apps/mobile`, `apps/api`, `infra/`, `docs/`, `Makefile`, CI en `.github/workflows/ci.yml`.
- **Móvil:** Expo SDK 58 (RN 0.88, React 19.3), TypeScript 6 estricto, Expo Router 58, TanStack Query 5, AsyncStorage, `expo-linear-gradient` (avatares sintéticos). ESLint 9 + Prettier 3 + Jest (`jest-expo`) + RNTL 14 (requiere `test-renderer`).
  - Pantallas Bienvenida, Cupido (modalidad A simulada), Recomendaciones y Perfil; navegación inferior filtrada por roles; roles persistidos.
  - Repositorios intercambiables (`mock` / `api`, este último pendiente) con guarda que bloquea datos simulados en producción.
  - Sistema de diseño en `src/design/tokens.ts`; identidad en `src/config/brand.json` (Expo no permite importar `.ts` desde `app.config.ts`).
- **API:** FastAPI 0.165, Pydantic 2.14, SQLAlchemy 2.1 (async, psycopg 3.3), Alembic 1.20, uvicorn 0.55; Ruff 0.17, mypy 2.4 (estricto), pytest 9.2. Gestión con `uv` + `uv.lock`.
  - `/api/v1/health`, `/api/v1/health/ready`, OpenAPI, errores problem+json, `X-Request-ID`, logs JSON, configuración por entorno con guarda de producción, migración `0001_baseline`.
- **Infra:** Docker Compose con PostGIS 16 (`db`) y API (`api`), BD `cupid_test`, puertos ligados a `127.0.0.1`.
- Integración del orquestador: perfiles en dos columnas en la pantalla Cupido, etiquetas de estadísticas sin cortes de palabra y `test_defaults` aislado del entorno.
