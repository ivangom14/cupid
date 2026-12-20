# Contrato de trabajo — Fase 8 (seguridad, bloqueo, denuncias y moderación)

Orquestador: escribe este contrato y el esqueleto (migración `0008`, modelos, vocabularios, política central `safety` implementada, ADR 0021–0023); después integra y valida. **Lee antes de empezar:** CLAUDE.md, [ADR 0021](../../decisions/0021-seguridad-transversal-y-bloqueos.md), [ADR 0022](../../decisions/0022-moderacion-denuncias-medidas-y-administracion.md), [ADR 0023](../../decisions/0023-publicacion-y-moderacion-de-fotos-y-perfiles.md) y, según tu parte, el contrato [07](07-contract.md).

## 0. Reglas comunes

- **Solo** tocas tus archivos exclusivos (§6). Un cambio fuera ⇒ explícalo en tu informe (no lo hagas).
- Python: Ruff + `ruff format` + `mypy --strict` + pytest contra PostgreSQL real (nunca SQLite). Cada subagente usa **su propia base** (`TEST_DATABASE_URL=postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid_test_<x>`; existen `cupid_test_a`, `cupid_test_b`, `cupid_test_d`; la suite las migra sola). Ejecuta tus pruebas y las de los módulos que tocas; la suite completa la ejecuta el orquestador.
- TS: ESLint + Prettier + `tsc` + Jest. Contratos: `make contracts` (solo el orquestador al integrar; tú puedes ejecutarlo para comprobar, sin editar a mano los `*.generated.ts`).
- No inventes resultados. No hagas commit ni push. No borres volúmenes ni bases (salvo las tuyas de prueba).
- Identidad solo del token. Nunca `X-Dev-User-Id`, nunca ids de cuenta de **otras** personas enviados por el cliente (se usan manijas, ADR 0021 §6.2).
- Las firmas del esqueleto son contrato. Si es imprescindible cambiarlas, justifícalo en el informe.
- Informe final **breve** en `docs/phases/contracts/08-report-<X>.md` (archivos, decisiones, desviaciones, pruebas reales, pendientes). Devuelve al orquestador ≤ 25 líneas.
- Textos de UI en español. Errores `problem+json` con `code`. JSON camelCase (`ApiModel` de `core/schemas.py`).

## 1. Reglas de producto no negociables

- Denuncia ≠ infracción; bloqueo ≠ denuncia ≠ finalizar conexión ≠ restricción ≠ suspensión ≠ eliminación.
- Nada automático sanciona: ni número de denuncias, ni filtros de texto, ni señales de abuso.
- El bloqueado nunca recibe aviso; ningún mensaje dice «te han bloqueado». Mensajes genéricos («ya no está disponible»).
- Denunciar no registra votos. Cupido sigue sin «deshacer» ni «saltar»: la única salida sin voto es la salida de seguridad al bloquear o denunciar desde la pareja.
- Desbloquear no restaura matches, aceptaciones, pares ni medidas. Un match terminado nunca se recrea (`UNIQUE(account_low, account_high)`).
- Apelar no suspende la medida. El revisor de una apelación debería ser otra persona.
- Panel: sin exportaciones masivas ni navegación libre por perfiles o fotos; toda vista de detalle auditada.
- Sin reconocimiento facial, biometría, estimación de edad, documentos de identidad, IA de moderación, chat, notificaciones push ni seguimiento de ubicación.

## 2. Esqueleto existente (orquestador)

