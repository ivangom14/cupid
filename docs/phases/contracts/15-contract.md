# Contrato de la Fase 15 — subagentes y archivos exclusivos

Orquestador: migración común `0019_production_readiness.py`, modelos ya alineados (`moderation/infrastructure/models.py`, `identity/infrastructure/models.py`), ajustes nuevos en `core/config.py`, valores de prueba en `tests/conftest.py`, `main.py`/registro de módulos si hace falta, `Makefile`, `contracts/`, documentación viva (README, ROADMAP, PROJECT_TREE, ARCHITECTURE, PRODUCT, QUALITY, CHANGELOG, INDEX, CLAUDE.md), ADR 0034–0036, documento de fase.

Reglas comunes: leer CLAUDE.md; no commit/push; no servicios externos; Ruff + mypy --strict; pruebas con PostgreSQL real en la BD asignada (`TEST_DATABASE_URL=postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/<bd>`); textos de UI en español; nunca datos personales ni secretos en logs; no tocar archivos de otro subagente (si hace falta, pedirlo en el informe). Informe final: archivos tocados, decisiones, comandos CLI nuevos (el orquestador los añade al Makefile), pruebas ejecutadas con resultados reales.

| Subagente | Archivos exclusivos | BD de pruebas |
|---|---|---|
| **A — Moderación y MFA** | `modules/moderation/**` (salvo `application/privacy_facts.py`), `modules/safety/application/moderation_facts.py` (nuevo), `apps/admin/**`, `tests/moderation/**`, `tests/security/phase8/**` (solo para adaptar a `mod-2`/justificación) | `cupid_test_a` |
| **B — Identidad, edad, eliminación web, contactos, escáner** | `modules/identity/**` (salvo `application/privacy_facts.py`), `modules/photos/**` (salvo `application/privacy_facts.py`), `core/content_scan/**` (nuevo), `core/public_pages.py` (nuevo), registro en `main.py`, `tests/identity/**`, `tests/photos/**`, `tests/core/**` | `cupid_test_b` |
| **C — Exportación de datos** | `modules/privacy/**` (nuevo), `modules/*/application/privacy_facts.py` (nuevos), `tests/privacy/**` | `cupid_test_c` |
| **D — App móvil y página web de eliminación** (después de B y C) | `apps/mobile/**`, `apps/public-web/cuenta/**` | — |
| **E — Documentación jurídica y de cumplimiento** | `docs/privacy/**` (nuevo), `docs/trust-safety/procedures.md` (nuevo), `docs/trust-safety/age-verification.md`, `apps/public-web/legal/**`, `apps/public-web/assets/**` | — |

## Interfaces acordadas
- **Catálogo `mod-2`** (A): `impersonation` (P1), `extortion` (P0), `non_consensual_intimate` (P0, restringido), `child_sexual_exploitation` (P0, restringido). El servidor expone el catálogo; la app no duplica la lista de categorías permitidas si ya la recibe.
- **MFA** (A): `GET /api/v1/admin/mfa/status`, `POST /api/v1/admin/mfa/verify {code}`, `POST /api/v1/admin/mfa/recovery {code}`; `require_admin` exige sesión elevada en `ADMIN_MFA_ENFORCED_ENVS` o si la cuenta tiene un factor activo (403 `admin_mfa_required` / `admin_mfa_not_enrolled`); desaparece el 503.
- **Edad** (B): `ageDeclarationLocked` en la cuenta; 403 `age_declaration_locked`.
- **Consentimientos** (B): `GET /api/v1/account/consents/history` (cursor).
- **Contactos** (B): `GET /api/v1/legal/contacts` → `{safetyEmail, privacyEmail, childSafetyEmail, supportUrl}` (null si no configurado).
- **Eliminación web** (B): `POST /api/v1/account-deletion/requests`, `POST /api/v1/account-deletion/confirm`, `POST /api/v1/account-deletion/status`; `AccountDeleted` añade `receiptToken`.
- **Páginas públicas** (B monta, D y E escriben): `/legal/privacidad/`, `/legal/terminos/`, `/legal/normas/`, `/legal/seguridad-infantil/`, `/cuenta/eliminar/` desde `apps/public-web/`; CSS compartido `apps/public-web/assets/public.css` (E).
- **Exportación** (C): `POST /api/v1/account/data-export` con la misma confirmación que la eliminación.
