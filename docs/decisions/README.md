# Decisiones de arquitectura (ADR)

Formato breve: contexto, decisión, consecuencias. Un archivo por decisión, numerado. No se editan: se sustituyen con un ADR nuevo (en el original solo se añade una nota de estado o un anexo fechado que no cambie la decisión).

| ADR | Título | Estado |
|---|---|---|
| [0001](0001-monolito-modular-y-monorepo.md) | Monolito modular en monorepo | Aceptada |
| [0002](0002-stack-backend-fastapi.md) | Backend Python/FastAPI (frente a NestJS) | Aceptada |
| [0003](0003-stack-movil-expo.md) | Móvil con Expo + Expo Router + TanStack Query | Aceptada |
| [0004](0004-postgresql-fuente-de-verdad.md) | PostgreSQL (PostGIS) como fuente de verdad y pruebas sin SQLite | Aceptada |
| [0005](0005-datos-simulados-intercambiables.md) | Datos simulados detrás de repositorios intercambiables | Aceptada |
| [0006](0006-interaccion-gestos-retratos-y-web.md) | Gestos/animación (RNGH + Reanimated), retratos ilustrados y plantilla web `single` | Aceptada |
| [0007](0007-perfiles-sinteticos-e-imagenes.md) | Perfiles sintéticos, fotos de demostración con respaldo ilustrado y decisión binaria | Aceptada |
| [0008](0008-contratos-openapi-y-tipos-generados.md) | Contratos: Python como fuente de verdad, OpenAPI y tipos TS generados | Aceptada (Fase 2); anexo de revisión 2026-12-08; nota 2E (132 casos) |
| [0009](0009-modelo-de-perfil-privacidad-y-sandbox.md) | Modelo de perfil, separación pública/privada y sandbox de desarrollo | Aceptada (Fase 2); activación del sandbox sustituida por 0010; intenciones y `strict` sustituidos por 0011 |
| [0010](0010-sandbox-con-doble-activacion-explicita.md) | Sandbox de desarrollo con doble activación explícita (corrige D-3) | Aceptada (Fase 2); sustituida por 0015 (sandbox retirado en la Fase 4) |
| [0011](0011-sin-intenciones-y-preferencias-como-limites.md) | Sin intenciones sentimentales y preferencias como límites estrictos | Aceptada (Fase 2E) |
| [0012](0012-recorte-como-metadatos-y-parche-de-react-native-web.md) | Encuadre de fotos como metadatos y parche de react-native-web | Aceptada (Fase 2E) |
| [0013](0013-identidad-integrada-en-el-backend.md) | Identidad y autenticación integradas en el backend (Argon2id, JWT corto + refresh rotatorio, OIDC Apple/Google) | Aceptada (Fase 3) |
| [0014](0014-almacenamiento-de-fotos.md) | Fotos: ficheros locales tras un puerto (S3 después), Pillow sin metadatos, URL firmadas + comprobación en BD, mantenimiento | Aceptada (Fase 4) |
| [0015](0015-persistencia-de-perfiles-y-sincronizacion.md) | Perfiles en PostgreSQL, sandbox retirado, consentimiento para «Busco pareja», municipios locales, sincronización por secciones | Aceptada (Fase 4); sustituye a 0010 |
| [0016](0016-motor-de-emparejamiento-hibrido-acotado.md) | Motor de emparejamiento híbrido y acotado: compatibilidad recíproca en PostgreSQL/PostGIS, asignaciones con TTL y exposición | Aceptada (Fase 5) |
| [0017](0017-evaluaciones-comunitarias-y-respaldo.md) | Evaluaciones comunitarias: voto idempotente, agregados transaccionales y respaldo híbrido (Wilson) con política versionada | Aceptada (Fase 6) |
| [0018](0018-ciclos-de-evaluacion.md) | Ciclos de evaluación: identidad estable de la pareja y reevaluación por cambios materiales | Aceptada (Fase 6) |
| [0019](0019-oportunidades-de-conexion-y-recomendaciones.md) | Oportunidades de conexión compartidas: generación híbrida desde parejas respaldadas, priorización `rec-1`, caducidad y atribución `attr-1` | Aceptada (Fase 7) |
| [0020](0020-decisiones-matches-y-conexiones.md) | Decisiones privadas, deshacer controlado, match atómico y único por pareja, conexiones, eventos, eliminación e impacto | Aceptada (Fase 7) |
| [0021](0021-seguridad-transversal-y-bloqueos.md) | Seguridad transversal: módulo `safety`, política central sin caché, bloqueos personales, restricciones de cuenta y bloqueos consultivos | Aceptada (Fase 8) |
| [0022](0022-moderacion-denuncias-medidas-y-administracion.md) | Denuncias, casos, prioridades, evidencias mínimas, medidas, apelaciones, roles administrativos por CLI, panel y auditoría encadenada | Aceptada (Fase 8) |
| [0023](0023-publicacion-y-moderacion-de-fotos-y-perfiles.md) | Publicación de fotos híbrida (`post_review`/`pre_review`), retirada de fotos y campos, validaciones de texto fiables | Aceptada (Fase 8) |
| [0024](0024-chat-privado-y-tiempo-real.md) | Chat privado entre matches: conversación = match, `seq` por conversación, autorización en vivo, WebSocket con hub en proceso y PostgreSQL como verdad, conservación | Aceptada (Fase 9; pendiente de validación) |
| [0025](0025-reputacion-niveles-insignias-y-ranking.md) | Reputación de Cupidos: señales verificables (`attr-1`, match, conversación recíproca, feedback), puntuación Beta conservadora `rep-1`, niveles con histéresis, insignias `badges-1` y ranking voluntario | Aceptada (Fase 10; pendiente de validación) |
| [0026](0026-recompensas-y-visibilidad-de-cupidos.md) | Recompensas y visibilidad de Cupidos: catálogo `rewards-1` (hoy `rewards-2`, solo nombres, [0031](0031-pestana-logros-y-catalogo-rewards-2.md)) sobre nivel e insignias, concesión en el recálculo, ventanas UTC, revocación trazable, «Descubrir Cupidos» voluntario con rotación y topes (`rwd-1`), sin economía interna | Aceptada (Fase 11; pendiente de validación) |
| [0027](0027-notificaciones-y-comunicaciones.md) | Notificaciones: módulo `notifications` al final de la cadena, captura idempotente de los outbox existentes (sin segundo bus), catálogo `ntf-cat-1`, política `ntf-1`, centro in-app, preferencias, dispositivos ligados a la sesión, push por puerto (Expo/simulado; desactivado sin credenciales), contenido genérico por defecto | Aceptada (Fase 12; pendiente de validación) |
| [0028](0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md) | Endurecimiento para la beta: `APP_ENV` obligatorio sin respaldo inseguro, guarda contra la evasión de suspensiones (HMAC versionado ligado a la restricción; plazo provisional pendiente de revisión jurídica), presupuesto de códigos por origen, guardas de PostgreSQL | Aceptada (Fase 13; pendiente de validación) |
| [0031](0031-pestana-logros-y-catalogo-rewards-2.md) | Pestaña «Logros» (alternativa A · «Tu camino»): catálogo `rewards-2` (solo nombres: «Marco de nivel», «Temporada en Descubrir», «Promesa de Cupido»), «Calidad: …» en lugar de «Sello: …», «Descubrir» como pestaña de la clasificación y celebración única con detección local de nivel e insignias | Propuesta (R3; pendiente de validación) |
| [0034](0034-mfa-administrativa-totp.md) | MFA administrativa TOTP: secreto cifrado AES-GCM con clave propia, alta solo por CLI, códigos de recuperación, sesión elevada; sustituye al 503 en staging/producción | Aceptada (Fase 15; pendiente de validación) |
| [0035](0035-moderacion-mod-2-justificacion-y-escaner.md) | Moderación `mod-2`: categorías graves (suplantación, extorsión, contenido íntimo no consentido, explotación infantil), justificación interna obligatoria, objetivos de tiempo provisionales `sla-1`, puerto de escaneo desactivado | Aceptada (Fase 15; pendiente de validación) |
| [0036](0036-privacidad-exportacion-contactos-y-eliminacion-web.md) | Privacidad: exportación de datos (`privacy`), historial de consentimientos con contexto, contactos configurables, páginas públicas, eliminación desde la web con código y recibos, bloqueo de edad | Aceptada (Fase 15; pendiente de validación y revisión jurídica) |
