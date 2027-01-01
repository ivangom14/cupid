# Fase 15 — Preparación para producción: confianza, edad, privacidad y eliminación de cuentas

Estado: ✅ 🧪 **Cerrada técnicamente (2027-01-01: validación final y batería técnica P1–P23); pendiente la validación manual, en dispositivo (P19) y jurídica (P20); no apta para publicar** · Inicio: 2026-12-31 · Commit: cierre autorizado por el propietario el 2027-01-01 (sin PR, merge ni despliegue).

Encargo del propietario (2026-12-31): preparar cupii para operar con usuarios reales y, más adelante, publicar en App Store y Google Play. Cuatro bloques: **A** moderación y protección, **B** edad, **C** privacidad y cumplimiento, **D** eliminación completa de cuentas, más la matriz de requisitos de las tiendas. La antigua «Fase 15 — Beta privada y publicación» pasa a ser la **Fase 16** y **no se empieza**.

Restricciones del encargo: sin commit/push/PR/merge/despliegue; sin contratar servicios ni activar proveedores de pago; sin correos, SMS ni push reales; sin enviar fotos, mensajes ni datos personales a servicios externos; sin inventar datos empresariales ni legales; sin marcar como cumplido lo que necesita validación externa.

## Bloque 0 — Auditoría inicial (terminada, 2026-12-31)

Fuente: lectura del código (cuatro subagentes de solo lectura y el orquestador), no de la documentación. Rama `claude/cupii-fase-1-dev-n21oq8`, árbol limpio en `faeb053` (cierre de la Fase 14). Las rutas son relativas a `apps/api/src/cupid_api/modules/` salvo indicación.

### Discrepancias documentación ↔ código encontradas
- `moderation/application/reports.py:244`: el comentario dice que `message` y `conversation` son «reservados (404)»; el código ya los admite (Fase 9).
- `identity/application/service.py:916-922`: `birth_date_locked` dice «solo lo corrige soporte», pero **no existe** ninguna vía (CLI, panel ni API) para corregirla.
- `apps/mobile/src/features/auth/AccountDisabledScreen.tsx:15`: remite al «soporte de cupii» sin dar ningún canal.
- README «No existe todavía» es exacto: sin exportación de datos, sin MFA administrativa y sin verificación de edad.

### Tabla de auditoría

| Área | Estado actual (real) | Carencias | Riesgo | Acción propuesta |
|---|---|---|---|---|
| **Denuncias** | 7 objetivos por manija, nunca por id de cuenta (`assignment_member`, `recommendation`, `match`, `photo`, `profile`, `message`, `conversation`). 13 categorías con prioridad 0–3 (`moderation/domain/categories.py`, versión `mod-1`). Texto opcional ≤ 1000. Idempotencia por `operationId`, deduplicación 24 h, límites 5/min y 20/día (+10/día críticas). Acuse sin resultado. Denunciante seudónimo. Casos con 7 estados, prioridad que nunca baja, asignación con conflicto de interés, historial `moderation_case_events` y auditoría encadenada SHA-256. | Faltan **suplantación**, **contenido sexual no consentido**, **explotación sexual infantil** y **extorsión** como categorías propias. Solo `underage` es un caso restringido. Catálogo fijo en el código (configurable solo cambiando la versión). | Medio: los casos más graves llegan en categorías genéricas (`sexual_content`, `fake_profile`) sin prioridad 0 ni restricción. | Catálogo `mod-2`: cuatro categorías nuevas con prioridad 0/1 y restricción para CSAE y NCII; migración de las restricciones `CHECK`; la app lee el catálogo del servidor. |
| **Bloqueos** | Aplicados en el servidor en todas las superficies revisadas: motor (SQL `not_blocked`), asignaciones de Cupido, evaluaciones, «Para ti», decisiones, matches (`ended/safety`), chat HTTP y WebSocket (410), notificaciones revalidadas antes de enviar, ranking, «Descubrir», perfil público de Cupido y fotos firmadas (revalidación en cada petición). Lista y desbloqueo en API y app; desbloquear no restaura nada (90 días de enfriamiento). | (1) El enfriamiento no se aplica a asignaciones ni al ranking. (2) Al eliminar una cuenta se borran sus bloqueos: si B se da de baja y vuelve con el mismo correo, A deja de estar protegido. | (2) Medio. La regla de CLAUDE.md prohíbe guardas por bloqueos ordinarios: requiere **decisión del propietario**. (1) Bajo. | Documentar (2) como riesgo con alternativas; no se implementa sin aprobación. (1) Se mantiene (desbloquear es una decisión del propio usuario). |
| **Moderación de fotografías** | Estados `not_reviewed/approved/rejected/restricted/removed/needs_review`; `pre_review` obligatorio en staging/producción (arranque falla si no); cola de revisión en el panel; los estados no visibles nunca se sirven a terceros; ficheros WebP sin metadatos. | Sin puerto de clasificación automática (desnudos, violencia, CSAM). La decisión de revisión no exige motivo. | Medio: todo depende de revisión humana (aceptable en beta pequeña con `pre_review`). | Puerto `ContentScanner` desacoplado (`disabled` por defecto, `fake` solo en `test`): una foto marcada pasa a `needs_review` y entra en la cola de revisión de fotos (implementado así: **no** abre un caso del sistema). **Sin proveedor real** (requiere autorización y EIPD). |
| **Moderación de mensajes** | Denuncia de un mensaje o una conversación con instantánea solo del mensaje (`message_snapshot`). Bio/ocupación sin enlaces ni correos. | Sin filtro de texto (acoso, odio, spam) en chat ni perfil. | Medio. | El mismo puerto para texto (`classify_text`), aplicado solo a textos públicos del perfil; **no** al chat sin decisión (privacidad de las comunicaciones; ADR). |
| **Administración** | Panel `/admin/` (SPA estática con CSP estricta), roles `moderator/supervisor/admin` solo por CLI, `require_admin` consulta la BD en cada petición, reautenticación de 15 min para alto impacto, denegaciones auditadas, conflicto de interés, sin exportaciones; panel prohibido en producción. | **Sin MFA** ⇒ API admin 503 en staging/producción: **no se puede moderar fuera de desarrollo**. Medidas sin justificación interna obligatoria (solo `reason_code`). Sin indicadores de antigüedad ni de casos retrasados. La ficha de cuenta no muestra denuncias previas ni bloqueos. | **Alto (bloqueante)**. | TOTP (RFC 6238, implementación de `cryptography`), secreto cifrado AES-GCM con clave propia, alta solo por CLI, códigos de recuperación, sesión elevada; justificación obligatoria en medidas, revocaciones y resoluciones; objetivos de tiempo por prioridad (provisionales) y «retrasado» en la cola; ficha con recuentos de denuncias/medidas/bloqueos. |
| **Restricción de edad** | Edad declarada 18+ validada solo en el servidor (fecha UTC del servidor, 29-feb correcto); la fecha no se puede cambiar (409); edad pública sin fecha exacta; todos los métodos de alta exigen la declaración; caso restringido `underage` con medida preventiva `restrict_contact` ≤ 72 h. | Tras un rechazo por edad se puede reintentar al momento con otra fecha. No hay vía de corrección por soporte. `verified` nunca se usa (correcto). Sin verificación real. | Alto (tiendas y DSA art. 28: la autodeclaración no se considera suficiente). | Bloqueo de la declaración tras un intento de menor (la cuenta solo puede eliminarse); corrección auditada por CLI con motivo; estudio comparado de verificación y puerto abstracto documentado; procedimiento de menores. |
| **Privacidad y consentimientos** | `consent_records` solo inserción con versión y fecha; 5 documentos (3 obligatorios, 2 opcionales); retirada de `sensitive_profile_data` con efectos reales (perfil, motor, conexiones). | Sin historial consultable por el usuario; sin contexto (origen) en los registros; textos legales de una línea; **sin exportación (acceso/portabilidad)**; sin inventario de datos, política de conservación consolidada, EIPD ni inventario de proveedores; sin canal de contacto. | **Alto (bloqueante)**. | Historial con contexto; exportación JSON por módulo (`privacy`); borradores completos de privacidad, términos y normas con campos pendientes; inventario, conservación, proveedores, EIPD preliminar; contactos configurables y visibles. |
| **Eliminación de cuentas** | En la app (contraseña o sesión reciente), inmediata, transaccional, oyentes en 10 módulos, ficheros de fotos borrados tras el commit con reintento, sesiones revocadas, tokens rechazados al instante, guarda contra evasión. | **Sin vía web** (requisito de Google Play). Sin seguimiento del estado. Una cuenta deshabilitada no puede eliminarse. La pantalla no menciona chats, matches ni evaluaciones. | **Alto (bloqueante para Google Play)**. | Página pública `/cuenta/eliminar` con verificación por código (correo o teléfono), respuesta sin enumeración, recibo con estado (`completed` / `storage_pending`) sin datos personales; textos de la app completos. |
| **Requisitos Apple** | Ver [store-requirements.md](../trust-safety/store-requirements.md). Denuncia, bloqueo, filtrado previo de fotos y eliminación en la app existen. | Contacto publicado, textos legales, riesgo 1.2 («hot-or-not»: votación de Cupidos), 4.3(b) diferenciación, 5.1.2(i) consentimiento para IA de terceros (frases), cuenta de revisión (las cuentas de prueba no existen en producción), clasificación 18+. | Alto. | Implementar lo técnico; documentar lo declarativo y las decisiones del propietario. |
| **Requisitos Google** | Ídem. | URL web de eliminación, página de normas CSAE y contacto de seguridad infantil, «Restrict Minor Access», Data safety, acceso para revisión. | Alto. | Página web de eliminación y de normas de seguridad infantil (URL estables bajo la API); el resto, declaraciones del propietario. |

