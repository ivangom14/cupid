# Informe del subagente B — Fase 8 (backend de moderación)

## Archivos
- `apps/api/src/cupid_api/modules/moderation/**`: `domain/` (errors, categories, cases, permissions, actions, abuse), `application/` (context, pagination, audit, reports, actor, grants, cases, evidence, actions, appeals, accounts, stats, retention, lifecycle), `presentation/` (schemas, errors, dependencies `require_admin`, mapping, user_routers, admin_routers, routers, panel), `bootstrap.py` (`install_moderation`), `cli.py`.
- Fotos: `photos/application/{moderation,queries,maintenance,lifecycle}.py` (política de publicación, retención por `moderation_hold_until`). Perfiles: `profiles/application/{moderation,service}.py`, `profiles/domain/{text_rules,errors}.py` (enlaces/correos ⇒ 422 `profile_text_not_allowed`).
- `core/config.py`, `.env.example`, `main.py` (`install_moderation` tras `install_connections`, router y `mount_admin_panel`), `apps/admin/index.html` (marcador para C2), `Makefile`.
- `devtools/moderation/{seed,scenario,clean,bench}.py`; tests en `apps/api/tests/moderation/` (8 ficheros).

## Endpoints
Usuario: `GET /reports/categories`, `POST /reports`, `GET /reports`, `GET /me/measures`, `POST /me/measures/{id}/appeal`.
Admin (`/api/v1/admin`): `me, overview, cases, cases/{id}, assign, transition, notes, actions, actions/{id}/revoke, evidence/{id}, evidence/{id}/photo, accounts/{id}, photos/review, photos/{id}/review, appeals, appeals/{id}, appeals/{id}/resolve, audit, stats` y, extra, `photos/{id}/image`. Sin endpoint de concesión de roles (solo CLI).

## Decisiones y desviaciones
- Permisos extra `action.revoke_own` y `photo.review`. Medidas `restrict_*` de moderador ≤30 días; indefinidas solo supervisor; casos escalados solo aceptan acciones de supervisores.
- `ModerationContext.photos` (contenedor) en lugar de `storage`. Política de publicación de fotos global del módulo (la fija `install_moderation`; los tests la reinician).
- `photo_publication_policy` por defecto `None` ⇒ `pre_review` en staging/production y `post_review` en dev/test; un `post_review` explícito en entornos desplegados falla al arrancar. `admin_panel_enabled=None` ⇒ solo activo en development/test.
- `after_account_deleted` de fotos conserva las retenidas (evidencia). Los borradores (`put_draft`) no validan enlaces. Las apelaciones no tienen `in_review`.
- No hay cambios de esquema, migraciones ni modelos; no se tocó nada de A.
- `devtools/moderation/bench` mide lecturas sobre lo que contenga la BD (no carga datos; rellena con `moderation-seed`) y se niega fuera de `cupid_bench*`. `seed` necesita el escenario de la Fase 7 (`make connections-scenario`) y no pudo ejecutarse con datos reales en mi BD de pruebas.

## Comandos (Makefile)
`admin-grant ID= ROLE= [NOTE=]`, `admin-revoke`, `admin-list`, `admin-panel`, `moderation-stats`, `moderation-reconcile` (+ `safety.cli reconcile`), `moderation-purge`, `moderation-audit-verify`, `safety-stats`, `moderation-seed [SCENARIOS=A,B,C,D,E] [DRY_RUN=1]`, `moderation-scenario`, `moderation-clean [CONFIRM=yes]`, `moderation-bench-db`, `moderation-bench`.

## Resultados reales (BD `cupid_test_b`)
- `ruff check`, `ruff format`, `mypy src tests` (453 ficheros): limpios.
- `pytest tests/moderation tests/photos tests/profiles tests/identity tests/test_config.py tests/test_openapi.py tests/test_migrations.py -p no:logging`: **659 passed, 2 failed, 3 errors**.
  - 3 errores = `fixture 'caplog' not found`, causados por mi propio `-p no:logging`; no son regresiones.
  - 2 fallos = `tests/profiles/test_contracts.py` (`openapi.json is stale`): faltan regenerar contratos con `make contracts` (toca `contracts/` y tipos TS, fuera de mi alcance; corresponde al orquestador al integrar A y B).
- Tras cambiar la política de publicación a «por entorno» se recuperaron los tests de configuración de identidad/producción que fallaban.
- Smoke de CLI: `audit-verify` ok (0 entradas), `stats --json`, `clean` y `seed --dry-run` funcionan; `bench` rechaza `cupid_test_b` (por diseño).

## Pendiente
- Regenerar contratos (`make contracts`).
- Pruebas aún no escritas: concurrencia acción vs transición, `purge` por CLI, `reconcile_actions`, `seed` con datos reales de la Fase 7.
- Benchmark real (`cupid_bench8`) sin ejecutar; panel estático lo reemplaza C2.