| Archivo | Contenido |
|---|---|
| `migrations/versions/0008_trust_safety.py` | Todas las tablas de la fase + 2 columnas en `profile_photos` + CHECK ampliado + trigger de auditoría |
| `modules/safety/domain/vocabulary.py` · `policy.py` · `errors.py` | Capacidades, restricciones, objetivos, contextos; reglas puras (`DENIES`, `REQUIRES`, `UNBLOCK_COOLDOWN`, `account_safety`, `pair_allowed`, `cupid_member_allowed`); errores |
| `modules/safety/infrastructure/models.py` | `user_blocks`, `account_restrictions`, `safety_events` |
| `modules/safety/application/policy.py` | **Política central implementada**: `safety_of_many`, `authorize_pairs`, `authorize_cupid_members`, `blocked_pairs`, `is_blocked`, `has_capability`, fragmentos SQL `not_blocked`, `restricted_accounts`, `blocked_with_select` |
| `modules/safety/application/locks.py` | `lock_accounts`, `lock_pairs`, `lock_interaction` (consultivos; compartidos para operaciones vigiladas, exclusivos para escritores) |
| `modules/safety/application/ports.py` · `context.py` · `targets.py` | `TargetRef`, `ResolvedTarget`, `TargetResolver`, `SafetyListener`, `RECENT_INTERACTION_WINDOW`; `SafetyContext` (registro de oyentes/resolutores); `resolve_target`, `release_target` |
| `modules/safety/application/blocks.py` | `block_account`, `block_target`, `unblock`, `my_active_blocks` (implementados) |
| `modules/safety/application/restrictions.py` | `apply_restriction`, `revoke_restriction`, `reconcile_expired`, `restrictions_of` (implementados; la suspensión revoca sesiones) |
| `modules/safety/application/events.py` · `bootstrap.py` · `presentation/errors.py` | Outbox, cableado (`install_safety` va **antes** de los demás módulos), bucle de conciliación |
| `modules/identity/application/sessions.py` | `revoke_account_sessions`, `session_started_at` |
| `modules/moderation/domain/vocabulary.py` · `infrastructure/models.py` | Vocabularios y modelos de moderación (incluye `ProfileModerationNoticeModel`) |
| `safety/presentation/routers.py` · `moderation/presentation/routers.py` | `safety_routers()` / `moderation_routers()` vacíos, ya incluidos en `api/v1/router.py` |

Orden de bloqueo (ADR 0021 §5): **primero** los consultivos de `safety` en una sola llamada (`lock_interaction` o `lock_accounts([...])`), después las filas en el orden de cada módulo (connections: oportunidad → participaciones → match → pareja).

## 3. Subagente A — Seguridad transversal e integración (8A/8C)

### A1. Resolutores (registrar en `app.state.safety` desde el `bootstrap` de cada módulo)
- **matchmaking** (`assignment_member`): el actor es el Cupido de la asignación `ref.id`; `side` a|b elige el miembro. `live` si está abierta; si está completada o caducada, válida durante `RECENT_INTERACTION_WINDOW`. `source=cupid_pair`. `release`: cierra la asignación abierta del actor **sin voto** con motivo `safety_exit` (si `matchmaking_assignments` tiene CHECK de motivos, pide al orquestador ampliarlo; mientras, usa el motivo existente más cercano y documéntalo) y emite `safety_exit`.
- **connections** (`recommendation`, `match`): participación propia o match propio; en vivo o terminado dentro de la ventana; `source=recommendation|connection`. `release`: no-op.

### A2. Oyentes (`SafetyListener`, registrados en este orden: connections, matchmaking, evaluations si aplica)
- `on_block(a, b)`: cerrar oportunidad abierta A–B (`invalidated`, sin recuperación posible), terminar match activo (`end_reason='safety'`, estado `ended`, evento `match_ended`), invalidar la pareja A–B del motor, cerrar asignaciones abiertas incompatibles (Cupido A con parejas que contienen a B y Cupido B con parejas que contienen a A). Votos históricos intactos.
- `on_unblock`: no restaura nada.
- `on_restriction_changed(account, safety)`:
  - sin `discover`: fuera del índice de candidatos (vía `refresh_candidate`), parejas invalidadas, oportunidades **en pausa** (no entregadas; como cuenta inactiva, D-01 de la Fase 7);
  - sin `contact`: matches activos ⇒ estado público `restricted` (sin terminar); al recuperarlo vuelven a `active` (solo si no están terminados);
  - sin `evaluate`: cerrar sus asignaciones abiertas;
  - al recuperar capacidades (revocación o caducidad): reincorporar al índice (`refresh_candidate`); nunca reabrir oportunidades cerradas ni matches terminados.

