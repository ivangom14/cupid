# Contrato de trabajo — Fase 4 (persistencia de perfiles, fotos e integración)

Escrito por el orquestador (2026-12-10). Fuente de verdad para los subagentes A (perfiles), B (fotos + infraestructura), C (móvil) y D (seguridad). Decisiones: [ADR 0014](../../decisions/0014-almacenamiento-de-fotos.md) (fotos) y [ADR 0015](../../decisions/0015-persistencia-de-perfiles-y-sincronizacion.md) (perfiles, sandbox, consentimientos, sincronización). Si algo del contrato no encaja con el código, **no improvisar en silencio**: aplicar la variante mínima y anotarla en el informe.

## 0. Reglas comunes

- Leer solo lo necesario: este contrato, CLAUDE.md y los archivos que se tocan. No repetir investigaciones.
- **Archivos exclusivos** por subagente (§6). Si hace falta tocar un archivo de otro, se anota en el informe y lo integra el orquestador.
- Python: Ruff + `mypy --strict` + pytest con PostgreSQL real (`cupid_test`, con PostGIS). TS: ESLint + Prettier + tsc + Jest. Nada de SQLite.
- No commits. No borrar volúmenes. Nada de secretos ni datos personales reales (correos `@example.com`, nombres ficticios).
- Informe final en `docs/phases/contracts/04-report-<X>.md` (≤ 120 líneas): archivos, decisiones, desviaciones del contrato, pruebas **ejecutadas** con resultado real, pendientes.

## 1. Modelo de datos (PostgreSQL)

Identidad estable: `accounts.id` (Fase 3). **No** se crea otra identidad de usuario. Fecha de nacimiento: única fuente `accounts.birth_date` (bloqueada tras declararse); la edad se calcula siempre (nunca se almacena).

### 1.1 Migración `0003_profiles` (subagente A; `revision = "0003"`, ya existe vacía)

- `CREATE EXTENSION IF NOT EXISTS postgis` (downgrade no la elimina: puede usarla otra cosa).
- `localities` — catálogo de municipios de España (GeoNames ES, CC BY 4.0, ADM3 con código INE):
  `id text PK` (código INE de 5 dígitos), `name text`, `province text`, `province_code char(2)`, `country char(2) DEFAULT 'ES'`, `population int`, `search_name text` (minúsculas sin tildes), `location geography(Point,4326)` (aproximada: centro del municipio). Índices: `search_name text_pattern_ops` (prefijo), `(population DESC)`, GiST `location`. Carga reproducible desde `apps/api/src/cupid_api/modules/profiles/infrastructure/data/localities_es.csv` (generado por `infra/scripts/build-localities.py` a partir de `ES.zip`; el CSV se versiona). La migración lo carga (upsert idempotente con la misma función que el CLI `localities-sync`).
- `profiles` — `account_id uuid PK FK accounts ON DELETE CASCADE`, `first_name text NULL`, `locality_id text NULL FK localities ON DELETE RESTRICT`, `gender text NULL` (sensible), `bio text NOT NULL DEFAULT ''`, `occupation text NULL`, `is_cupid bool`, `is_seeking bool`, `version int NOT NULL DEFAULT 1`, `created_at`, `updated_at` (timestamptz). CHECK: `is_cupid OR is_seeking`, longitudes (= `PROFILE_LIMITS`), `gender IN (...)`. Índice parcial `(gender) WHERE is_seeking` (para la Fase 5).
- `profile_interests(account_id, interest_id text, position smallint)` PK `(account_id, interest_id)`, UNIQUE `(account_id, position)`, índice `(interest_id)`. Igual `profile_lifestyle` y `profile_traits`. FK a `profiles ON DELETE CASCADE`.
- `profile_prompts(account_id, question_id text, answer text, position smallint)` PK `(account_id, question_id)`.
- `search_preferences(account_id PK FK profiles CASCADE, genders text[] NOT NULL, any_gender bool, age_min smallint, age_max smallint, max_distance_km smallint, version int, updated_at)`. CHECK: `18 <= age_min <= age_max <= 99`, distancia en rango, `NOT (any_gender AND cardinality(genders) > 0)`, `genders <@ ARRAY[...]`. Índice GIN `(genders)`.
- `onboarding_drafts(account_id PK FK accounts CASCADE, step text, values jsonb, revision int, updated_at)`. CHECK `pg_column_size(values) <= 32768`. JSON justificado: texto **tal como se escribe**, nunca se consulta ni se publica.
- Ids del catálogo (`interest_id`, `gender`, …) se validan en la aplicación (catálogo en código); los CHECK de BD cubren solo enumerados pequeños y estables (`gender`, `step`).

