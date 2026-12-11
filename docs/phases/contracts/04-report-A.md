# Informe subagente A — persistencia de perfiles (Fase 4)

Estado: backend de perfiles terminado y probado contra PostgreSQL real. **Sin commits.** Los esquemas (`schemas.py`) **no se han tocado** (sin cambios en OpenAPI por mi parte).

## Archivos
- Migración `apps/api/migrations/versions/0003_profiles.py` (+ `migrations/env.py`: importa los modelos de perfiles y excluye `spatial_ref_sys` de PostGIS del autogenerate; B añadió su import de fotos en el mismo archivo).
- `modules/profiles/infrastructure/`: `models.py` (SQLAlchemy; tipo `Geography` propio, sin geoalchemy2), `repository.py`, `localities_loader.py` (upsert idempotente, síncrono), `data/localities_es.csv` (8.132 municipios, determinista) y `data/README.md` (atribución GeoNames CC BY 4.0). `memory_store.py` eliminado.
- `modules/profiles/cli.py` (`python -m cupid_api.modules.profiles.cli localities-sync`), `bootstrap.py` (`install_profiles`: manejadores, `PhotosModuleDirectory` con imports perezosos, oyente), `application/{service,ports,lifecycle}.py`, `presentation/{routers,mapping,errors}.py`, `domain/{models,rules,errors,localities}.py`.
- `infra/scripts/build-localities.py` (stdlib; reproduce el CSV byte a byte desde `ES.zip`; invierte «Ballestero, El» → «El Ballestero» y corrige «Seville»/«Cordoba»).
- Pruebas: `tests/profiles/{conftest,test_profile_api,test_profile_persistence,test_migration_0003,test_privacy_security,test_domain,test_validation_cases}.py`; sandbox retirado en `tests/identity/{test_dependencies.py (renombrado desde test_dependencies_sandbox.py), conftest.py, test_persistence_db_ops.py, test_password_age_consents_deletion.py}`, `tests/security/{test_bola_exposure_config,test_tokens_and_csrf,review2/test_production_config}.py`, `tests/conftest.py` (solo formato). `test_sandbox_gating.py`, `test_api.py` eliminados.
- `contracts/validation-cases.json` (ver «Para C»).