## Diseño técnico (resumen; detalle en los ADR 0034–0036)

- **Sin módulos ni servicios nuevos fuera del monolito.** Un módulo nuevo `privacy` (último de la cadena, como `notifications`): solo lee a los demás por `*/application/privacy_facts.py`; nadie lo importa.
- **MFA administrativa** (ADR 0034) en `moderation` + `identity`: TOTP con `cryptography.hazmat.primitives.twofactor.totp` (sin dependencias nuevas), secreto cifrado AES-256-GCM con `ADMIN_MFA_ENCRYPTION_KEY` (independiente de los demás secretos; obligatorio en staging/producción), alta y baja **solo por CLI**, 10 códigos de recuperación (SHA-256 de 80 bits aleatorios), anti-repetición por paso, elevación por sesión (`auth_sessions.mfa_verified_at`), vigencia 12 h y paso adicional para alto impacto. `ADMIN_MFA_ENFORCED_ENVS` deja de responder 503 cuando la cuenta tiene MFA y la sesión está elevada.
- **Moderación `mod-2`** (ADR 0035): categorías nuevas, justificación interna obligatoria (10–1000 caracteres, nunca en la auditoría ni para el usuario), objetivos de tiempo provisionales por prioridad, puerto `ContentScanner`.
- **Edad**: bloqueo tras intento de menor y corrección por CLI auditada.
- **Privacidad** (ADR 0036): historial de consentimientos con contexto, exportación, contactos públicos configurables, páginas públicas (`/legal/*`, `/cuenta/eliminar`) servidas por la API como ficheros estáticos de `apps/public-web/` (CSP estricta, sin JS de terceros).
- **Eliminación web**: `POST /api/v1/account-deletion/requests` → código por correo o SMS (si la cuenta existe; respuesta idéntica siempre) → `POST …/confirm` ejecuta **el mismo** `delete_account` que la app → recibo con token aleatorio (solo su hash en BD) para consultar el estado; recibos purgados a los 30 días.

## Plan de implementación
1. Migración común `0019` (orquestador) y contrato de subagentes ([contrato 15](contracts/15-contract.md)).
2. Subagentes en paralelo con archivos exclusivos: **A** moderación + panel + escáner; **B** identidad (MFA, edad, consentimientos, eliminación web, contactos); **C** exportación (`privacy`); después **D** app móvil + páginas web; **E** documentación jurídica y de cumplimiento.
3. Integración, contratos, `make check`, E2E, revisión de seguridad (QA), documentación viva e informe final.

## Funcionalidades implementadas

Subagentes Sonnet con archivos exclusivos ([contrato 15](contracts/15-contract.md)): **A** moderación y MFA · **B** identidad, edad, eliminación web, contactos, escáner · **C** exportación · **D** app y página web · **E** documentación jurídica · revisión de seguridad independiente (solo lectura) · investigación de tiendas.

