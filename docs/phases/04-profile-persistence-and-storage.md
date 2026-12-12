# Fase 4 — Persistencia real de perfiles, fotos e integración frontend-backend

Estado: ✅ validada de forma suficiente por el propietario al autorizar la Fase 5 (2026-12-11; sin registro individual de P1–P24)
Fechas: 2026-12-10 · Rama `claude/cupii-fase-1-dev-n21oq8` (base `7542fb6`) · Commits: `3e98ecc` (autorizado por el propietario el 2026-12-11), `8b4d865` (corrección tras la primera prueba en iPhone)
Contrato de trabajo: [contracts/04](contracts/04-contract.md) · Decisiones: [ADR 0014](../decisions/0014-almacenamiento-de-fotos.md) (fotos) · [ADR 0015](../decisions/0015-persistencia-de-perfiles-y-sincronizacion.md) (perfiles, sandbox, consentimiento, sincronización)

## Objetivo

Que todos los datos del perfil de una cuenta autenticada (perfil, roles, preferencias, intereses, preguntas, borrador y fotos con su encuadre) vivan en el servidor (PostgreSQL + almacenamiento de ficheros), se recuperen desde cualquier dispositivo, sobrevivan a reinicios y se eliminen correctamente con la cuenta. El modo demo queda completamente separado. Sin matchmaking, evaluaciones reales ni matches.

## Estado inicial verificado (2026-12-10)

- Rama `claude/cupii-fase-1-dev-n21oq8`, árbol limpio. Últimos commits: `7542fb6` (Fase 3: «Salir de la demo», posterior a la referencia comunicada), `458b7d7` (registro documental), `01845cf` (Fase 3 funcional). Referencias comunicadas verificadas.
- Línea base real (`make check`, salida 0): API **792 passed, 0 skipped**; app **769/769** (66 suites; +1 respecto a la referencia por `7542fb6`); contratos al día. Total **1.561**.
- **Aceptación de la Fase 3:** el propietario la ha probado y la acepta de forma general al autorizar la Fase 4 (2026-12-10). No consta la ejecución individual de toda la batería A1–A27; durante su validación encontró y se corrigió la falta de «Salir de la demo».
- Entorno del contenedor: PostgreSQL 16 local (se instaló PostGIS 3 en el clúster local para igualar Docker/CI); Docker disponible para pruebas de Compose.

## Alcance

Dentro: bloques 4A–4E (abajo). Fuera: generación de parejas, evaluaciones y recomendaciones reales, matches, chat, ranking, niveles, insignias, recompensas, notificaciones, monetización, despliegue público, microservicios, Kubernetes, Apple/Google reales (sin credenciales), exportación de datos (RGPD; queda pendiente antes de la beta).

## Dependencias

Fase 3 (cuentas, `require_ready_account`, consentimientos versionados, eliminación de cuenta, ámbitos locales por cuenta). Fase 2E (onboarding simplificado, editor de encuadre, preferencias como límites, sin intenciones).

## Bloques

| Bloque | Contenido | Criterios de aceptación | Estado |
|---|---|---|---|
| 4A | Arquitectura y contratos: ADR 0014/0015, esquemas Pydantic y rutas (*stubs*) → OpenAPI → TS, interfaz de repositorios móvil, ciclo de vida de la cuenta entre módulos, reparto | Contratos generados; contrato de subagentes | ✅ |
| 4B | Persistencia de perfiles (A): migración `0003_profiles`, municipios, repositorio PostgreSQL, rutas `/me/*`, consentimiento, borrador, elegibilidad | Migraciones reproducibles; pytest con PostgreSQL real | 🧪 |
| 4C | Fotos (B): migración `0004_photos`, almacenamiento local tras puerto, procesado Pillow, URL firmadas, mantenimiento, backup/restore | Límite 6 concurrente; sin EXIF; acceso autorizado; huérfanos | 🧪 |
| 4D | Integración móvil (C): repositorios api por ámbito, subida con progreso, roles del servidor, selector de ciudad, consentimiento, sincronización, importación local | Sin mock en cuentas; aislamiento; pruebas Jest | 🧪 (Chromium emulado) |
| 4E | Seguridad (D), E2E multicontexto, rendimiento, infraestructura, documentación | `make check` verde; E2E real; hallazgos corregidos | 🧪 |

## Decisiones (resumen; detalle en los ADR)