### A3. Comprobaciones en servicios (defensa en profundidad, bajo `lock_interaction`/`lock_accounts` compartidos)
- `connections.application.safety.can_connect[_many]` delega en `authorize_pairs(context=...)` (mantén las firmas para no romper llamadas; añade el contexto). Decisión y creación de match: `DECISION`/`MATCH` con `lock_interaction` compartido **antes** de bloquear filas. Feed, detalle, fotos de conexión, `undo`/`recover`: revalidan con la política (`RECOMMENDATION`/`MATCH_PHOTO`). Un bloqueo nunca se deshace por `undo`/`recover`.
- `matchmaking`: búsqueda de parejas (`infrastructure/search.py`) con `not_blocked(...)` y exclusión de `restricted_accounts(DISCOVER)`; selección de asignaciones excluye pares con bloqueo Cupido↔miembro y miembros sin `discover`; `authorize_assignment`, `top_up`, `list_open` exigen `evaluate` al Cupido; fotos por asignación revalidan `authorize_cupid_members` en cada petición.
- `profiles.application.matchmaking_facts`: una cuenta sin `discover` no es candidata (no entra en el índice).
- `evaluations.record`: exige `evaluate` (`lock_accounts([cupid])` compartido) y asignación autorizada (ya existente).
- Rutas: dependencia `member(capability | None)` en `safety/presentation/dependencies.py` = `require_ready_account` + suspensión (403 `account_suspended`) + capacidad (403 `capability_restricted`). Aplicarla en profiles (escritura de textos públicos/fotos ⇒ `PUBLISH`; lectura propia libre; resto de escrituras ⇒ solo suspensión), photos (subidas/cambios ⇒ `PUBLISH`), cupid/evaluations (`EVALUATE`), recommendations/matches (lectura ⇒ solo suspensión; decisiones ⇒ `CONTACT`). Identidad, cuenta, privacidad, eliminación, `/safety/*`, `/reports*` y `/me/measures*` siguen accesibles a una cuenta suspendida.
- Feed «Para ti»: nueva elegibilidad `restricted` cuando falta `discover`/`contact` (la propia persona puede saberlo).

### A4. API de usuario (`/api/v1/safety`, `safety/presentation/{schemas,routers,dependencies,mapping}.py`)

| Método y ruta | Cuerpo / respuesta |
|---|---|
| `POST /safety/blocks` | `{target: TargetRefIn, operationId}` → 201 `BlockOut` (nuevo) / 200 (ya existía). 404 `target_not_found` uniforme. Límite 20/min |
| `GET /safety/blocks?cursor&limit≤50` | `{items: BlockOut[], nextCursor}` (solo los míos activos) |
| `DELETE /safety/blocks/{blockId}` | 204 (idempotente con el mío ya retirado); 404 `block_not_found` para ajenos o desconocidos |
| `GET /safety/status` | `{suspended, restricted: Capability[], policyVersion}` del propio usuario |
| `GET /safety/center` | Contenido versionado: normas de la comunidad (provisionales, marcadas `draft`), consejos, vías de ayuda, aviso de emergencias (112) — español, en `safety/domain/content.py` |

`TargetRefIn = {kind, id, side?, via?, position?}` (validación: `side` solo con `assignment_member` o `via=assignment_member`; `position` 0..5 solo con `photo`). `BlockOut = {id, createdAt, person: {firstName | null}, source}` — el nombre se obtiene en vivo de `profiles.application` (vista pública); nunca el id de cuenta, nunca la foto. CLI `python -m cupid_api.modules.safety.cli stats|reconcile` (recuentos, sin datos personales).

### A5. Pruebas (`tests/safety/**`) y escenarios de concurrencia
Bloqueo, duplicado, autobloqueo, desbloqueo, mutuo, idempotencia, concurrencia (bloqueo ∥ segunda aceptación ⇒ nunca match nuevo; bloqueo ∥ voto), privacidad (respuestas idénticas para B), efectos en motor/asignaciones/oportunidades/matches/fotos, restricciones y su caducidad sin tarea, varias restricciones simultáneas, cuenta suspendida en cada ruta.

## 4. Subagente B — Moderación, persistencia y administración (8B)