### Bloque A — Moderación y protección
| Elemento | Estado | Detalle |
|---|---|---|
| Categorías `mod-2` | ✅ 🧪 | `impersonation` P1; `extortion` P0; `non_consensual_intimate` P0 restringida (familia `intimate`); `child_sexual_exploitation` P0 restringida (familia `minor`). Medida preventiva `restrict_contact` ≤ 72 h en todo P0. La app las ofrece según el objetivo. |
| Contenido CSAE retenido | ✅ 🧪 | Fotos y mensajes de casos o denuncias CSAE: `403 evidence_withheld` (auditado) para todos, también en la cola de fotos; la retirada se hace sin ver (`subjectPhotoId`). |
| Justificación interna | ✅ 🧪 | Obligatoria en medidas (`justification`) y resoluciones (`resolutionJustification`), 10–1000; nunca en auditoría, usuario, logs ni exportación; se purga con las notas. |
| Objetivos `sla-1` | ✅ 🧪 (provisionales) | `ageHours`, `dueAt`, `overdue`, filtro `overdue=true`, `overdueByPriority`; badge «Retrasado» en el panel. |
| Ficha de cuenta | ✅ 🧪 | Recuentos de denuncias recibidas por categoría, hechas, bloqueos hechos/recibidos (nunca las otras personas); medidas restringidas ocultas sin permiso. |
| MFA TOTP | ✅ 🧪 | ADR 0034; CLI `mfa-enroll/reset/status`; `/admin/mfa/{status,verify,recovery}`; panel con pantalla de código. Factor y códigos se borran al eliminar la cuenta. |
| Puerto de escaneo | ✅ 🧪 (sin proveedor) | `core/content_scan`; foto marcada o error ⇒ `needs_review` (fallo cerrado). `scan_text` sin uso. |
| Bloqueos | ✅ (auditoría) | Aplicados en el servidor en todas las superficies; sin cambios de código. Riesgo pendiente de decisión: los bloqueos se borran si la persona bloqueada elimina su cuenta y vuelve. |
| Procedimientos | 📄 | [procedures.md](../trust-safety/procedures.md) (8 tipos de incidente; lo jurídico, marcado). |
| Contacto de seguridad | ✅ 🧪 / ⏳ datos | `GET /legal/contacts`; centro de seguridad, cuenta deshabilitada y páginas públicas; producción no arranca sin contactos. |

### Bloque B — Edad
| Elemento | Estado | Detalle |
|---|---|---|
| Validación en servidor y fecha inmutable | ✅ 🧪 (existía) | `identity/domain/age.py`; 409 `birth_date_locked`. |
| Bloqueo tras intento de menor | ✅ 🧪 | `age_rejected_at`; 403 `age_declaration_locked`; la app envía la fecha (antes solo la rechazaba en local) y muestra una pantalla de bloqueo con «Eliminar cuenta» / «Cerrar sesión». |
| Corrección por soporte | ✅ 🧪 | `make identity-correct-birth-date` (simulacro por defecto, auditado sin fechas; menor ⇒ cuenta deshabilitada; `UNLOCK_AGE=1`). |
| Verificación de edad | 📄 | Estudio y recomendación en [age-verification.md](../trust-safety/age-verification.md); nada contratado. |
| Procedimiento de menores | 📄 + ✅ | Integrado con `underage` (caso restringido) y la guarda de evasión (solo con suspensión). |

### Bloque C — Privacidad
| Elemento | Estado | Detalle |
|---|---|---|
| Historial de consentimientos | ✅ 🧪 | `GET /account/consents/history`, contexto en cada registro; pantalla en Cuenta → Privacidad. |
| Exportación de datos | ✅ 🧪 (web) | `POST /account/data-export` (`export-1`, 11 secciones); en nativo la app remite a la web (faltan `expo-sharing`/`expo-file-system`, no se añaden dependencias). |
| Documentación | 📄 | [docs/privacy/](../privacy/README.md): inventario, art. 9, conservación, derechos, proveedores, EIPD preliminar. |
| Textos públicos | 📄 borrador | `apps/public-web/legal/{privacidad,terminos,normas,seguridad-infantil}/` con `[PENDIENTE]`. |

### Bloque D — Eliminación
| Elemento | Estado | Detalle |
|---|---|---|
| App | ✅ 🧪 | Consecuencias completas (incluido que las conversaciones se borran también para la otra persona), comprobante y estado; corregido un fallo previo (`AccountGate` redirigía y no se veía la confirmación). |
| Web | ✅ 🧪 + navegador real local | `/cuenta/eliminar/`: código por correo o SMS, recibo, consulta de estado; mismo núcleo que la app; cuentas deshabilitadas o suspendidas incluidas (con guarda de evasión). |
| Ficheros | ✅ 🧪 (existía) | Directorio completo por clave (original y variantes) tras el commit, con reintento; el recibo refleja `storage_pending`. Copias de seguridad: sin purga automática (documentado). |

## Módulos y archivos relevantes
- Migración `apps/api/migrations/versions/0019_production_readiness.py`; configuración `core/config.py` (MFA, contactos, páginas, escáner); `tests/conftest.py` (valores de prueba).
- `modules/moderation/` (mfa, withholding, justification, service_levels, categories, accounts, panel), `apps/admin/`.
- `modules/identity/` (web_deletion, age_support, history, lifecycle con sondas), `modules/photos/` (escáner, sonda), `core/content_scan/`, `core/public_pages.py`.
- `modules/privacy/` y `modules/*/application/privacy_facts.py`; `modules/safety/application/moderation_facts.py`.
- `apps/mobile/src/` (legal, account, auth, safety, session), `apps/public-web/`.
- Documentación: [docs/privacy/](../privacy/README.md), [procedures.md](../trust-safety/procedures.md), [age-verification.md](../trust-safety/age-verification.md), [store-requirements.md](../trust-safety/store-requirements.md), [RELEASE_CHECKLIST](../RELEASE_CHECKLIST.md), ADR 0034–0036.