- **Persistencia:** tablas normalizadas por `accounts.id`; fecha de nacimiento solo en la cuenta; completitud/elegibilidad calculadas (no almacenadas); `expectedVersion` en perfil y preferencias.
- **Ubicación:** catálogo local de municipios (GeoNames ES, código INE, CC BY 4.0) con `geography(Point)` aproximado; sin GPS.
- **Fotos:** ficheros locales tras el puerto `ObjectStorage` (S3 después), Pillow, WebP sin metadatos, variantes `full`/`thumb` sin recortar (encuadre como metadato), sin HEIC en el servidor (los clientes entregan JPEG), URL firmadas + comprobación en BD, borrado diferido y mantenimiento.
- **Sandbox retirado**; `/me/*` real con `require_ready_account`.
- **Consentimiento `sensitive_profile_data` obligatorio para «Busco pareja»**; su retirada desactiva el rol y borra género y preferencias (provisional, revisión jurídica).
- **Datos locales previos:** perfiles limpios + importación explícita al asistente (sin fotos).

## Registro progresivo

- **2026-12-10 · 4A.** Contexto recuperado; línea base 792 + 769; PostGIS instalado en el PostgreSQL local; GeoNames ES verificado (8.132 municipios ADM3 con código INE). ADR 0014 y 0015; `config.py` (ajustes de medios, sandbox retirado); `identity`: `lifecycle.py` (oyentes), `facts.py` (lectura para otros módulos), llamadas en `update_consents`/`delete_account`, `AccountDeleted.storageCleanupPending`; esquemas y *stubs* de `profiles` y `photos`; `main.py`/`router.py`; `make contracts`; tipos de dominio e interfaz `MyProfileRepository` móviles. Subagentes A, B y C lanzados en paralelo.
- **2026-12-10 · 4B–4D.** Subagentes A (perfiles), B (fotos e infraestructura) y C (móvil) terminados; informes [A](contracts/04-report-A.md), [B](contracts/04-report-B.md), [C](contracts/04-report-C.md). Integración del orquestador: `make contracts`; alias `SearchPreferences = Omit<StoredSearchPreferences, 'version'>` (el contrato ya no lo exporta); la BD de desarrollo `cupid` de este contenedor se había migrado a 0004 con el 0003 aún vacío (`downgrade 0003` → `stamp 0002` → `upgrade head`). `make check` verde: API 849, app 822/822.
- **2026-12-10 · 4E (E2E).** Escenario de API real (`infra/e2e/phase4_multidevice.py`, dos cuentas + Mailpit) y recorrido en Chromium contra la API real. Fallos reales encontrados y corregidos:
  1. el `PUT` del contenido de una foto **ajena** respondía 415 antes que 404 → la propiedad se comprueba antes que cabeceras y cuerpo (`test_foreign_upload_is_404_before_any_header_or_body_check`);
  2. la insignia DEMO aparecía en el asistente de una cuenta real → `DemoBadge` se oculta con fuente `api` (`useDataSourceKind`);
  3. tras iniciar sesión se saltaba «Elige cómo usar cupii» porque `GET /me/profile` sin fila devolvía `cupid=true` → sin fila, roles `false/false`;
  4. en la bienvenida, «Encontrar pareja»/«Ambas cosas» sin consentimiento recibía 403 y la pantalla no reaccionaba → la bienvenida muestra la tarjeta de consentimiento antes de guardar el modo («Ser Cupido» no la pide; «Ahora no» la cierra) y enseña los errores (3 pruebas nuevas en `WelcomeScreen.test.tsx`).