### B1. Dominio (`moderation/domain/`)
- `categories.py`: catálogo de §3 del ADR 0022 (prioridad, familia, objetivos permitidos, restringida).
- `cases.py`: máquina de estados (transiciones, permisos por transición), agrupación, prioridad del caso.
- `actions.py`: medidas → restricción (`restrict_*`, suspensiones; `permanent_disable` = suspensión sin fin), duraciones permitidas, permisos por rol (tabla del ADR 0022 §7).
- `permissions.py`: roles → permisos (`case.read`, `case.read_restricted`, `case.assign`, `case.reassign`, `case.transition`, `case.reopen`, `case.note`, `evidence.view`, `action.apply`, `action.apply_high`, `action.revoke`, `appeal.review`, `audit.read`, `stats.read`, `account.view`).
- `abuse.py`: señales puras (duplicado, ráfaga, represalia, cuenta nueva, coordinación).

### B2. Aplicación (`moderation/application/`)
- `reports.py`: `create_report` — resolver objetivo con `safety.application.targets.resolve_target` (y, para `photo`/`profile`, la foto visible en esa posición o el perfil, vía `photos`/`profiles` application); categoría válida para el objetivo; idempotencia por `operationId` (`uq_moderation_reports_operation`); duplicado 24 h ⇒ recibo existente; límites (5/min y 20/día; críticas 10/día propias); caso abierto por (sujeto, familia) con `INSERT … ON CONFLICT` sobre el índice único parcial o reintento; evidencia mínima; señales; `release_target` si el objetivo es de Cupido; auditoría `report.created` (actor `system`). **Sin voto.**
- `cases.py`, `notes.py`, `evidence.py` (acceso auditado; foto por `photos.application.moderation`), `actions.py` (aplicar/revocar con `safety.application.restrictions`, efectos de `content_removal` vía `photos`/`profiles` moderation, versión optimista), `appeals.py`, `grants.py`, `audit.py` (inserción encadenada SHA-256, `verify_chain`), `stats.py` (agregados: denuncias recibidas/por categoría, casos abiertos/resueltos, tiempos a primera revisión/resolución, medidas aplicadas/retiradas, apelaciones/estimadas, reincidencia, fotos retiradas, restricciones activas; distingue denuncias, infracciones confirmadas y medidas; excluye `synthetic` salvo petición), `retention.py` (purga de evidencias/notas vencidas; purga de auditoría con `SET LOCAL cupid.audit_retention='on'`), `lifecycle.py` (oyente de eliminación de cuenta según ADR 0022 §12: desvincula denunciante, conserva casos, evento `subject_deleted`, cierra apelaciones pendientes como `closed`).
- `photos/application/moderation.py`: `set_moderation_status(photo_id, status, now)`, `place_hold(photo_id, until)`, `release_holds(...)`, `read_variant_for_moderation(photo_id, variant)`; publica `core.account_changes` («photos») al cambiar visibilidad. `photos/application/queries.py`: visibilidad para terceros según `PHOTO_PUBLICATION_POLICY` (ADR 0023) en `count_ready_photos[_many]`, `ready_photo_refs_many`, `read_ready_variant`, `ready_photo_id_at` (el propio usuario sigue viendo las suyas con su estado). Mantenimiento: no borra ficheros retenidos.
- `profiles/application/moderation.py`: `remove_field(account, field, action_id, now)` (vacía el campo; respuestas por id de pregunta), `open_notices(account)`, limpieza del aviso al reescribir. Validación de enlaces y correos en textos públicos (`422 profile_text_not_allowed`, con `field`), solo servidor.
- `core/config.py`: `photo_publication_policy` (`post_review` por defecto; `pre_review` obligatorio en staging/production), `admin_panel_enabled` (True solo en development/test por defecto), `admin_reauth_window_minutes` (15), `admin_mfa_enforced_envs` (staging/production ⇒ 503 `admin_mfa_required`).

### B3. Dependencia administrativa
`require_admin(permission)` en `moderation/presentation/dependencies.py`: token válido (`current_account`), cuenta activa, **sin suspensión**, concesión vigente con el permiso (consulta a BD en cada petición), guarda MFA por entorno; `high_impact=True` ⇒ `session_started_at` dentro de la ventana (403 `reauthentication_required`). Todo rechazo de un usuario autenticado sin permiso ⇒ 403 `admin_forbidden` **auditado** (`result='denied'`). Límites por minuto.

### B4. API de usuario