### 1.2 Migración `0004_photos` (subagente B; `revision = "0004"`, `down_revision = "0003"`)

`profile_photos`: `id uuid PK`, `account_id uuid FK accounts ON DELETE CASCADE`, `client_upload_id uuid NOT NULL`, `status text` ∈ `pending_upload | processing | ready | failed | deleted`, `position smallint NULL` (solo `ready`; 0 = principal), `replaces_photo_id uuid NULL`, `storage_key text UNIQUE NOT NULL` (aleatorio, 32 hex; nunca derivado de datos del usuario), `mime_type text` (de la variante servida), `width/height int NULL` (de la variante `full`), `byte_size int NULL`, `crop_x/crop_y/crop_width/crop_height double precision NULL` (todos o ninguno, CHECK), `moderation_status text DEFAULT 'not_reviewed'`, `failure_code text NULL`, `created_at`, `updated_at`, `ready_at`, `deleted_at`.
UNIQUE `(account_id, client_upload_id)`; UNIQUE `(account_id, position)` **DEFERRABLE INITIALLY IMMEDIATE**; CHECK `position BETWEEN 0 AND 5`; CHECK `status <> 'ready' OR position IS NOT NULL` (salvo la fila sustituta en la misma transacción); índice `(account_id, status)`; índice parcial `(deleted_at) WHERE status = 'deleted'` (barrido).
Al eliminar la cuenta las filas **no** se borran en cascada (la cuenta queda como lápida): se marcan `deleted` para que el mantenimiento borre los ficheros.

## 2. API (todas bajo `/api/v1`, JSON camelCase, errores `application/problem+json`)

Identidad **solo** del token (`require_ready_account`). Ningún endpoint acepta un id de cuenta. Los modelos de entrada usan `extra="forbid"` (campos inesperados ⇒ 422). Códigos de error en `code` (`ProfileErrorCode`) además de `errors: FieldError[]` en 422.

### 2.1 Perfiles (A) — esquemas en `modules/profiles/presentation/schemas.py` (escritos por el orquestador)

| Método y ruta | Cuerpo → respuesta | Errores |
|---|---|---|
| `GET /me/profile` | → `MyProfile` (siempre 200; sin fila ⇒ `profileStatus: not_started`, roles por defecto `cupid=true, seeking=false` **sin crear fila**) | 401/403 |
| `PATCH /me/profile` | `ProfileUpdate {expectedVersion?, basics?, about?, prompts?}` → `MyProfile`. Secciones presentes sustituyen a las guardadas. Crea la fila si no existe | 422 `validation_failed`; 409 `version_conflict` (cuerpo con `currentVersion`); 403 `consent_required` (género sin consentimiento) |
| `PUT /me/roles` | `RolesUpdate {cupid, seeking}` → `MyProfile`. Crea la fila si no existe | 422 (ninguno activo); 403 `consent_required` (activar `seeking` sin consentimiento) |
| `PUT /me/preferences` | `SearchPreferencesInput {expectedVersion?, genders, anyGender, ageMin, ageMax, maxDistanceKm}` → `MyProfile` | 422; 409; 403 `consent_required` |
| `GET /me/profile/preview` | → `PublicProfileView` (proyección pública del propietario) | 422 si falta nombre (o fecha en la cuenta) |
| `GET /me/onboarding-draft` | → `OnboardingDraftEnvelope {draft: OnboardingDraft \| null}` | |
| `PUT /me/onboarding-draft` | `OnboardingDraftInput {step, values, expectedRevision?}` → `OnboardingDraft {step, values, revision, updatedAt}` | 422 (paso desconocido, > 32 KiB, no objeto); 409 `version_conflict` |
| `DELETE /me/onboarding-draft` | → 204 | |
| `GET /catalog/localities?q=&limit=` | → `LocalityOption[]` (`{id, name, province}`), público, prefijo sin tildes, ≥ 2 caracteres, `limit ≤ 20`, orden por población | 422 |
| `GET /catalog/profile` | (existente) sin `image/heic` en `photoMimeTypes`; límites nuevos de fotos y borrador | |