- **2026-12-10 · 4E (seguridad D).** Informe [D](contracts/04-report-D.md): 10 hallazgos, todos corregidos y convertidos en regresión (los 16 `xfail` estrictos y los 2 `it.failing` pasan a pruebas normales). Ver «Revisión de seguridad (D)».
- **2026-12-11 · copias.** Al documentar se detectó que `make backup` en el flujo principal (`make services` + `make api`: BD en Docker, fotos en `apps/api/var/media`) copiaba el volumen `cupii_media`, vacío en ese flujo. Ahora `backup.sh`/`restore.sh` tienen un **modo mixto** (`CUPII_MEDIA_ROOT`), que `make backup`/`make restore` usan por defecto (`API_IN_DOCKER=1` para `make up`). Probado en un proyecto Compose aparte (puerto 55432): E2E `setup` 49/49 → `make backup` → eliminación de la cuenta 1 (0 fotos, 0 ficheros) → `make restore` → 2 fotos `ready`, 6 ficheros, `check` sin faltantes.
- **2026-12-11 · cierre.** Entorno del contenedor reiniciado (servicios relevantados; árbol de trabajo intacto). Imagen Docker de la API construida y probada. E2E de API repetido con las correcciones de D. Documentación completa. `make check` final (cifras en «Pruebas»).
- **2026-12-11 · validación del propietario (iPhone, Expo Go).** Tras declarar la fecha de nacimiento en el registro aparecía «No hemos podido cargar tu cuenta.» (con «Reintentar» seguía bien). Causa: `SessionProvider` pedía los roles (`GET /me/profile`) en cuanto existía el ámbito de la cuenta, aún con requisitos pendientes; la API respondía 403 y el error quedaba fijado al completar los requisitos. Corrección: `ScopedProviders` pasa `accountReady` (`resolveAuthRoute(...) === 'app'`) y los roles del servidor solo se piden con la cuenta lista (y se piden al pasar a lista). Regresión en `SessionProvider.server.test.tsx` (falla sin la corrección). `make check`: API 926, app 837/837.

## Funcionalidades implementadas

**Servidor**
- `GET/PATCH /me/profile` (secciones `basics`, `about`, `prompts`; `expectedVersion` → 409 `version_conflict` con `currentVersion`), `GET /me/profile/preview`, `PUT /me/roles`, `PUT /me/preferences` (versión propia), `GET/PUT/DELETE /me/onboarding-draft`, `GET /catalog/localities?q=` (público; prefijo sin tildes, ≤ 20, orden por población) y `GET /catalog/profile`. Todas las `/me/*` con `require_ready_account`; identidad solo del token.
- `profileStatus` (`not_started` sin fila, y leer no crea nada; `complete` según los roles activos), completitud y elegibilidad (`eligible` + `blockers`) **calculadas** en cada lectura. Sin fila, roles `false/false` (la app pide elegir modo).
- Fotos: `POST /me/photos/uploads` (reserva idempotente por `clientUploadId`, 201/200), `PUT /me/photos/{id}/content` (binario en *streaming*, ≤ 10 MiB; 413 sin leer si `Content-Length` lo supera), `GET /me/photos`, `PATCH /me/photos/{id}` (encuadre), `PUT /me/photos/order`, `DELETE /me/photos/{id}`, sustitución con `replacesPhotoId`; `GET /media/photos/{id}/{full|thumb}?exp&sig`.
- Procesado: JPEG/PNG/WebP (HEIC ⇒ 415; los clientes convierten a JPEG), orientación EXIF aplicada, ICC → sRGB, alfa sobre blanco, máx. 8.000 px por lado / 40 MP / proporción 3:1, mín. 320 px; WebP `full` ≤ 2048 y `thumb` ≤ 512, sin recortar ni metadatos.
- Ciclo de vida: eliminar la cuenta borra perfil, listas, preferencias, borrador, filas de fotos y **ficheros** (tras el commit; `storageCleanupPending` si algo falla, y el mantenimiento reintenta). Retirar `sensitive_profile_data` desactiva «Busco pareja», borra género y preferencias y limpia el borrador.
- Operación: bucle de mantenimiento en la API (cada 5 min; con varias instancias solo una trabaja), `make photos-maintenance`, `make photos-check`, `make backup`, `make restore DIR=…`, CLI `localities-sync`.

**App (cuentas)**
- Repositorios `api` por ámbito (una cuenta nunca usa el mock, ni si la API falla); `dispose()` al cambiar de cuenta. Roles desde el servidor; bienvenida con consentimiento; asistente con `CityField`, fecha de nacimiento de solo lectura («Declarada en tu cuenta»), género solo con «Busco pareja», autoguardado del borrador con indicador, aviso de conflicto de versión e importación explícita del perfil local previo (sin fotos).
- Fotos: subida por fases (reservando, subiendo, procesando), con progreso y cancelación; las URL firmadas se refrescan antes de caducar; aviso de privacidad.
- Perfil: elegibilidad («Visible para buscar pareja» / «Te falta: …») y tarjeta de consentimiento; Privacidad avisa antes de retirarlo; «Cuenta eliminada» con limpieza pendiente.
- Cupido y «Para ti» muestran estados vacíos en cuentas (no hay parejas reales hasta las Fases 5–7). La demo sigue intacta: etiquetada, local y sin llamadas a `/me`.