| Método y ruta | Uso |
|---|---|
| `GET /reports/categories` | `[{id, targets: TargetKind[]}]` (sin prioridades) |
| `POST /reports` | `{target, category, description?, operationId}` → 201 `{id, status, createdAt}` / 200 réplica o duplicado. 404 objetivo; 422; 429 |
| `GET /reports?cursor&limit` | Mis denuncias: `{id, category, targetKind, status (received|in_review|closed), createdAt}` |
| `GET /me/measures` | Medidas propias: `{id, kind, reason (categoría), startsAt, endsAt, status, appealable, appeal: {id, status, createdAt, resolvedAt, outcome} | null, notice (texto genérico)}` + avisos de campos retirados y fotos retiradas |
| `POST /me/measures/{id}/appeal` | `{statement?, operationId}` → 201 / 200 réplica; 409 `appeal_exists`; 404 ajena; 410 si la medida ya no aplica |

### B5. API administrativa (`/api/v1/admin`)
`GET /admin/me` (roles y permisos) · `GET /admin/overview` · `GET /admin/cases?status&priority&category&assignee&restricted&cursor&limit≤50` · `GET /admin/cases/{id}` (denuncias con denunciante **seudónimo** «Denunciante 1…», descripciones, sujeto con vista pública mínima, evidencias, historial, notas, medidas, apelaciones; casos restringidos solo con `case.read_restricted`) · `POST /admin/cases/{id}/assign` `{assignee: "me" | accountId}` · `POST /admin/cases/{id}/transition` `{to, expectedVersion, reason?}` · `POST /admin/cases/{id}/notes` · `POST /admin/cases/{id}/actions` `{kind, reasonCode, durationHours?, target?: {photoId? | field?}, expectedVersion, confirm: true}` · `POST /admin/actions/{id}/revoke` `{reason}` · `GET /admin/evidence/{id}` y `GET /admin/evidence/{id}/photo?variant=` (`no-store`, auditado) · `GET /admin/accounts/{id}` (estado, restricciones activas, medidas, casos; auditado) · `GET /admin/photos/review?cursor` (cola ADR 0023) y `POST /admin/photos/{id}/review` `{status: approved|rejected|needs_review}` · `GET /admin/appeals?status` · `GET /admin/appeals/{id}` · `POST /admin/appeals/{id}/resolve` `{outcome: upheld|rejected, note?}` · `GET /admin/audit?cursor&actor&resource` · `GET /admin/stats?days=30&includeSynthetic=false`. **Nunca** endpoints de concesión de permisos ni genéricos de escritura.

### B6. Panel estático
`main.py`: si `admin_panel_enabled`, monta `apps/admin/` (ruta configurable `ADMIN_PANEL_DIR`) en `/admin/` con cabeceras `Content-Security-Policy: default-src 'self'; img-src 'self' blob:; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`, `Cache-Control: no-store`, `X-Frame-Options: DENY`. El contenido lo escribe C2.

### B7. CLI y herramientas
- `python -m cupid_api.modules.moderation.cli grant|revoke|list|stats|reconcile|purge|audit-verify` (grant/revoke por id de cuenta y rol, con `--note`; imprime solo ids y roles; auditado `actor_kind='cli'`; `revoke` corta el acceso en la siguiente petición).
- `devtools/moderation/`: `seed` (casos y denuncias sintéticos entre cuentas sintéticas, `DRY_RUN`), `scenario` (escenarios A–G de aceptación sobre el escenario de la Fase 7), `clean` (simulacro por defecto; `CONFIRM=yes` solo filas `synthetic` o de cuentas en `dev_synthetic_accounts`; nunca reales), `bench` (1k/10k/100k bloqueos, denuncias, casos y medidas en `cupid_bench8`). Las mismas guardas de entorno que `devtools/matchmaking`.
- **Makefile** (B es el único que lo edita en esta fase): `admin-grant ID= ROLE=`, `admin-revoke ID= ROLE=`, `admin-list`, `admin-panel` (imprime la URL), `moderation-stats`, `moderation-reconcile` (incluye `safety.cli reconcile`), `moderation-purge`, `moderation-audit-verify`, `moderation-seed`, `moderation-scenario`, `moderation-clean`, `moderation-bench-db`, `moderation-bench`, `safety-stats`.