`MyProfile`: `profileStatus` (`not_started | incomplete | complete`), `roles`, `basics {firstName, birthDate (de la cuenta, privada), city: LocalityOption|null, gender}`, `about`, `prompts`, `preferences: SearchPreferences|null` (con `version`), `declaredAge`, `ageVerified=false`, `completeness`, `eligibility`, `photoCount`, `updatedAt`, `version`. **Sin** fotos (se piden en `GET /me/photos`).
`eligibility`: `seekingRequested`, `profileComplete`, `consentGranted`, `accountActive`, `ageConfirmed`, `eligible` (= completo ∧ consentimiento ∧ activa ∧ edad), `visible` (= solicitado ∧ elegible), `blockers: EligibilityBlocker[]`. Se **calcula** en el servidor en cada lectura (no se almacena: sin deriva). El cliente nunca la envía.
Proyecciones (dominio, con pruebas; solo la del propietario tiene endpoint en la Fase 4): `to_owner_view`, `to_preview` (= pública), `to_cupid_view` (pública sin distancia), `to_recipient_view` (pública + distancia aproximada redondeada, «a unos N km»).

### 2.2 Fotos (B) — esquemas en `modules/photos/presentation/schemas.py` (escritos por el orquestador)

| Método y ruta | Cuerpo → respuesta | Errores |
|---|---|---|
| `GET /me/photos` | → `PhotoMeta[]` (solo `ready`, por `position`) | |
| `POST /me/photos/uploads` | `PhotoUploadRequest {clientUploadId, mimeType, byteSize, crop?, replacesPhotoId?}` → `PhotoUpload {photoId, status, uploadPath, expiresAt, photo: PhotoMeta\|null}`. **Idempotente** por `clientUploadId` (repetir devuelve la misma reserva o la foto ya lista). Reserva hueco: activas (`pending_upload/processing/ready` sin `replacesPhotoId`) ≤ 6 con `pg_advisory_xact_lock` por cuenta | 409 `photo_limit_reached`; 404 `not_found` (sustituida ajena/inexistente); 422; 429 `rate_limited` |
| `PUT /me/photos/{photoId}/content` | Cuerpo binario (`Content-Type` `image/jpeg\|png\|webp`; `Content-Length` obligatorio) → `PhotoMeta`. Lectura en streaming con corte al superar el máximo. Reintento tras `failed` permitido; si ya está `ready` devuelve la foto (idempotente) | 413 `file_too_large`; 415 `unsupported_media_type`; 422 (`invalid_image`, `too_small`, `dimensions_too_large`, `invalid_aspect`); 409 `upload_not_pending` (eliminada/caducada); 404 |
| `PATCH /me/photos/{photoId}` | `PhotoCropUpdate {crop}` → `PhotoMeta` | 422 `invalid_crop`; 404 |
| `PUT /me/photos/order` | `PhotoOrder {photoIds}` (permutación exacta de las `ready`) → `PhotoMeta[]`; la primera es la principal | 422/409 si la lista está desfasada |
| `DELETE /me/photos/{photoId}` | → 204 (también cancela una subida pendiente). Recompacta posiciones | 404 |
| `GET /media/photos/{photoId}/{variant}?exp=&sig=` | Sin cabecera de autorización (sirve `<img>`): firma HMAC-SHA-256 de `photoId|variant|exp` con `settings.media_signing_key()`; además comprueba en BD foto `ready`, no eliminada y cuenta activa ⇒ revocación inmediata. `variant ∈ {full, thumb}`. Cabeceras: `Cache-Control: private, max-age=<restante>`, `X-Content-Type-Options: nosniff`, `Content-Type: image/webp` | 404 (firma inválida, caducada o foto no disponible: misma respuesta) |