## Módulos y archivos relevantes

Árbol completo en [PROJECT_TREE](../PROJECT_TREE.md); el detalle por subagente, en los informes A–D. Lo principal:
- **API:**
  - `modules/profiles/**` y `modules/photos/**` (nuevo); `modules/identity/application/{facts,lifecycle}.py`.
  - `core/{config,db,errors,middleware}.py` y `main.py`.
  - Migraciones `0003_profiles.py` y `0004_photos.py`, y `migrations/env.py`.
  - Eliminados: `profiles/infrastructure/memory_store.py` y las pruebas del sandbox.
- **Infraestructura:**
  - `docker-compose.yml` (volumen `cupii_media`) y `apps/api/Dockerfile` (`/var/lib/cupii/media`, usuario no root).
  - `infra/scripts/{backup.sh,restore.sh,build-localities.py}` e `infra/e2e/phase4_multidevice.py`.
  - `Makefile`, `.env.example`, `.gitignore` (`apps/api/var/`, `backups/`).
- **App:**
  - Datos: `src/data/api/**`, `src/data/{createRepositories,DataSourceProvider,localImport}`, `src/data/http/client.ts`.
  - Componentes: `src/components/form/CityField.tsx`, `src/components/DemoBadge.tsx`.
  - Pantallas: `src/features/profile-editor/{consent,sync,autosave,localImport,saveErrors}`, `src/features/onboarding/WelcomeScreen.tsx`, `src/features/profile-photos/**`, `src/features/profile/ProfileScreen.tsx`.
  - Sesión y pruebas: `src/session/**`, `src/test/{fakeApi.ts,phase4Security.test.ts}`.

## Cambios en contratos de API

`contracts/openapi.json` y los tipos TS se han regenerado (`make contracts`).
- **Nuevos esquemas:**
  - Perfil: `BasicsInput` (sin fecha), `ProfileUpdate`, `MyProfile` (con `profileStatus`, `eligibility`, `photoCount`, `version`), `Eligibility`, `LocalityOption`, `VersionConflict`.
  - Preferencias y borrador: `SearchPreferencesInput`, `StoredSearchPreferences`, `OnboardingDraft(Input|Envelope)`.
  - Fotos: `PhotoUploadRequest`, `PhotoUpload`, `PhotoMeta`, `PhotoUrls`, `PhotoCropUpdate`, `PhotoOrder`.
- **Cambios:** `ProblemDetail` gana `code`, `currentVersion` y `retryAfterSeconds`; `AccountDeleted` gana `storageCleanupPending`. Todas las entradas usan `extra="forbid"`.
- **Retirados:** la cabecera `X-Dev-User-Id` y `SearchPreferences` sin versión.
- **`validation-cases.json`:** de 132 a 109 casos (ciudad por `cityId`, `photoCount`, HEIC ⇒ `unsupported_type`).

## Cambios en el modelo de datos

Migraciones `0003_profiles` (PostGIS; `localities`, `profiles`, `profile_interests`, `profile_lifestyle`, `profile_traits`, `profile_prompts`, `search_preferences`, `onboarding_drafts`) y `0004_photos` (`profile_photos`). Esquema y restricciones: [ARCHITECTURE §8](../ARCHITECTURE.md). Son reversibles (`base ↔ head` probado). No se eliminó ninguna tabla ni dato existente; la subida desde `0002` conserva cuentas, sesiones y consentimientos.

## Dependencias nuevas

- **Pillow 13.0.0** (API, fijada en `uv.lock`): decodifica y valida imágenes, aplica orientación y perfil de color, y reencoda a WebP sin metadatos. La biblioteca estándar no ofrece una alternativa razonable.
- **Datos:** catálogo de municipios de GeoNames (España), licencia **CC BY 4.0**, con atribución en `apps/api/src/cupid_api/modules/profiles/infrastructure/data/README.md`; reproducible con `infra/scripts/build-localities.py`.
- La app no tiene dependencias nuevas.

## Revisión de seguridad (D) — hallazgos y correcciones