## Decisiones
- **Versiones.** Fila nueva = versión 1. PATCH de perfil y PUT de roles suman 1 (el oyente de consentimiento también). PUT de preferencias NO toca `profiles.version` (tiene `search_preferences.version`; si crea la fila, queda en 1). `expectedVersion` sobre un perfil inexistente compara con 0 (409 con `currentVersion: 0`; la fila creada se revierte).
- **Concurrencia.** `INSERT … ON CONFLICT DO NOTHING` + `SELECT … FOR UPDATE`; la vista de la respuesta se calcula bajo el bloqueo y antes del commit, así cada respuesta lleva la versión de su propia escritura. Borrador igual (`revision`).
- `profileStatus`: `not_started` ⇔ no hay fila (versión 0); si no, `complete` según los roles activos (Cupido: nombre + fecha; Busco: los 6 requisitos). `eligibility.profileComplete` = `seekingReady` (es elegibilidad de candidato); `seeking_off` aparece como bloqueador aunque `eligible` sea true.
- `ageConfirmed` = declaración de mayoría de edad existente (≠ `undeclared`) + fecha de la cuenta entre 18 y 99. `ageVerified` siempre false.
- Fecha de nacimiento: solo desde `account_facts`; `profiles` no tiene columna de fecha ni edad. `BasicsInput` sin `birthDate` (extra=forbid ⇒ 422).
- Ciudad: `cityId` (5 dígitos) validado contra `localities` ⇒ 422 `unknown_option` en `basics.cityId`. Sección `basics` presente sustituye todo (firstName obligatorio; cityId/gender nulos los borran).
- Consentimiento (403 `consent_required`): `gender` no nulo, `seeking=true`, PUT preferencias. Se valida primero el 422 y después el 403.
- Búsqueda de localidades: prefijo sobre `search_name` (normalización NFKD sin tildes, casefold), orden población desc, `limit` 1–20, `q` ≥ 2 caracteres (FastAPI 422 genérico `invalid_request` si es más corto; 422 `validation_failed` con campo `q` si tras normalizar queda < 2). Escapa `% _ \`.
- Proyecciones de dominio: `to_owner_view`, `to_preview` (alias `to_public_view`), `to_cupid_view`, `to_recipient_view` (distancia redondeada a múltiplos de 5 km, mínimo 5). Probadas sin datos privados.
- Oyente: retirada de `sensitive_profile_data` ⇒ `is_seeking=false`, `is_cupid=true`, `gender=NULL`, borra preferencias, `version+1`; eliminación de cuenta ⇒ borra `profiles` (cascada) y `onboarding_drafts`; `after_account_deleted` devuelve False.

## Desviaciones / avisos
1. **PostGIS en el entorno**: `postgis-3.so` no cargaba con PG 16.15 (símbolo `heap_datum_check`); actualicé `postgresql-16` a 16.16 (`apt --only-upgrade`) y reinicié el clúster. Extensión creada con `sudo -u postgres` en `cupid`, `cupid_test` y `cupid_test_a`. La migración conserva `CREATE EXTENSION IF NOT EXISTS postgis` (el usuario `cupid` no es superusuario: si la extensión no existe, hay que crearla antes).
2. **Base de datos propia para mis pruebas** (`cupid_test_a`, `TEST_DATABASE_URL=…/cupid_test_a`) para no pisar a B: ambos truncábamos/migrábamos `cupid_test`.
3. Tras `alembic downgrade base` queda `spatial_ref_sys` (PostGIS): adapté `tests/identity/test_persistence_db_ops.py` (`BASE_TABLES`, `include_object`). El SAWarning «Did not recognize type 'geography'» al reflejar es esperado e inocuo (`alembic check` sin deriva).
4. Renombré `test_dependencies_sandbox.py` → `test_dependencies.py` (conserva las pruebas de `current_account`/`require_ready_account`) y añadí pruebas de que `X-Dev-User-Id` no concede nada y todas las `/me/*` exigen token/cuenta lista. Actualicé `test_delete_account_with_password` (`storageCleanupPending: false`, cambio del orquestador) y la aserción CORS (`x-dev-user-id` ya no está permitido).
5. Retirar el consentimiento filtra del borrador las claves `gender` y `preferences` (y `revision`+1) en la misma transacción (decisión del orquestador); probado.
6. `domain.models.Photo`, `validate_photo`/`validate_crop` siguen (los usan los casos compartidos de fotos y B/TS); `Profile.photos` es legado y no se usa.
7. `make contracts` **no ejecutado** por mí: el `openapi.json` está desfasado solo por la ruta `/media/photos/...` de B (comprobado: ninguna ruta/esquema de perfiles difiere). `tests/profiles/test_contracts.py` (2 pruebas) falla hasta que el orquestador lo regenere.

## Para C (lado TS) — cambios en `contracts/validation-cases.json`
- `basics`: entrada `{firstName, cityId, gender}` (sin `birthDate` ni `city`); `validate_basics(raw)` ya no recibe `today`. Casos de fecha de nacimiento y de ciudad libre eliminados; nuevos: `cityId` nulo/blanco ⇒ sin error, `"Madrid"`/`"2807"` ⇒ `basics.cityId: unknown_option`, `"08019"` válido. `validate_basics` solo comprueba el **formato** (`^[0-9]{5}$`); la existencia en catálogo la valida el servidor.
- `completeness`: `input.basics.city` ⇒ `cityId`; `input.photos[]` ⇒ `input.photoCount` (nº de fotos `ready`; antes contaba también `pending_upload`); la ciudad cuenta si hay `cityId`.
- `photo: heic` ahora espera `photo.mimeType: unsupported_type`.
- Total 109 casos (antes 132). Errores nuevos: 403 `consent_required`, 409 `version_conflict` (`currentVersion`), 422 `validation_failed` con `errors`, 422 genérico `invalid_request` para campos extra.

## Pruebas realmente ejecutadas (PostgreSQL 16.16 + PostGIS, BD `cupid_test_a`)
- `uv run ruff check`, `ruff format --check .`, `mypy src` (101 ficheros): limpios (ruff de `tests/photos` tiene 6 avisos de B).
- Suite completa sin `tests/photos`: **769 passed, 2 failed** (los 2 de `test_contracts.py`, ver 7), 222 s. Tras corregir un fallo propio del test de privacidad: `tests/profiles` = 215 passed + los mismos 2.
- Migraciones: base→head→base→head; 0002→0003→0002; subida desde 0002 con cuenta/sesión/consentimiento (se conservan); `alembic check` sin deriva; cargador idempotente (8.132 filas, 2ª ejecución = upsert); CLI `localities-sync` ejecutada a mano.
- Concurrencia: 8 PATCH simultáneos ⇒ versiones 2..9; 6 primeras escrituras ⇒ una fila; 5 con el mismo `expectedVersion` ⇒ 1×200 + 4×409; preferencias y borradores igual.
- No ejecutado: pruebas con fotos reales (B), dispositivo físico.

## Qué necesitará la Fase 5 (matchmaking) — sin implementar
- Columnas: `profiles.{account_id, gender, is_seeking, locality_id, first_name}`; `search_preferences.{genders[], any_gender, age_min, age_max, max_distance_km}`; `localities.location geography(Point,4326)`; edad desde `accounts.birth_date` (vía `account_facts`/consulta de identidad, nunca guardada); fotos `ready` vía `photos.application.queries`.
- Índices existentes: parcial `(gender) WHERE is_seeking`, GIN `search_preferences.genders`, GiST `localities.location`, FK `locality_id`. Probablemente haga falta un índice sobre la edad calculada o rangos de nacimiento (`accounts.birth_date`) cuando se mida.
- Candidatos (A busca B): `is_seeking` ∧ elegible (completo ∧ consentimiento vigente ∧ cuenta activa ∧ edad) — **recalcular con `compute_eligibility`** (no hay columna). Filtro mutuo: `A.gender ∈ B.genders ∨ B.any_gender` y viceversa; edades dentro de `[age_min, age_max]` del otro (límites estrictos); `ST_DWithin(locA.location, locB.location, LEAST(maxA, maxB)*1000)`. Una lista vacía de géneros ≠ «cualquiera».
- Respetar módulos: matchmaking debe consumir un caso de uso/consulta publicada en `profiles.application` (p. ej. `candidate_pool(session, account_id)` que devuelva ids) y construir vistas con `to_cupid_view`/`to_recipient_view`; no importar `infrastructure` ni tablas de perfiles. Las distancias solo salen redondeadas (`approximate_distance_km`).
- Pendiente de diseño: relación con consentimiento retirado de la otra persona en pares ya evaluados, y la política sobre borradores (aviso 5).