`PhotoMeta`: `id, position, width, height, mimeType, byteSize, processingStatus, moderationStatus, crop, urls {full, thumb}` (rutas **relativas** a la API: `/api/v1/media/...`), `urlsExpireAt`, `createdAt`. `exp` alineado a intervalos (`media_url_ttl_seconds`, 6 h por defecto) para que las URL sean estables y cacheables dentro del intervalo.

### 2.3 Procesamiento de imágenes (B)

Pillow (única dependencia nueva del backend). Se rechaza HEIC/HEIF en el servidor: iOS y Safari los convierten a JPEG al elegir (el cliente pide la representación compatible). Pasos: tamaño real en streaming (≤ `photoMaxBytes`, 10 MiB) → formato real por cabecera (JPEG/PNG/WebP; el MIME declarado debe coincidir con la familia) → dimensiones antes de decodificar (lado menor ≥ 320, lado mayor ≤ 8000, ≤ 40 MP, proporción ≤ 3:1) → decodificación protegida (bomba de descompresión = error) → `ImageOps.exif_transpose` (respeta la orientación) → RGB (alfa sobre blanco) → variantes **sin recortar** (el encuadre sigue siendo metadato sobre la imagen completa, ADR 0012): `full` (lado mayor ≤ 2048) y `thumb` (lado mayor ≤ 512), WebP calidad ~82, **sin EXIF/GPS** (no se copia ningún metadato). El original subido no se conserva. Procesado en hilo (`anyio.to_thread`) con semáforo `photo_processing_concurrency`. El `crop` de la reserva se valida contra las dimensiones procesadas; si no encaja, se guarda `null` (el cliente lo detecta y avisa).

### 2.4 Almacenamiento y coherencia (B)

Puerto `ObjectStorage` (`put_atomic(key, variant, bytes)`, `open(key, variant)`, `delete(key)`, `exists`, `iter_keys()`), adaptador `LocalFileStorage` (`media_root/photos/<2 hex>/<key>/<variant>.webp`, escritura a temporal + `fsync` + `os.replace`, permisos 0700/0600, clave validada `^[0-9a-f]{32}$`). Adaptador S3 **no** implementado (documentado en el ADR). Orden: reserva (fila `pending_upload`) → `processing` → ficheros → `ready` en una transacción. Eliminación: fila `deleted` (acceso cortado al instante) → borrado físico tras `photo_delete_grace_seconds` por el mantenimiento → borrado de la fila. Mantenimiento (`run_photo_maintenance`, idempotente, `pg_try_advisory_lock`): caduca reservas > `photo_pending_ttl_seconds`, borra ficheros de filas `deleted`/`failed` vencidas, borra huérfanos (claves sin fila, con antigüedad > 1 h), marca `failed` las `ready` sin fichero (`reconcile`). Bucle en el `lifespan` de la API cada `photo_maintenance_interval_seconds` y CLI `python -m cupid_api.modules.photos.cli maintenance|check`.

## 3. Ciclo de vida de la cuenta y consentimientos (orquestador define; A y B implementan oyentes)