| Id | Gravedad | Hallazgo | Corrección |
|---|---|---|---|
| F-01 | Media | El borrador guardaba `gender`/`preferences` sin consentimiento (el autoguardado los reescribía tras una retirada) | `put_draft` las descarta sin consentimiento vigente, leído bajo el bloqueo del borrador |
| F-02 | Media | Carrera retirada ↔ escritura (consentimiento leído antes del bloqueo) | Se relee tras bloquear la fila del perfil (perfil, roles, preferencias) |
| F-03 | Media | NUL en textos, NaN/NUL/anidamiento en el borrador y `jsonb` mayor que el CHECK ⇒ 500 | Caracteres de control ⇒ 422; validación de forma del borrador; violación del CHECK ⇒ 422 |
| F-04 | Media | `GET /catalog/localities?q=a%00b` (público) ⇒ 500 | Los caracteres de control se eliminan de la búsqueda |
| F-05 | Baja | Sin límite de cuerpo JSON | `BodySizeLimitMiddleware`: > 256 KiB ⇒ 413 (también con *chunked*); la subida de fotos queda exenta (tiene su propio límite) |
| F-06 | Media | Un 500 de BD registraba los parámetros SQL (texto del usuario) | `hide_parameters=True` y `log_unhandled` (tipo, SQLSTATE y pila; sin el mensaje del controlador) |
| F-07 | Baja/media | La reserva no contaba las fotos `ready` nacidas por sustitución | Cuenta las `ready` más las reservas que no sustituyen a otra |
| F-08 | Baja | Dos sustituciones concurrentes añadían una foto | Si la sustituida ya no está `ready` ⇒ `failed` + 409 |
| F-09 | Baja (móvil) | Tras `dispose()` seguían saliendo pasos de una operación, con el token de la cuenta nueva | El transporte del repositorio rechaza toda petición tras `dispose()` |
| F-10 | Baja (móvil) | `upload` enviaba `Authorization` a cualquier origen | Solo al mismo origen que la API |

D verificó sin hallazgos, con prueba:
- BOLA en fotos y perfiles, 19 ataques a URL firmadas y revocación inmediata;
- subidas hostiles (políglotas, EXIF/GPS/XMP, bombas de descompresión), carreras mixtas y claves de almacenamiento hostiles;
- `extra=forbid`, proyección pública sin datos privados e identidad solo del token;
- borrado de cuenta sin restos, logs sin PII y CORS.

Las correcciones de F-05 y F-06 tienen además pruebas propias en `apps/api/tests/test_request_hardening.py`.

## Pruebas ejecutadas y resultados reales

**Automatizado** (entorno cloud, PostgreSQL 16 + PostGIS reales):
- `make check` final (2026-12-11): salida **0** → API **926 passed** (5 avisos conocidos: obsolescencia de opentelemetry, longitud de clave JWT en pruebas, reflexión de `geography`), contratos al día, app **836/836** (76 suites; aviso habitual de un *worker* de Jest cerrado a la fuerza).
- Evolución: línea base 792 + 769 → integración 849 + 822 → tras E2E y D 926 + 836.
- Migraciones: `base→head→base→head`, `0002→0003→0002`, subida desde 0002 con datos y `alembic check` sin deriva.
- Concurrencia (en la suite):
  - 8 PATCH simultáneos ⇒ versiones 2..9; 5 con la misma versión ⇒ 1×200 + 4×409;
  - 14 reservas concurrentes ⇒ 6×201 + 8×409; 10 subidas completas ⇒ 6×200 + 4×409 (posiciones 0–5).

**E2E real de API** (uvicorn + PostgreSQL + Mailpit de Compose, `infra/e2e/phase4_multidevice.py`; repetido el 2026-12-11 con las correcciones de D):
- `setup` **49/49**: dos cuentas por registro con código de Mailpit, consentimiento, perfil, preferencias, borrador, 3 fotos con encuadre, sustitución, orden, borrado, conflictos de versión, aislamiento entre cuentas, firma manipulada ⇒ 404 y `X-Dev-User-Id` ignorado.
- Reinicio real de la API **y** de PostgreSQL, seguido de `after-restart` **4/4**: datos y ficheros intactos.
- `delete` **10/10**: cuenta 1 eliminada (0 filas de perfil, fotos y borrador; ficheros borrados; URL antiguas ⇒ 404) y cuenta 2 intacta.