## Cambios en contratos de API
Nuevos: `GET /account/consents/history`, `GET /legal/contacts`, `POST /account/data-export`, `POST /account-deletion/{requests,confirm,status}`, `GET /admin/mfa/status`, `POST /admin/mfa/{verify,recovery}`; `Account.ageDeclarationLocked`, `AccountDeleted.receiptToken`, `LegalDocument.url`; campos `justification`/`resolutionJustification` y SLA en la API admin; errores `age_declaration_locked`, `invalid_code`, `admin_mfa_required`, `admin_mfa_not_enrolled`, `mfa_locked`, `evidence_withheld`. Contratos regenerados (`make contracts-check` ✅).

## Cambios en el modelo de datos
`0019`: `CHECK` de categorías (`moderation_reports`, `moderation_cases`); `moderation_actions.justification`, `moderation_cases.resolution_justification`; `admin_mfa_factors`, `admin_mfa_recovery_codes`, `admin_mfa_sessions`; `accounts.age_rejected_at`; `consent_records.context`; finalidad `delete_account` en `email_challenges`/`phone_challenges`; `account_deletion_receipts`. Reversible (la bajada se niega a reescribir filas `mod-2`).

## Dependencias nuevas
Ninguna (TOTP y AES-GCM con `cryptography`, ya presente vía `pyjwt[crypto]`).

## Revisión de seguridad (independiente, solo lectura)
Sin hallazgos críticos. Corregidos por el orquestador con prueba de regresión: (M) medidas de categorías restringidas visibles para moderadores en la ficha de cuenta; (B) revisión de fotos con denuncias restringidas sin permiso; (B) factor MFA conservado tras eliminar la cuenta. Documentados: bloqueo de edad eludible eliminando y volviendo a registrarse (ADR 0036); la página web aún no existía en el momento de la revisión (ya creada y probada).

## Validación final (2027-01-01)

El propietario pidió repetir todo antes de aceptar la fase, revisar siete riesgos técnicos y una segunda revisión de seguridad independiente. Sin commit ni push.

### Segunda revisión de seguridad (independiente, solo lectura)
Sin hallazgos críticos. Corregido, con prueba de regresión:

| Sev. | Hallazgo | Corrección |
|---|---|---|
| Alta | La imagen Docker no incluía `apps/public-web`: en un despliegue, `/cuenta/eliminar/` y `/legal/*` darían 404 (requisito de Google Play) | `Dockerfile` copia las páginas desde el contexto de compilación `publicweb` (`docker-compose.yml` `additional_contexts`, CI `--build-context`); `PUBLIC_PAGES_DIR=/app/public-web`; staging y producción **no arrancan** si las páginas están activadas y faltan (`test_deployed_app_refuses_to_start_without_the_pages`). **`docker build` no ejecutado aquí** (no hay Docker en el entorno): lo comprobará la CI |
| Media | Un moderador sin permiso de casos restringidos podía aprobar una foto denunciada como contenido íntimo no consentido (o de menores) sin poder verla; la cola le mostraba `withheld` | `review_photo` aplica la misma restricción que la vista (404); la cola no lista esas fotos a quien no puede verlas (`test_a_photo_reported_as_intimate_is_decided_only_by_supervisors`) |
| Baja | `.env.example` sin las variables de la Fase 15 y con el aviso del 503 ya retirado | Documentadas sin valores reales (MFA, contactos, páginas, escáner) |
| Baja | El comprobante de eliminación mostraba `storage_pending` mientras una foto estaba retenida como evidencia: delataba un caso a su sujeto | Las sondas ya no cuentan las fotos retenidas; los textos de «Qué se conserva» ya avisan de la conservación de pruebas de denuncias (`test_held_evidence_is_not_reported_as_pending_cleanup`) |
| Baja | El bloqueo de MFA (15 min) no escalaba: ~480 intentos al día con una contraseña robada | Cada bloqueo en 24 h dobla la duración (15, 30, 60 min… hasta 24 h) (`test_repeated_locks_within_a_day_escalate`) |
| Info | La exportación fechaba el fin de un match hecho por la otra persona (ADR 0020) | `endedAt` solo si el fin fue del solicitante (`test_an_ending_by_the_other_person_is_not_dated`) |

Documentado sin cambio de código (info): confirmar la eliminación web no es idempotente (si se pierde la respuesta, el reintento da `invalid_code` y el comprobante no se recupera, aunque la cuenta queda eliminada; si había correo, llega la confirmación por correo); los SMS de eliminación tienen su propio presupuesto por número, aparte del de acceso (el tope global diario los acota); posible diferencia de tiempo mínima entre identificadores existentes y no existentes en la solicitud web (no medida; estado y cuerpo idénticos).

### Riesgos técnicos pendientes
Ninguno se marca como resuelto si depende de una decisión jurídica o empresarial.