`modules/identity/application/lifecycle.py` (orquestador): protocolo `AccountLifecycleListener` con `on_account_deleted(session, account_id, now)` y `on_consent_changed(session, account_id, kind, granted, now)`; `IdentityContainer.listeners`. `IdentityService.delete_account` y `update_consents` los llaman **dentro de la misma transacción** antes del `commit`. Lectura para otros módulos: `modules/identity/application/facts.py` → `account_facts(session, account_id) -> AccountFacts(birth_date, age_status, status, sensitive_consent_granted)`.
- **Busco pareja exige `sensitive_profile_data` vigente** (activar `seeking`, guardar `gender` o `preferences`). Exclusivamente Cupido: no se le pide nada de esto.
- **Retirada** de `sensitive_profile_data` (oyente de A): `is_seeking=false` (y `is_cupid=true` si quedaría sin roles), `gender=NULL`, borra `search_preferences`. Se informa en la app antes de retirar. Política provisional pendiente de revisión jurídica.
- **Eliminación de cuenta**: A borra `profiles` (cascada: intereses, rasgos, estilo, preguntas, preferencias) y `onboarding_drafts`; B marca todas las fotos `deleted` y, tras el commit, intenta el borrado físico (el mantenimiento reintenta). `AccountDeleted` gana `storageCleanupPending: bool` (lo calcula B con `pending_storage_cleanup(session, account_id)`).

## 4. App móvil (C)

- **Fuente de datos por ámbito** (`createRepositories(scope)`): `demo` ⇒ mock (como hoy, nada de API); `account` ⇒ repositorios **api**: `me` por HTTP; `cupid` y `recommendations` devuelven listas vacías **reales** (estados vacíos «Todavía no hay parejas disponibles para evaluar» / «Tus recomendaciones aparecerán aquí»), sin catálogo ficticio ni insignia «Demo». Nunca se recurre al mock si la API falla: error visible con «Reintentar».
- Interfaz de repositorio y tipos de dominio: `data/repositories.ts` y `domain/profile/types.ts` (escritos por el orquestador; ver archivos). Roles: `SessionProvider` los lee/escribe con `me.getRoles/setRoles` en cuentas (servidor = fuente de verdad); en demo, como hoy. Tutorial visto y actividad local siguen locales por ámbito.
- **Fotos**: `PhotoManager` ejecuta cada operación contra el repositorio (`uploadPhoto`, `updatePhotoCrop`, `reorderPhotos`, `deletePhoto`) y solo actualiza la lista con la respuesta. Estados visibles: «Subiendo… N %», «Procesando…», error con «Reintentar» y «Descartar»; cancelación; `clientUploadId` estable por intento para no duplicar; la sustituta no borra la anterior hasta que el servidor confirma. En demo, las operaciones son locales (como hoy). Subida binaria con `XMLHttpRequest` (progreso en web; en nativo si el motor lo emite) a `uploadPath`; URLs relativas ⇒ base de la API. Selector: `preferredAssetRepresentationMode` compatible (JPEG) en iOS.
- **Fecha de nacimiento**: en cuentas, solo lectura (de la cuenta) en el asistente y la edición. **Ciudad**: selector con búsqueda (`me.searchLocalities`), API en cuentas y lista local pequeña en demo; se guarda `cityId`.
- **Consentimiento** `sensitive_profile_data`: al activar «Busco pareja» (asistente o Perfil) si no está vigente, tarjeta clara con casilla y enlace al documento (borrador jurídico) → `updateConsents`. Retirar en Privacidad avisa de lo que se borra.
- **Sincronización**: TanStack Query con `staleTime` corto (30 s), `refetchOnWindowFocus`/`AppState` activo, invalidación tras cada mutación; `expectedVersion` en perfil y preferencias; ante `version_conflict`: aviso «Se ha actualizado desde otro dispositivo…», recarga y conserva lo que el usuario estaba escribiendo para que decida guardar de nuevo. Borrador: PUT con *debounce* (≥ 1,5 s) y en cada cambio de paso; indicador «Guardando… / Cambios guardados / Sin conexión: cambios pendientes». Al cerrar sesión: cancelar consultas y subidas, limpiar caché (ya existe por ámbito).
- **Datos locales previos** (claves `demo.my-profile.v2` / `demo.profile-draft.v2` del ámbito de la cuenta): si el servidor está `not_started` y existen, ofrecer «Usar los datos guardados en este dispositivo» (precarga el asistente; nada se envía hasta que el usuario guarda; fotos **no** se importan: aviso para volver a añadirlas) o «Empezar de cero». Las claves locales se borran solo tras guardar con éxito en el servidor o al elegir «Empezar de cero». Nunca en demo; nunca muestras ficticias.