**Emulado (Playwright, Chromium)** contra la API real y la exportación web (`EXPO_PUBLIC_API_URL=http://localhost:8000`):
- **Dispositivo 1 (390×844):**
  - inicio de sesión → «Elige cómo usar cupii» → «Ambas cosas» → tarjeta de consentimiento;
  - asistente: nombre, municipio del catálogo, género, 2 fotos con el editor de encuadre (se ven desde `/media`), sobre ti, preferencias, preguntas y vista previa;
  - «Guardar perfil» → tutorial.
- **Reanudación:** si se vuelve a iniciar sesión a mitad del asistente, continúa en el mismo paso (borrador del servidor).
- **Dispositivo 2** (contexto aparte, emulación de iPhone 13):
  - ve los mismos datos: nombre, ciudad, «Visible para buscar pareja», 64 %, 2 de 6 fotos y preferencias;
  - la foto firmada carga; Cupido muestra el estado vacío; recargar lo conserva todo.
- **Demo** en un tercer contexto: insignia DEMO, fecha editable, sin consentimiento y **0 peticiones a `/api/v1/me`**.

**Docker:** imagen de la API construida y arrancada (usuario `app`, `/var/lib/cupii/media` con 0700, Pillow 13.0.0 y catálogo de municipios incluidos). En el contenedor cloud solo construye con la CA del proxy inyectada en una copia temporal del Dockerfile; el del repositorio no cambia. B probó Compose real con `cupii_media`, copia y restauración en un proyecto aparte.

**Rendimiento medido** (B, CPU del contenedor, 1 hilo): un JPEG de 4032×3024 genera las variantes en ~730 ms, con un pico de ~340 MB por imagen (~0,7 GB en el peor caso con concurrencia 2). **No** se han hecho pruebas de carga: no se afirma ninguna capacidad en número de usuarios.

**No probado:** Safari/WebKit real, Expo Go, selector y cámara nativos (HEIC → JPEG en iOS), SecureStore real, Tailscale real y dispositivo físico. Lo cubre la batería manual del README.

## Instrucciones de validación