| # | Riesgo | Estado real | Alternativas | Recomendación técnica | Decide |
|---|---|---|---|---|---|
| 1 | Elusión del bloqueo de edad eliminando la cuenta y registrándose de nuevo | **Abierto** (documentado en ADR 0036). La marca `age_rejected_at` muere con la cuenta | (a) guardar al eliminar un HMAC del correo/teléfono ligado al intento de menor durante un plazo (como la guarda de evasión, ADR 0028); (b) verificación de edad solo ante señales de riesgo; (c) verificación de edad para todos | (a) + (b): bajo coste y sin documentos; exige base jurídica y plazo para tratar un dato de un posible menor | Propietario + jurídico |
| 2 | Bloqueos frente a quien elimina su cuenta y vuelve | **Abierto**. CLAUDE.md prohíbe hoy guardas para bloqueos ordinarios | (a) HMAC del correo/teléfono del bloqueado, consultado al registrarse para restaurar el bloqueo en silencio; (b) solo cuando hubo denuncia además del bloqueo; (c) no hacer nada (riesgo aceptado) | (b): proporcional y trazable; (a) conserva datos de personas sin infracción | Propietario + jurídico |
| 3 | Tokens push en claro en `notification_devices.token` | **Abierto, no bloqueante hoy**: `PUSH_PROVIDER=disabled`, nunca salen de la API ni de la BD; `token_hash` ya sirve para deduplicar | (a) cifrado AES-GCM por columna con clave propia versionada (mismo patrón que la MFA, ADR 0034); (b) cifrado del disco o de la instancia gestionada | (a) antes de activar push (Fase 16), junto con EAS/APNs/FCM; migración de datos en claro a cifrados | Técnico (sin decisión jurídica); ligado a contratar push |
| 4 | Purgas automáticas de mensajes, matches, votos y casos | **Abierto**: sin política de conservación aprobada no se borra nada (CLAUDE.md, Fase 9). Plazos propuestos en [retention-policy](../privacy/retention-policy.md), todos provisionales | Purga por antigüedad tras el fin del match o la eliminación; anonimización de votos en lugar de borrado; conservación reforzada de casos graves | Implementar los trabajos de purga (patrón `ops/retention`) **después** de aprobar los plazos | Jurídico + propietario |
| 5 | Copias cifradas y restauración | **Abierto**: scripts manuales sin cifrado; simulacro solo en desarrollo (Fase 13) | Ver [BACKUP_RESTORE §Pendiente](../operations/BACKUP_RESTORE.md#pendiente-antes-del-lanzamiento-fase-15-revisión-final): cifrado en el cliente con `age`/GPG, almacenamiento cifrado, servicio gestionado; volver a aplicar eliminaciones tras restaurar | `age` + destino cifrado fuera del servidor; retención de copias acotada y escrita en la política | Propietario (proveedor) + jurídico (plazo) |
| 6 | Eliminación web para cuentas solo Apple/Google | **Acotado**: Apple/Google están ocultos en la app y solo funcionan con `APPLE_CLIENT_IDS`/`GOOGLE_CLIENT_IDS` (vacíos por defecto). Una cuenta OIDC guarda como verificado el correo del proveedor (también el de retransmisión de Apple), así que **puede** eliminarse por la web con ese correo. Hueco real: cuentas OIDC sin correo del proveedor | (a) iniciar sesión con Apple/Google en la página web y eliminar; (b) vía de soporte con comprobación por la app; (c) exigir correo o teléfono al dar de alta por OIDC | Antes de reactivar Apple/Google: (c) o (a). Mientras sigan ocultos, no hay cuentas afectadas en un despliegue nuevo | Propietario (reactivación de proveedores) |
| 7 | Resultado del escáner en la moderación | **Parcial**: una foto marcada (o con error del escáner) queda `needs_review`, invisible para terceros, y entra en la cola de revisión de fotos del panel. **No** abre un caso: los casos nacen de denuncias con denunciante (ADR 0022) | (a) un caso del sistema con denunciante nulo o seudónimo del sistema (migración + cambio de ADR 0022); (b) prioridad y etiqueta «marcada por el escáner» en la cola de fotos; (c) para CSAE por huellas, el procedimiento legal propio sin revisión humana del contenido | (b) mínimo antes de contratar un escáner; (a) y (c) solo con proveedor contratado y EIPD | Propietario + jurídico (al contratar el escáner) |

## Pruebas ejecutadas y resultados reales

### Ejecución final (2027-01-01, tras todas las correcciones; árbol sin commit)
Entorno cloud, PostgreSQL 16 + PostGIS local. Ningún resultado anterior se usa como sustituto.

| Comprobación | Resultado |
|---|---|
| API: Ruff (737 archivos), formato, mypy `--strict` (715) | ✅ |
| `pytest` completo (`cupid_test`, 34 min) | **2726/2726** ✅ |
| Pasadas intermedias del día | 1.ª (código anterior a las correcciones de hoy): interrumpida al 13 % a propósito para no validar código que iba a cambiar. 2.ª: **2725 passed, 1 failed**: `tests/devtools/test_showcase.py`, fallo **previo a la Fase 15** que dependía de la fecha (ver abajo); corregido y repetida la suite entera |
| Pruebas nuevas de la validación final | 6: arranque sin páginas en staging/producción (2), foto restringida (1), comprobante con evidencia retenida (1), escalado de MFA (1), exportación sin fecha ajena (1); prueba CSAE de la cola ajustada |
| Migraciones | BD limpia: `base → 0019`, `alembic check` sin deriva, `0019 → base → 0019` ✅. Estado anterior: BD en `0018` sembrada con el código del último commit (39 cuentas, 145 consentimientos, 80 fotos, 8 denuncias, 7 casos) → `0019` sin pérdida de filas (contexto de consentimientos antiguos `NULL`, admitido por la API) → `0018` → `0019` ✅ |
| `make contracts-check` | ✅ «Contratos al día» |
| E2E de API `make e2e E2E_ADMIN=su` | **342/342** ✅ (fase 4: 63, 5: 34, 6: 61, 7: 83, 8: 69, chat: 32) |
| Panel `/admin/` (Playwright + uvicorn + PostgreSQL, datos sintéticos) | **26/26** ✅ (incluida la MFA real por CLI) |
| App: ESLint, Prettier, `tsc` | ✅ |
| App: Jest | **1305/1305** (114 suites) ✅ |
| Web pública | `node --check` del JS ✅; la web no tiene suite propia (probada en navegador el 2026-12-31; el único cambio de hoy es un texto) |
| `docker build` de la imagen con las páginas | ⏳ no ejecutado en esta pasada (sin Docker en ese momento); **hecho después en P23** (ver la batería) |
| Dispositivo físico / proveedores reales | ⏳ no probado / ninguno |

**Fallo previo corregido fuera del alcance:** `devtools/showcase.py` `_birth(age, today)` situaba el cumpleaños entre marzo y noviembre del año `hoy − edad`; del 1 de enero al cumpleaños la persona tenía un año menos y el plan de parejas fallaba (reproducido hoy también con el código del último commit). Corregido para que la edad sea exacta en cualquier fecha; solo afecta a herramientas de desarrollo. `devtools/connections/bench.py` usa una fecha fija (17 de mayo) con el mismo patrón, pero su prueba pasa (no exige límites de edad); queda anotado.

**Diferencias con la ejecución anterior (2026-12-31):** 2718 → 2726 pruebas de API (+6 de la validación final y +2 que se añadieron el 2026-12-31 cuando aquella ejecución ya había empezado); 10 fallos por fuga de estado → 0; E2E y panel iguales (342, 26); app igual (1305).

### Ejecución anterior (2026-12-31)
Entorno cloud, PostgreSQL 16 + PostGIS local, árbol de trabajo **sin commit** (2026-12-31).

| Comprobación | Resultado |
|---|---|
| API Ruff, formato (716), mypy `--strict` (715) | ✅ |
| `pytest` completo (`cupid_test`, 54 min) | **2708 passed, 10 failed** → las 10 (`tests/devtools`) eran una fuga de estado de una prueba nueva (`create_app` de producción dejaba la política de fotos global en `pre_review`); corregida restaurándola, `tests/core` + `tests/devtools` **106/106** |
| Repetición tras las correcciones de la revisión de seguridad | `tests/moderation`, `tests/security/phase8`, `tests/e2e`, `tests/privacy` **194/194** |
| Pruebas nuevas destacadas | `test_mfa.py`, `test_mod2.py` (13), identidad/eliminación web/edad (+18), `tests/privacy` (9), páginas públicas y escáner |
| Migración `0019` | ✅ subida, `alembic check` sin deriva, bajada a `0018` y nueva subida |
| `make contracts-check` | ✅ |
| E2E de API `make e2e E2E_ADMIN=su` | **342/342** (fase 4: 63, 5: 34, 6: 61, 7: 83, 8: 69, chat: 32). La fase 8 falló al principio por no enviar la justificación `mod-2`; adaptada y repetida ✅ |
| Panel `/admin/` (Playwright, Chromium) | 26/26 (subagente A), incluida la pantalla de código MFA |
| App: ESLint, Prettier, `tsc` | ✅ |
| App: Jest | **1305/1305** (114 suites); la prueba que dependía de la fecha ahora usa un reloj fijo |
| **Emulado** (Chromium, API local de desarrollo, correo en consola, BD desechable) | `/cuenta/eliminar/` de extremo a extremo con una cuenta registrada de verdad en local: código, eliminación, recibo (43 car.), estado «completada», URL sin datos, `localStorage` vacío, token antiguo y nuevo inicio de sesión → 401, reutilizar el código → 400, sin errores de consola; en BD la cuenta queda `deleted` sin correo ni fecha y sin sesiones vivas. Capturas de las pantallas nuevas a 320×568 |
| **Dispositivo físico** | ⏳ no probado (P19) |
| Proveedores reales | **ninguno**: sin correos, SMS, push, escáneres ni LLM reales |


## Instrucciones de validación
En local con `make services && make api` (aplica `0019`) y `make app`/`make mobile-web`. Correos en Mailpit; SMS con `SMS_PROVIDER=file` en `apps/api/var/sms-outbox/`.
- **P1** Denunciar un perfil, una foto y un mensaje con «Suplantación de identidad», «Extorsión», «Contenido sexual sin consentimiento» y «Explotación sexual de menores»: acuse genérico.
- **P2** Panel como moderador (`make admin-grant ROLE=moderator`): no ve los casos de contenido íntimo no consentido ni de explotación infantil; como supervisor sí, pero la foto/mensaje CSAE aparece como «Contenido retenido».
- **P3** Aplicar una medida sin justificación: el panel la exige; resolver un caso: pide justificación.
- **P4** Cola: antigüedad y «Retrasado» (adelanta el reloj o espera según `sla-1`); filtro «solo retrasados».
- **P5** `make admin-mfa-enroll ID=…`, añadir la URI a una app TOTP, entrar en el panel: pide el código; repetir el mismo código: rechazado; usar un código de recuperación: funciona una vez.
- **P6** Ficha de una cuenta: recuentos sin nombres; medidas restringidas ocultas para moderadores.
- **P7** Bloquear a alguien desde Cupido, «Para ti», la conexión y el chat: desaparece de todas las superficies; el chat responde «no disponible»; el enlace directo a su foto deja de funcionar.
- **P8** Registro con fecha de menor: pantalla de bloqueo; volver a intentar con otra fecha: imposible (solo eliminar o cerrar sesión).
- **P9** `make identity-correct-birth-date … ` sin y con `CONFIRM=yes`: en una cuenta bloqueada por un intento de menor (que no guardó fecha) solo `UNLOCK_AGE=1` sin fecha, y la persona vuelve a declarar; en una cuenta con fecha, `DATE=…` la corrige; con fecha de menor la cuenta queda deshabilitada.
- **P10** Cuenta → Privacidad: historial de consentimientos; retirar «datos sensibles» y ver el nuevo registro con contexto.
- **P11** «Descargar mis datos» en la web: el JSON contiene tus datos y ningún id, correo ni mensaje de otras personas.
- **P12** Centro de seguridad: contactos («pendiente de configurar» sin `CONTACT_*`; con ellos, enlaces `mailto:`) y páginas públicas.
- **P13** Páginas `/legal/*`: banner de borrador y campos `[PENDIENTE]`; sin recursos externos.
- **P14** Eliminar la cuenta desde la app: consecuencias completas, comprobante y estado; el token antiguo ya no sirve.
- **P15** Eliminar desde `/cuenta/eliminar/` con correo (Mailpit) y con teléfono (`sms-outbox`): misma respuesta con un correo inexistente; recibo y consulta de estado.
- **P16** Eliminar una cuenta suspendida desde la web y volver a registrarse con el mismo correo: rechazado mientras dure la suspensión (B-01).
- **P17** Tras eliminar, las fotos ya no se sirven y desaparecen de `apps/api/var/media` (o el recibo indica `storage_pending` y luego `completed`); una foto retenida como evidencia se conserva, pero el recibo dice `completed`.
- **P18** La otra persona de un match de la cuenta eliminada: la conversación desaparece y la conexión figura como no disponible.
- **P19** Safari real y Expo Go: pantallas nuevas a 320×568, VoiceOver.
- **P21** Denunciar una foto pendiente como «Contenido sexual sin consentimiento»: un moderador no la ve en la cola de fotos ni puede decidir sobre ella; un supervisor sí.
- **P22** MFA: fallar 5 códigos (bloqueo de 15 min), esperar y volver a fallar 5 (bloqueo de 30 min).
- **P23** Con Docker fuera del entorno cloud: `docker compose build api` y comprobar que `/cuenta/eliminar/` y `/legal/privacidad/` responden 200 en el contenedor.
- **P20** Revisar con asesoría jurídica `docs/privacy/` y `apps/public-web/legal/`; aportar los `[PENDIENTE]`.

## Batería P1–P23: resultados reales (2027-01-01)

Clave: ✅ superada · 🧪 automatizada contra una API real (uvicorn o contenedor + PostgreSQL, datos sintéticos) · 👤 requiere una persona (pantalla, juicio visual) · 📱 requiere iPhone/Android físicos · 🌐 requiere un servicio externo real · ⚖️ requiere revisión jurídica · ⏳ pendiente. Nada marcado 👤/📱/🌐/⚖️ se da por completado sin la evidencia correspondiente.

### 1. Validación técnica (ejecutada)

**P23 — Docker** (Docker 29.9 y BuildKit en el entorno, proyecto Compose aparte `cupii-p23`, puertos en `127.0.0.1`):

| Comprobación | Resultado | Evidencia |
|---|---|---|
| Construcción de la imagen | ✅ | `docker build --build-context publicweb=apps/public-web apps/api` (orden de la CI). En este entorno la etapa `builder` necesita la CA del proxy: se usó una copia del `Dockerfile` en el scratchpad que **solo** añade esa CA y el proxy a la etapa `builder`; la etapa final es idéntica. Además, `docker compose build api` con el `Dockerfile` **sin modificar** terminó bien (caché de uv) |
| Páginas dentro de la imagen | ✅ | 8 ficheros en `/app/public-web`, `PUBLIC_PAGES_DIR=/app/public-web`, usuario 10001, sin `.env`, sin la CA del entorno en la etapa final |
| Arranque del contenedor | ✅ | `docker compose up` (db PostGIS + Mailpit + api): migración a `0019`, `healthy` |
| `/cuenta/eliminar/` y `/legal/*` | ✅ | 200 con CSP estricta, `nosniff`, `no-referrer`, `DENY`; 404 en páginas inexistentes y en `..` codificado; banner de borrador |
| Eliminación web dentro del contenedor | ✅ | alta sintética, código leído en Mailpit (local), respuesta idéntica para un correo inexistente, código erróneo → 400, confirmación → `completed` + comprobante, reutilizar el código → 400, token antiguo e inicio de sesión → 401; en BD cuenta `deleted` sin correo ni fecha, recibo `web` con hash de 32 bytes, sin sesiones vivas; ningún correo ni código en los registros |
| Staging y producción con configuración completa (ficticia) | ✅ | arrancan; producción sirve las páginas, oculta `openapi.json` y `/docs`, no sirve `/admin/` y la API admin pide autenticación |
| Fallo seguro | ✅ | no arrancan sin `APP_ENV`, sin `AUTH_TOKEN_SECRET`, con credenciales de BD por defecto (producción), sin `ADMIN_MFA_ENCRYPTION_KEYS` o con una clave de longitud errónea, sin `EVASION_HMAC_KEYS`, con `PHOTO_PUBLICATION_POLICY=post_review`, con el escáner `fake`, sin la puerta de MFA, con el panel activado (producción), sin `CONTACT_SAFETY_EMAIL`/`CONTACT_PRIVACY_EMAIL` (producción; en staging son opcionales por diseño) ni con `PUBLIC_PAGES_DIR` inexistente |
| Compose y CI | ✅ | `docker compose config` válido; Compose transfiere el contexto `publicweb`; la CI usa la misma orden que se probó |

**Incidencia encontrada y corregida en P23.** Sin `--build-context publicweb=…`, BuildKit intenta descargar una imagen `docker.io/library/publicweb` (hoy falla porque no existe). Se probó a declarar una etapa local vacía `FROM scratch AS publicweb` como alternativa y se **descartó**: BuildKit guarda entonces esa copia en caché por la etapa y no por el contenido del contexto, y una compilación posterior **con** el contexto reutilizó una capa vacía (imagen sin páginas, reproducido). Se mantiene el contexto con nombre sin etapa (caché por contenido, verificada tras vaciar la caché: mismo contenido → misma capa, contenido cambiado → capa nueva) y se añadió al `Dockerfile` un aviso para que nadie reintroduzca la etapa. Sin el contexto la compilación falla de forma visible; el riesgo residual es que Docker publicase una imagen oficial con ese nombre (solo Docker Inc. publica en `library/`).

**P1–P22 en el servidor:** nuevo E2E `infra/e2e/phase15_readiness.py` (`make e2e TARGETS=phase15`, incluido en `make e2e`): **73/73** con uvicorn + PostgreSQL reales, escenario sintético sembrado por los servicios, correo `console`, SMS `file`. Los fallos del camino fueron todos del propio script (formas de respuesta, límites de paginación, ruta de ficheros, orden de pasos); **ningún fallo del producto**. `make e2e` completo: **415/415**.

| P | Qué se comprobó en el servidor | Resultado | Lo que sigue pendiente |
|---|---|---|---|
| P1 | Las 4 categorías nuevas llegan a la app; denuncias de perfil (suplantación, extorsión), foto (íntimo no consentido) y mensaje (CSAE) → 201 con acuse sin ids ajenos | ✅ 🧪 | 👤 hoja de denuncia en la app |
| P2 | La moderadora no ve casos restringidos (lista y ruta directa 404); el supervisor sí; el caso CSAE marca `contentWithheld` y ni el supervisor abre el mensaje (403 `evidence_withheld`); el texto no sale en el caso | ✅ 🧪 | 👤 aspecto en el panel («Contenido retenido») |
| P3 | Medida y resolución sin justificación → 422; con ella → 201/200; la justificación no sale en la auditoría ni la ve la persona | ✅ 🧪 | 👤 campos obligatorios en el panel |
| P4 | Caso P1 envejecido 30 h (en la BD desechable) → `overdue`, filtro «solo retrasados», `sla-1` | ✅ 🧪 (reloj emulado) | 👤 badge en la cola |
| P5 | Alta por CLI (10 códigos), TOTP aceptado, repetición rechazada, sesión nueva sin elevar → 403, código de recuperación una sola vez; el secreto no sale en la auditoría. Panel: pantalla de código cubierta por `admin.e2e.mjs` (26/26) | ✅ 🧪 | 👤 con una app TOTP real (Google Authenticator, 1Password…) |
| P6 | Ficha: recuentos sin la identidad del denunciante; restringidas solo para supervisor | ✅ 🧪 | 👤 aspecto en el panel |
| P7 | Bloqueo antes y después del match, fotos revalidadas, chat inaccesible: E2E de la Fase 8 (A, B) y del chat, y `tests/security` (ejecutados hoy, sin cambios de código desde entonces) | ✅ 🧪 (no repetido) | 👤 bloquear desde cada pantalla de la app |
| P8 | Fecha de menor rechazada; otra fecha → 403 `age_declaration_locked`; la app recibe `ageDeclarationLocked` | ✅ 🧪 | 👤 pantalla de bloqueo |
| P9 | Simulacro sin `--confirm`; desbloqueo; nueva declaración; corrección de una fecha; fecha de menor → cuenta deshabilitada; la auditoría no guarda fechas | ✅ 🧪 | — |
| P10 | Retirar «datos sensibles» → nuevo registro `withdrawn` con contexto `account_settings` | ✅ 🧪 | 👤 pantalla de historial |
| P11 | Exportación JSON como adjunto con los datos propios y sin ids ni correos de otras personas | ✅ 🧪 | 👤 descarga en la web de la app |
| P12 | Sin `CONTACT_*`: campos vacíos (la app muestra «pendiente de configurar»); con ellos, se devuelven (visto en P23) | ✅ 🧪 | 👤 centro de seguridad; 🌐 direcciones reales |
| P13 | Las 4 páginas: banner de borrador, `[PENDIENTE]` y ningún recurso externo | ✅ 🧪 | ⚖️ contenido |
| P14 | Eliminación en la app con comprobante; token antiguo 401; estado `completed` | ✅ 🧪 | 👤 pantallas de la app |
| P15 | Correo y teléfono: respuesta idéntica exista o no el identificador; eliminación con comprobante; sesión revocada; página servida (también en el contenedor) | ✅ 🧪 (SMS a fichero, correo a consola o Mailpit) | 🌐 SMTP y SMS reales; 👤 Safari real |
| P16 | Cuenta suspendida eliminada desde la web → guarda HMAC; nuevo alta con el mismo correo: misma respuesta, sin código ni cuenta | ✅ 🧪 | — |
| P17 | Los ficheros de las fotos desaparecen del disco y la URL firmada da 404 | ✅ 🧪 | — |
| P18 | La otra persona: conversación 404/410, fuera de su lista, conexión no disponible, mensajes borrados | ✅ 🧪 | 👤 cómo lo ve en la app |
| P21 | La foto íntima denunciada no aparece en la cola de la moderadora ni puede verla o aprobarla; el supervisor decide | ✅ 🧪 | — |
| P22 | Bloqueo de 15 min y, tras otros 5 fallos en 24 h, de 30 min (tiempo emulado en la BD; el límite por minuto responde antes, como debe) | ✅ 🧪 (reloj emulado) | 👤 con una app TOTP real |
| Registros | Ni justificaciones, ni el teléfono, ni el secreto TOTP en los registros de la API | ✅ 🧪 | — |

### 2. Validación manual (👤, tú)
Pendiente. Con `make services && make api` y `make mobile-web` (o Expo Go), recorre las columnas «Lo que sigue pendiente» de P1–P18 y P21–P22. Para registrar cada una, envíame: el identificador P, el dispositivo o navegador, «correcto/incorrecto» y, si falla, una captura o la descripción. Alta de tu factor de prueba: `make admin-grant ID=<tu cuenta> ROLE=supervisor` y `make admin-mfa-enroll ID=<tu cuenta>` (añade la `otpauth-uri` a tu app TOTP; guarda los códigos de recuperación).

### 3. Dispositivo físico (📱)
**P19** pendiente: Safari real en el iPhone y Expo Go (pantallas nuevas a 320×568, VoiceOver, campos ≥ 16 px). También la eliminación web (P15) en Safari real.

### 4. Validación jurídica (⚖️)
**P20** pendiente: revisión de `docs/privacy/` y `apps/public-web/legal/` y de los riesgos 1, 2, 4 y 5. Las páginas siguen marcadas como borrador (comprobado en P13).

### 5. Configuración externa (🌐)
Pendiente y sin contratar: SMTP con dominio verificado, proveedor de SMS, dominio HTTPS público para las páginas, direcciones `CONTACT_*`, claves de producción (`ADMIN_MFA_ENCRYPTION_KEYS`, `EVASION_HMAC_KEYS`, etc.), almacenamiento y copias cifradas, push.

### 6. Preparación para publicación
Sin cambios: **no apta para publicar** (ver [RELEASE_CHECKLIST](../RELEASE_CHECKLIST.md)). La batería técnica no sustituye a la manual, al dispositivo ni a la revisión jurídica.

## Limitaciones
- La edad sigue siendo **declarada**; el bloqueo se elude con otra cuenta.
- Sin proveedor de escaneo, sin filtrado de texto ni del chat; sin detección de CSAM por huellas.
- Exportación solo en la web; la exportación omite datos internos (puntuaciones, afinidad, señales) y mensajes recibidos (pendiente de criterio jurídico).
- Eliminación web dependiente de correo/teléfono verificados y de proveedores reales (no contratados). Las cuentas de Apple/Google (ocultos) pueden usar el correo que dio el proveedor; solo las que no tengan ninguno carecen de vía web (riesgo 6).
- El panel no se sirve en producción: falta decidir dónde alojarlo.
- Objetivos `sla-1`, plazos de conservación y bases jurídicas: provisionales o pendientes.

## Deuda técnica
- Extraer a un único ayudante la regla de confirmación (contraseña o sesión reciente), hoy compartida por eliminación y exportación.
- Las correcciones de fecha solo quedan en `security_events` (180 días): valorar un registro de soporte más duradero.
- La guarda de evasión no cubre bloqueos ordinarios (decisión pendiente).
- `notification_devices.token` se guarda en claro por necesidad de envío (nunca sale de la API); valorar cifrado en reposo.

## Tareas pendientes
Ver la matriz de [RELEASE_CHECKLIST](../RELEASE_CHECKLIST.md) (estados 3–6) y las preguntas jurídicas de [docs/privacy/](../privacy/README.md).

## Impacto sobre fases posteriores
La Fase 16 (beta y publicación) debe partir de la matriz de preparación: contratar y configurar proveedores, revisión jurídica, equipo de moderación con MFA, dominio para las páginas públicas y la URL de eliminación, builds y declaraciones de las tiendas.