## 5. Seguridad (todos; D revisa)

BOLA en todas las rutas con ids (fotos de otra cuenta ⇒ 404 idéntico a inexistente), `extra=forbid`, sin datos privados en `PublicProfileView`, sin `X-Dev-User-Id`, límites de tamaño/píxeles/frecuencia, carreras del límite de 6, URLs firmadas no reutilizables tras eliminar, logs sin cuerpos, nombres ni tokens.

## 6. Reparto de archivos (exclusivos)

| Subagente | Archivos |
|---|---|
| **Orquestador** | `core/config.py`, `main.py`, `api/v1/router.py`, `contracts.py`, `modules/identity/application/{lifecycle,facts}.py` y sus llamadas en `service.py`/`container.py`, esquemas y *stubs* de `profiles/presentation/schemas.py` y `photos/presentation/schemas.py`, `contracts/*`, `data/repositories.ts`, `domain/profile/types.ts`, documentación de `docs/**` (salvo informes) |
| **A — perfiles** | `modules/profiles/**` (salvo `presentation/schemas.py`: cambios solo anotados), `migrations/versions/0003_profiles.py`, `infra/scripts/build-localities.py`, `tests/profiles/**`, pruebas del sandbox retirado (`tests/identity/test_dependencies_sandbox.py`, `tests/test_config.py`, `tests/security/**` solo lo que dependa del sandbox), `contracts/validation-cases.json` |
| **B — fotos e infra** | `modules/photos/**` (salvo `presentation/schemas.py`), `migrations/versions/0004_photos.py`, `tests/photos/**`, `pyproject.toml`/`uv.lock` (Pillow), `docker-compose.yml`, `Makefile`, `infra/scripts/{backup,restore}.sh`, `apps/api/Dockerfile`, `apps/api/.env.example` |
| **C — móvil** | `apps/mobile/**` salvo `data/repositories.ts`, `domain/profile/types.ts` y `src/contracts/*.generated.ts` |
| **D — seguridad** | `apps/api/tests/security/phase4/**`, `apps/mobile/src/test/phase4Security.test.ts(x)`, informe D |

## 7. Interfaz entre perfiles y fotos (B implementa, A consume)

`modules/photos/application/queries.py` (B): 
- `async def count_ready_photos(session: AsyncSession, account_id: UUID) -> int`
- `async def photo_summaries(session: AsyncSession, account_id: UUID, signer: MediaUrlSigner, now: datetime) -> list[PhotoSummary]` con `PhotoSummary(id, position, width, height, full_url, thumb_url, crop: tuple[float, float, float, float] | None)` (solo `ready`, por posición). `MediaUrlSigner` se obtiene de `app.state.photos.signer`.
A define en `profiles/application` un `Protocol` equivalente (`PhotoDirectory`) y lo conecta en `install_profiles` con las funciones de B; en sus pruebas puede usar un doble. Dirección de dependencia: perfiles → fotos (aplicación). Fotos solo usa el vocabulario publicado del catálogo de perfiles (`profiles.domain.catalog`: tipos MIME, estados, `PROFILE_LIMITS`, `ValidationCode`, `ProfileErrorCode`, `PhotoVariant`).

## 8. Pruebas: base de datos compartida

`tests/identity/conftest.py` aplica `alembic upgrade head` y trunca con `TRUNCATE accounts … CASCADE` (las tablas nuevas que referencian `accounts` se vacían en cascada; `localities` no). Los `conftest.py` de `tests/profiles/`, `tests/photos/` y `tests/security/phase4/` reutilizan esas fixtures importándolas (`from tests.identity.conftest import …`). Cada subagente crea sus propios ayudantes para obtener una cuenta lista (registro + verificación + edad) sin tocar los de otros.