Batería manual P1–P24 en el [anexo](#anexo-batería-manual-p1p24-safari-iphone-por-https-y-expo-go); comandos de Ubuntu + Tailscale en el [README](../../README.md) («Probar en tu servidor Ubuntu»). Consultas de soporte abajo.

### Consultas de soporte (solo lectura, sin datos personales en pantalla)

En el servidor: `docker compose exec db psql -U cupid cupid`. Fija la cuenta con `\set id '<uuid>'`.

```sql
-- Versión de las migraciones (debe ser 0004_photos)
SELECT version_num FROM alembic_version;
-- Resumen de una cuenta: estado, roles, versión, ¿ciudad/género?, fotos listas, preferencias, borrador
SELECT a.status, a.age_status, p.is_cupid, p.is_seeking, p.version,
       p.locality_id IS NOT NULL AS has_city, p.gender IS NOT NULL AS has_gender,
       (SELECT count(*) FROM profile_photos f WHERE f.account_id = a.id AND f.status = 'ready') AS photos_ready,
       (SELECT version FROM search_preferences s WHERE s.account_id = a.id) AS prefs_version,
       (SELECT step FROM onboarding_drafts d WHERE d.account_id = a.id) AS draft_step
FROM accounts a LEFT JOIN profiles p ON p.account_id = a.id WHERE a.id = :'id';
-- Fotos de una cuenta (sin claves de almacenamiento)
SELECT id, status, position, width, height, byte_size, failure_code, created_at
FROM profile_photos WHERE account_id = :'id' ORDER BY status, position;
-- Totales por estado y subidas atascadas (> 1 h sin terminar)
SELECT status, count(*) FROM profile_photos GROUP BY status ORDER BY status;
SELECT count(*) FROM profile_photos
WHERE status IN ('pending_upload', 'processing') AND updated_at < now() - interval '1 hour';
-- Cuentas con más de 6 fotos listas (debe devolver 0 filas)
SELECT account_id, count(*) FROM profile_photos WHERE status = 'ready' GROUP BY account_id HAVING count(*) > 6;
-- Perfiles buscando pareja cuyo último registro de consentimiento sensible no es «accepted» (debe ser 0)
SELECT count(*) FROM profiles p
WHERE p.is_seeking AND COALESCE((
  SELECT c.status FROM consent_records c
  WHERE c.account_id = p.account_id AND c.kind = 'sensitive_profile_data'
  ORDER BY c.id DESC LIMIT 1), 'none') <> 'accepted';
-- Restos tras eliminar una cuenta (todo 0)
SELECT (SELECT count(*) FROM profiles WHERE account_id = :'id') AS profiles,
       (SELECT count(*) FROM profile_photos WHERE account_id = :'id') AS photos,
       (SELECT count(*) FROM onboarding_drafts WHERE account_id = :'id') AS drafts,
       (SELECT count(*) FROM search_preferences WHERE account_id = :'id') AS prefs;
-- Municipios cargados (8.132)
SELECT count(*) FROM localities;
```

Coherencia BD ↔ ficheros sin cambiar nada: `make photos-check` (sale con 1 si faltan ficheros). Para corregir: `make photos-maintenance`.

## Limitaciones

- Solo hay emulación de navegador (Chromium); Safari, Expo Go y el dispositivo físico están pendientes del propietario.
- Almacenamiento local de ficheros:
  - una sola instancia de API (o un volumen compartido) hasta tener el adaptador S3;
  - los límites de subida y el semáforo de procesado son por proceso;
  - `/media` hace 3 consultas por imagen y sirve el WebP desde memoria, sin `ETag` ni `Range`.
- Las copias de seguridad van sin cifrar y en el mismo servidor (`backups/`): hay que moverlas fuera y cifrarlas antes de tener datos reales.
- En el borrador gana la última escritura (la app no envía `expectedRevision`); el asistente abierto no recoge las fotos cambiadas en otro dispositivo hasta reabrirlo.
- El tutorial «¿Crees que encajan?» se marca como visto por dispositivo, así que vuelve a salir en un dispositivo nuevo.
- Una nueva versión del documento de consentimiento no retira la anterior automáticamente (decisión jurídica pendiente).
- Una foto borrada puede seguir en la caché del navegador que ya la tenía hasta que caduca su URL (≤ 6 h).
- Los textos legales y del consentimiento son provisionales. **No** se afirma el cumplimiento del RGPD ni una base jurídica definitiva.

## Deuda técnica

- Pruebas de interfaz con API simulada para el asistente en cuentas (conflicto de versión, importación local, autoguardado), Privacidad y «Cuenta eliminada»: hoy solo están cubiertas de forma indirecta (lo señaló C).
- `Profile.photos` y `validate_photo` siguen en el dominio de perfiles como herencia; solo los usan los casos compartidos.
- Falta límite de frecuencia en `GET /catalog/localities` (público y de coste bajo) y en las escrituras `/me/*`.
- La vista previa del asistente es local (no usa `GET /me/profile/preview`).

## Tareas pendientes

- Validación del propietario: batería P1–P24 del anexo (Safari por HTTPS y Expo Go) y regresión A1–A27 de la Fase 3.
- Antes de la beta:
  - exportación de datos (RGPD) y moderación de fotos;
  - adaptador S3 (o equivalente) con copias cifradas fuera del servidor;
  - límites de frecuencia compartidos si hay varias réplicas;
  - revisión jurídica del consentimiento de datos sensibles.

## Impacto sobre fases posteriores

- **Fase 5 (parejas):**
  - consulta acotada sobre `profiles` (`is_seeking`, género), `search_preferences` (GIN) y `localities.location` (GiST, `ST_DWithin` con la menor de las dos distancias);
  - edad desde la cuenta y elegibilidad con `compute_eligibility`;
  - vistas con `to_cupid_view` / `to_recipient_view` y fotos por `photos.application.queries`;
  - nunca leer las tablas de otro módulo.
- **Fases 6–8:** el `account_id` es estable; el oyente de ciclo de vida debe extenderse a evaluaciones, matches y chat (borrado y retirada del consentimiento).

## Anexo: batería manual P1–P24 (Safari iPhone por HTTPS y Expo Go)

S = Safari (`https://<TS_HOST>`), E = Expo Go; si no se indica, en ambos. Usa dos cuentas inventadas (p. ej. `ana@example.com`, `beto@example.com`) y fotos que no sean de personas reales (paisajes, objetos). Los datos ahora viven en el servidor.

| # | Pasos | Resultado esperado |
|---|---|---|
| P1 | Cuenta nueva (o de la Fase 3) → iniciar sesión | «Elige cómo usar cupii» (sin insignia DEMO) |
| P2 | Elegir «Ser Cupido» | Va al asistente sin pedir consentimiento; no pide género ni preferencias |
| P3 | Con otra cuenta: «Ambas cosas» o «Encontrar pareja» | Tarjeta «Para buscar pareja necesitamos tu permiso» con enlace a documentos (borrador). «Ahora no» la cierra sin elegir modo; marcar la casilla continúa al asistente |
| P4 | Lo básico: fecha de nacimiento | Solo lectura, «Declarada en tu cuenta» (la de los requisitos) |
| P5 | Ciudad: escribir «Sant», «Málaga», «a Coruña» | Sugerencias de municipios reales (con provincia); solo se acepta uno de la lista; nunca pide ubicación del GPS |
| P6 | Fotos: añadir 2 (S: archivo o cámara; E: galería, incluida una foto HEIC del iPhone) | Editor de encuadre 4:5 → fases «subiendo/procesando» → la foto aparece; contador «2 de 6» |
| P7 | Foto: menú «⋯» → reencuadrar, hacer principal, sustituir, eliminar | Cada cambio se refleja; la principal pasa a la primera posición |
| P8 | Intentar una 7.ª foto (con 6) | No se permite; mensaje claro |
| P9 | A mitad del asistente: cerrar Safari/Expo Go y volver a entrar | Retoma en el mismo paso con lo escrito («Cambios guardados») |
| P10 | Completar y «Guardar perfil» | Tutorial; luego Perfil con «Visible para buscar pareja» o «Te falta: …» y el % de completitud |
| P11 | Cupido y «Para ti» con la cuenta real | Estados vacíos («Todavía no hay parejas…»), sin perfiles de demo |
| P12 | **Mismo usuario en S y en E**: editar la bio en S; abrir Perfil en E (volver a la app o recargar) | E muestra la bio nueva y las mismas fotos |
| P13 | Editar la misma sección en S y en E sin recargar; guardar en ambos | El segundo muestra «Este perfil se ha actualizado desde otro dispositivo…» y carga la versión más reciente para revisar y volver a guardar; nada se pisa en silencio |
| P14 | En el servidor: Ctrl+C a la API y `docker compose restart db`; volver a arrancar `make api`; recargar en S y E | Perfil, preferencias y fotos intactos |
| P15 | Perfil → Preferencias: cambiar edad y distancia | Se guarda; las preferencias siguen siendo privadas (no salen en «Ver como me ven») |
| P16 | «Ver como me ven» | Nombre, edad, ciudad, fotos con su encuadre; sin fecha exacta, género, preferencias ni correo |
| P17 | Cuenta y seguridad → Privacidad → retirar «Datos sensibles del perfil» | Aviso previo; al confirmar, «Busco pareja» se desactiva y desaparecen género y preferencias |
| P18 | Volver a activar «Busco pareja» | Vuelve a pedir el consentimiento; el género y las preferencias hay que darlos de nuevo |
| P19 | Cerrar sesión con Ana y entrar con Beto en el mismo dispositivo | Beto no ve nada de Ana (ni fotos ni borrador) |
| P20 | Copiar en otra pestaña la dirección de una foto (S: mantener pulsada → abrir en pestaña nueva) y borrar después esa foto | Tras borrarla, la dirección deja de funcionar (puede seguir en la caché de esa pestaña unos minutos) |
| P21 | «Probar la demo sin cuenta» | Etiquetada DEMO, datos ficticios, fecha editable, sin consentimiento; no afecta a ninguna cuenta |
| P22 | Eliminar la cuenta de Beto | Vuelve al acceso; con `make photos-check` en el servidor no queda ningún fichero huérfano |
| P23 | En el servidor: `make backup` y `ls backups/` | Carpeta con `db.dump`, `media.tar` y `manifest.txt` |
| P24 | S: zoom al tocar campos (ciudad, bio) y teclado en el asistente | Sin zoom al enfocar, el pie con «Siguiente» visible, el zoom de accesibilidad sigue funcionando |

Regresión: batería A1–A27 de la Fase 3 ([phases/03, anexo](03-identity-and-authentication.md)), M1–M21 de la 2E y C1–C18 de la 1C. Anota número, dispositivo (modelo, iOS) y navegador si algo falla.