### B8. Pruebas (`tests/moderation/**`)
Denuncia válida/inexistente/no autorizada/duplicada/categoría no válida/descripción larga/límites/privacidad del denunciante; casos, agrupación concurrente, asignación, transiciones válidas y prohibidas, prioridad; medidas y efectos (con restricciones reales de `safety`), caducidad, revocación, varias medidas; apelaciones (duplicada, revisor distinto, no suspende); administración (sin permisos, moderador, supervisor, revocación inmediata, moderador suspendido, sin autoconcesión, auditoría inalterable y cadena verificable); retirada de foto/campo y su efecto en completitud.

## 5. Subagentes C1 (app) y C2 (panel) — tras integrar A y B

- **C1 (`apps/mobile/**`)**: repositorio `api` y `mock` de seguridad (`data/api/apiSafetyRepository.ts`, `data/mock/...`), menú contextual discreto («⋯») en pareja de Cupido (elige persona A/B), «Para ti», detalle de recomendación y de conexión; hoja de confirmación de bloqueo con efectos; flujo de denuncia (motivo → detalle opcional → revisar → enviar → confirmación → ofrecer bloquear); centro de seguridad (bloqueados y desbloquear, normas, consejos, ayuda y 112, mis denuncias, mis medidas y apelación); pantalla de cuenta suspendida (403 `account_suspended`); invalidación de cachés y retirada de contenido tras cada acción; demo: acciones locales etiquetadas «Demo», sin API. Sistema de diseño existente, foco y `aria-*`, pie visible a 320×568.
- **C2 (`apps/admin/**`)**: SPA estática sin dependencias nuevas (HTML + módulos ES + CSS, `// @ts-check` con JSDoc), solo `textContent` (nunca `innerHTML` con datos), token en memoria, inicio de sesión por `/auth/login` (cliente web, cookie de refresh del mismo origen), resumen, cola con filtros, detalle del caso (fotos ocultas hasta pulsar «Mostrar»; casos restringidos con aviso), acciones con confirmación y motivo, apelaciones, cuenta, auditoría, estadísticas, cola de fotos; reautenticación cuando la API responde `reauthentication_required`. Pruebas con Playwright (Chromium; WebKit si está disponible).

## 6. Archivos exclusivos

| Subagente | Archivos |
|---|---|
| A | `modules/safety/**` (sin cambiar firmas del esqueleto), `modules/matchmaking/**`, `modules/evaluations/**`, `modules/connections/**`, `modules/profiles/application/matchmaking_facts.py`, `modules/profiles/presentation/routers.py`, `modules/photos/presentation/routers.py`, `tests/safety/**` y ajustes imprescindibles en pruebas existentes de esos módulos |
| B | `modules/moderation/**`, `modules/photos/application/**` (salvo `container.py`), `modules/photos/infrastructure/**` (salvo modelos), `modules/profiles/application/{moderation,service}.py`, `modules/profiles/domain/**`, `modules/identity/` **solo** si hace falta un hecho nuevo (avísalo), `core/config.py`, `main.py`, `devtools/moderation/**`, `Makefile`, `apps/api/.env.example`, `tests/moderation/**` |
| C1 | `apps/mobile/**` (salvo `src/contracts/*.generated.ts`) |
| C2 | `apps/admin/**` |
| D | `tests/security/phase8/**`, `infra/e2e/phase8_*.py`, `docs/trust-safety/**`, `docs/RELEASE_CHECKLIST.md`, `docs/phases/contracts/08-report-D*.md` |
| Orquestador | migración, modelos, este contrato, ADR, `api/v1/router.py`, `tests/identity/conftest.py`, contratos generados, documentación general |

## 7. Subagente D — revisión independiente y calidad (8E)

Revisión adversarial con pruebas que reproduzcan cada hallazgo (lista del enunciado §53), concurrencia, privacidad, rendimiento (1k/10k/100k bloqueos; comparación con la Fase 7), E2E real de los escenarios A–G por HTTP. Investigación normativa con fuentes oficiales y fechas (RGPD, LOPDGDD, DSA, LSSI, protección de menores, App Store, Google Play) en `docs/trust-safety/regulatory.md` y la checklist `docs/RELEASE_CHECKLIST.md`.
