# Arquitectura de cupii

> Leyenda: ✅ implementado · 🔜 diseñado, pendiente · 💤 solo si se justifica con mediciones.
> Las decisiones relevantes están en [decisions/](decisions/).

## 1. Visión general

```
┌──────────────────────┐        HTTPS/JSON (REST /api/v1)        ┌──────────────────────────┐
│ apps/mobile          │ ───────────────────────────────────────▶ │ apps/api (FastAPI)       │
│ Expo + React Native  │        WebSocket (chat) 🔜               │ monolito modular         │
│ iOS · Android · Web* │ ◀─────────────────────────────────────── │ stateless, N réplicas 🔜 │
└──────────────────────┘                                          └────────────┬─────────────┘
   *web solo en desarrollo                                                     │ SQLAlchemy (psycopg 3, pool)
                                                                  ┌────────────▼─────────────┐
                                                                  │ PostgreSQL 16 (+PostGIS) │ fuente de verdad
                                                                  └──────────────────────────┘
   🔜 S3-compatible (fotos) · 💤 Redis (caché/rankings/rate limit distribuido) · 💤 workers + cola
```

## 2. Implementado (Fase 1) ✅

### Móvil — `apps/mobile`
- Expo (SDK estable más reciente), TypeScript estricto, Expo Router (rutas en `src/app/`).
- Capas: `app/` (rutas finas) → `features/` (pantallas y hooks) → `data/` (repositorios) → `domain/` (tipos y reglas puras).
- **Fuente de datos intercambiable**: las pantallas consumen interfaces (`CupidRepository`, `RecommendationRepository`, `ProfileRepository`) a través de TanStack Query. Desde la Fase 4 la implementación se elige **por ámbito**: cuenta → `data/api` (servidor; nunca cae al mock), demo → `data/mock` (sintética, local).
- Una regla ESLint impide que `app/` y `features/` importen `data/mock` directamente.
- Con `EXPO_PUBLIC_APP_ENV=production` y datos simulados, la app se niega a arrancar.
- Estado local mínimo: contexto React + AsyncStorage para los roles elegidos. Sin librería de estado global.
- Sistema de diseño centralizado en `src/design/tokens.ts`; identidad comercial en `src/config/brand.json` (leída por `app.config.ts` y `src/config/brand.ts`).
- Navegación inferior filtrada por roles (`domain`: `allowedTabs(roles)`).

### Móvil — añadido en la Fase 1B ✅
- **Interacción:** `react-native-gesture-handler` 3 y `react-native-reanimated` 4 (ADR 0006).
  - La lógica de decisión es pura y probada: `resolveSwipe` (desde la 1C en `lib/swipe.ts`) y `deckReducer.ts`.
  - `useEvaluationDeck` coordina la baraja. Tiene un bloqueo síncrono contra votos duplicados. Desde el cierre de la 1C no hay historial ni deshacer: los votos son definitivos.
  - `useSwipeCard` solo anima. Gesto, botones y teclado entran por un único `commit`.
- **Dominio:**
  - `domain/affinity.ts` calcula «chispas» a partir de datos reales del par (en la 1C, `applicableReasons` se sustituye por `highlightsFor` y `reasonsForRecommendation`);
  - `domain/labels.ts` contiene los textos de veredictos y motivos (la «intención» se eliminó en la 2E).
- **Repositorios:** `CupidRepository.submitEvaluation` es idempotente por par. `demo?.reset()` existe solo en `mock` (`retractEvaluation` se eliminó en el cierre de la 1C).
- **Sesión** (`session/SessionProvider.tsx`, AsyncStorage):

  | Clave | Contenido |
  |---|---|
  | `cupii.roles.v1` | Roles activos |
  | `cupii.activity.v1` | Actividad local real del Cupido |
  | `cupii.onboarding.v1` | Tutorial visto |
  | `cupii.demo.recommendations.v1` | Respuestas en Para ti; solo `mock` |

- **Navegación:**
  - `TabBar` propia sobre `expo-router/js-tabs`, con zonas seguras; las pestañas no permitidas por rol usan `href: null`;
  - ruta `/onboarding` (tutorial); `index.tsx` redirige según roles y tutorial.
- **Web:** `web.output: "single"` con la plantilla `public/index.html`, que añade `viewport-fit=cover` y `100dvh`. `tsconfig.json` lo gestiona Expo CLI.

### Móvil — Fase 1C 🧪
- **Decisión binaria.** `EvaluationVerdict = 'fit' | 'no_fit'`, y `EvaluationInput` ya no lleva motivos.
  - La sesión (`cupii.activity.v1`) solo guarda veredictos por par. Los antiguos `unsure`/`skipped` se ignoran al leer.
  - `useEvaluationDeck` oculta los pares ya evaluados en este dispositivo (una instantánea tomada al cargar la sesión).
- **Swipe genérico en `lib/`.**
  - `resolveSwipe → 'right' | 'left'` y `useSwipeCard({ onSwipe(direction), testID })`.
  - Lo comparten Cupido (derecha = ¡Flechazo!) y Para ti (derecha = Me interesa); cada pantalla mantiene su bloqueo síncrono.
- **Imágenes** ([ADR 0007](decisions/0007-perfiles-sinteticos-e-imagenes.md)):
  - `PublicProfile.photos: ProfilePhoto[]`, con `source` `{ uri }` o módulo empaquetado;
  - `components/ProfilePhoto` es el único punto de carga, con respaldo en el retrato ilustrado del mismo índice;
  - `PhotoGallery` muestra indicadores, toque por zonas y botones accesibles.
  - Las pantallas no distinguen entre fotos locales y remotas, lo que prepara perfiles reales, almacenamiento externo y paginación.
- **Datos sintéticos:**
  - `data/mock/catalog/` contiene identidades con datos públicos y de elegibilidad interna, pares por escenario y propuestas;
  - `photos.generated.ts` lo genera `scripts/sync-demo-photos.mjs` desde `assets/demo-photos/manifest.json`;
  - en Para ti, `list()` ordena por apoyo comunitario y `respond(id, 'pending')` deshace.
  - Guardas: `parseEnv`, `createMockRepositories` (rechaza `production`) y una prueba de aislamiento de imports.
- **Pantallas:**
  - `Screen.onViewportHeight` permite ajustar la foto de Para ti al alto visible;
  - Cupido calcula la altura de las fotos de la pareja según el espacio disponible, para votar sin scroll.

### Fase 2 — Perfiles, roles y preferencias 🧪
- **Contratos** ([ADR 0008](decisions/0008-contratos-openapi-y-tipos-generados.md)): Python → `contracts/openapi.json` + `contracts/profile-catalog.json` → `apps/mobile/src/contracts/*.generated.ts` (`make contracts`, comprobado en CI). Casos de validación compartidos en `contracts/validation-cases.json`.
- **Backend:** primer módulo de negocio `modules/profiles/` (domain: catálogo, modelos, reglas; application: `ProfileService` sobre el puerto `ProfileStore`; infrastructure: `InMemoryProfileStore`; presentation: esquemas y routers). `GET /api/v1/catalog/profile` siempre; `/api/v1/me/*` solo en el sandbox de desarrollo, desactivado por defecto ([ADR 0009](decisions/0009-modelo-de-perfil-privacidad-y-sandbox.md), [0010](decisions/0010-sandbox-con-doble-activacion-explicita.md)). `api/v1/router.py` pasa a `build_api_router(settings)`.
- **App:** dominio puro `src/domain/profile/` (tipos alias de los generados, edad declarada, validación, completitud, vista pública); repositorio `Repositories.me` (`MyProfileRepository`, mock en AsyncStorage con borrador); asistente `/profile/setup`, edición `/profile/edit/[section]`, vista previa `/profile/preview` (`features/profile-editor`); `PhotoManager` (`features/profile-photos`, `expo-image-picker`); pestaña Perfil evolucionada.

  | Clave AsyncStorage (nueva) | Contenido |
  |---|---|
  | `cupii.demo.my-profile.v2` | Perfil de prueba (`{ v: 2, … }`; fotos por referencia, nunca la imagen). Desde la 2E; migra desde `…v1` |
  | `cupii.demo.profile-draft.v2` | Borrador del asistente y paso actual (migra desde `…v1`; la clave v1 solo se borra si la migración funciona) |

### Fase 2E — Refinamiento de la experiencia 🧪

Detalle: [phases/02E](phases/02E-ux-refinement.md) · [ADR 0011](decisions/0011-sin-intenciones-y-preferencias-como-limites.md) · [ADR 0012](decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md).

- **Modelo:** sin intenciones. `SearchPreferences { genders, anyGender, ageMin, ageMax, maxDistanceKm }`, todo límite estricto; lista vacía ≠ «cualquiera». La API ignora `intent`/`intents`/`strict` heredados. Asistente de 6 pasos.
- **Fotos:** original + `crop {x, y, width, height}` normalizado (4:5). `PATCH /api/v1/me/photos/{photoId}` (solo sandbox) actualiza el encuadre. Dominio en `src/domain/profile/crop.ts`; editor en `features/profile-photos`.
- **Plataforma web** (`src/platform/`): `installViewportGuard` (restaura el desplazamiento tras cerrar el teclado) y `useFocusVisible` (anillo solo con teclado). Viewport en `public/index.html` sin bloquear el zoom.
- **Táctil:** `react-native-web` parcheado con `patch-package` (identificadores de toque de Safari); `useSwipeCard` ignora gestos cancelados y usa `maxPointers: 1`.
- **Formularios:** `SelectField` (`<select>` en web, lista modal en nativo), `OptionRows`, `Slider`/`RangeSlider` (`sliderMath` puro). Estados accesibles con `aria-*`.

### Fase 3 — Identidad y acceso 🧪

Detalle: [phases/03](phases/03-identity-and-authentication.md) · [ADR 0013](decisions/0013-identidad-integrada-en-el-backend.md) · contrato [03](phases/contracts/03-contract.md).

- **Backend `modules/identity/`** (primer módulo persistido en PostgreSQL, migración `0002_identity`): cuentas con `id` estable (independiente del correo y de los proveedores), credenciales Argon2id, identidades OIDC `(provider, sub)`, sesiones con refresh rotatorio, retos de correo (HMAC), nonces OIDC, consentimientos versionados (append-only) y eventos de seguridad sin datos personales. Puertos en `application/ports.py` (`EmailSender`, `PasswordHasher`, `TokenIssuer`, `OidcVerifier`, `RateLimiter`, `Clock`), adaptadores en `infrastructure/`.
- **Rutas:** `/api/v1/auth/*` (públicas, con límite de frecuencia), `/api/v1/account/*` (Bearer), `/api/v1/legal/documents`. Errores problem+json con `code` estable (`AuthErrorCode`).
- **Autorización reutilizable:** `current_account` (sesión válida, cuenta activa; permite requisitos pendientes) y `require_ready_account` (sin requisitos; 403 `account_requirements_pending`). La identidad sale siempre del token, nunca de identificadores enviados por el cliente. (El sandbox `/me/*` de entonces se retiró en la Fase 4.)
- **Correo:** en staging/producción SMTP con STARTTLS obligatorio salvo relé en *loopback*; los fallos de envío solo registran la clase del error.
- **Sesión:** acceso JWT HS256 10 min + comprobación de sesión en BD; refresh opaco rotatorio (SHA-256 en BD, detección de reutilización, gracia de 15 s → 409). Nativo: refresh en `expo-secure-store`. Web: cookie `cupii_rt` `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth` + `X-Cupii-Client: web` + `Origin`.
- **App:** `data/http` (cliente fetch con timeout y problem+json → `AuthError`), `data/auth` (`AuthApi`, `tokenStore`, `SessionManager` con renovación *single-flight*), `session/AuthProvider` (estados `loading/signedOut/expired/disabled/signedIn/demo`), `domain/auth` (`resolveAuthRoute`, validación, mensajes), `features/auth` (acceso, registro, verificación, recuperación, requisitos) y `features/account` (cuenta y seguridad). Navegación: `index.tsx` resuelve primero la identidad y después el flujo existente (modo → asistente → tutorial → pestañas).
- **Aislamiento local por cuenta** (sigue vigente para la demo y los datos locales de sesión; el perfil de las cuentas está en el servidor desde la Fase 4): todas las claves de AsyncStorage pasan a `cupii.scope.<accountId|demo>.<clave>`; `DataSourceProvider` y `SessionProvider` reciben el ámbito y la caché de TanStack Query se vacía al cambiarlo (durante el render, antes de que los hijos la lean). Una renovación en vuelo de la sesión anterior se descarta al cerrar sesión (`SessionManager` con generación). Las claves antiguas sin ámbito se borran al arrancar.

  | Clave (por ámbito) | Contenido |
  |---|---|
  | `roles.v1`, `activity.v1`, `onboarding.v1` | Sesión local (roles, actividad, tutorial) |
  | `demo.my-profile.v2`, `demo.profile-draft.v2`, `demo.recommendations.v1` | Perfil de prueba, borrador y respuestas de «Para ti» |
  | `cupii.auth.demo.v1` (global) | Indicador de modo demo (sin datos personales) |
  | SecureStore `cupii.auth.refresh.v1` (solo nativo) | Token de renovación |

#### Bloque 14B — Teléfono y métodos de acceso ([ADR 0033](decisions/0033-telefono-y-vinculacion-de-metodos.md))

- **Modelo de datos** (migración `0018_phone_sign_in`): `accounts.phone` (E.164 verificado, `CHECK` de formato, único entre cuentas no eliminadas, vacío al eliminar) + `phone_verified_at`; `phone_challenges` (finalidad `sign_in` sin cuenta o `link` con cuenta, `phone_hash` = HMAC del número, `code_hash`, caducidad, intentos, consumo; un reto vivo por número o por cuenta); `email_challenges.target_email` con finalidad `add_email`; `evasion_guards.identifier_kind` admite `phone`.
- **Métodos de una cuenta:** contraseña (`password_credentials`, cuenta como método solo con correo verificado), teléfono (`accounts.phone`), identidades OIDC (`auth_identities`). La cuenta (`accounts.id`) es la única identidad; los métodos son formas de demostrar que eres ella. Nunca se fusionan cuentas.
- **Casos de uso:** `application/methods.py` (compone `IdentityService` para reutilizar límites, eventos, sesiones, consentimientos y guardas). Puerto `SmsSender` con adaptadores en `infrastructure/sms_senders.py`; los SMS, como los correos, se envían en segundo plano tras el commit.
- **Flujos:** teléfono (código → verificación: inicia sesión o crea la cuenta con documentos), vincular/cambiar/quitar teléfono, añadir correo (+ contraseña), primera contraseña (inicio de sesión reciente), quitar contraseña, Apple/Google (Fase 3). Guía operativa y variables: [AUTH_PROVIDERS](AUTH_PROVIDERS.md).

### Fase 4 — Perfiles y fotos en el servidor 🧪

Detalle: [phases/04](phases/04-profile-persistence-and-storage.md) · [ADR 0014](decisions/0014-almacenamiento-de-fotos.md) · [ADR 0015](decisions/0015-persistencia-de-perfiles-y-sincronizacion.md) · contrato [04](phases/contracts/04-contract.md).

- **`modules/profiles`** (migración `0003_profiles`): `profiles` (una fila por cuenta, `version`), intereses normalizados (`profile_interests`; desde S1 [ADR 0029](decisions/0029-perfil-simplificado-sin-preguntas.md) solo bio, ocupación y hasta 5 de 10 intereses planos: estilo de vida, rasgos y preguntas retirados en la migración `0014`), `search_preferences` (`version` propia, GIN en `genders`), `onboarding_drafts` (JSON acotado, `revision`) y `localities` (8.132 municipios de GeoNames ES con código INE y `geography(Point,4326)`, GiST; `make`/CLI `localities-sync`). Fecha de nacimiento **solo** en la cuenta (`identity.application.account_facts`). Completitud y elegibilidad se calculan en cada lectura. Escrituras transaccionales con `INSERT … ON CONFLICT DO NOTHING` + `SELECT … FOR UPDATE` y `expectedVersion` (409 `version_conflict`).
- **`modules/photos`** (migración `0004_photos`): `profile_photos` (estados `pending_upload → processing → ready | failed`, `deleted`; posición única diferible; encuadre normalizado). Subida en dos pasos: reserva idempotente por `clientUploadId` y `PUT` binario leído en *streaming* (≤ 10 MiB). Procesado con Pillow fuera de transacción: orientación EXIF, ICC→sRGB, variantes WebP `full` ≤ 2048 px y `thumb` ≤ 512 px **sin recortar** y sin metadatos. Límite de 6 con `pg_advisory_xact_lock`. Ficheros tras el puerto `ObjectStorage` (`LocalFileStorage`; S3 más adelante). `GET /api/v1/media/photos/{id}/{variant}`: firma HMAC (`photoId|variant|exp`, TTL 6 h alineado) **y** comprobación en BD (foto `ready`, cuenta activa). Borrado diferido y mantenimiento periódico (`pg_try_advisory_lock`: caducar reservas, borrar ficheros, huérfanos, reconciliar).
- **Entre módulos:** `identity` publica `account_facts` y oyentes de ciclo de vida (`AccountLifecycleListener`: `on_account_deleted`, `on_consent_changed` en la transacción; `after_account_deleted` tras el commit para ficheros). `profiles` consulta fotos solo por `photos.application.queries` (`count_ready_photos`, `photo_summaries`, puerto `PhotoDirectory`); `photos` usa el vocabulario del catálogo de perfiles (límites, códigos de error).
- **Consentimiento `sensitive_profile_data`:** obligatorio para `seeking`, género y preferencias; se vuelve a leer bajo el bloqueo de fila (sin carrera con una retirada). Retirarlo desactiva «Busco pareja», borra género y preferencias y limpia esas claves del borrador.
- **Endurecimiento (revisión D):** texto con caracteres de control ⇒ 422; borrador validado en profundidad, nodos y números finitos; cuerpos JSON > 256 KiB ⇒ 413 (`BodySizeLimitMiddleware`; la subida de fotos tiene su propio límite); el motor SQL oculta parámetros y los 500 de BD solo registran tipo, SQLSTATE y pila.
- **App:** `data/api` (repositorio de perfil, transporte autenticado, mapeadores, errores tipados), `createRepositories` por ámbito; `dispose()` al cambiar de cuenta cancela y descarta todo lo posterior. Roles desde el servidor (sin fila ⇒ «elige cómo usar cupii»), subida con progreso y cancelación, `CityField` sobre el catálogo, tarjeta de consentimiento (bienvenida, asistente, perfil), indicador de autoguardado, aviso de conflicto de versión, elegibilidad en Perfil, estados vacíos en Cupido/«Para ti», importación explícita de datos locales previos y refresco de URL firmadas antes de caducar.

### Fase 5 — Motor de emparejamiento 🧪

Detalle: [phases/05](phases/05-matchmaking-engine.md) · [ADR 0016](decisions/0016-motor-de-emparejamiento-hibrido-acotado.md) · contrato [05](phases/contracts/05-contract.md).

- **`modules/matchmaking`** (migración `0005_matchmaking`), etapas desacopladas e idempotentes:
  1. *Elegibilidad*: la regla sigue en `profiles.domain.rules.compute_eligibility`; el motor la consume por `profiles.application.matchmaking_facts` (persona **visible** ⇒ `CandidateFacts`).
  2. *Índice de candidatos* `matchmaking_candidates` (una fila por persona visible; datos sensibles, solo servidor): se sincroniza en la **misma transacción** que el cambio de origen (hub `core.account_changes` publicado por `ProfileService` y `PhotoService`; oyentes de `identity` para eliminación y consentimiento) y se reconcilia por lotes.
  3. *Búsqueda por semilla*: una consulta con el predicado recíproco único (`infrastructure/search.py`): géneros en ambos sentidos (lista vacía ≠ cualquiera), ventanas de fecha de nacimiento calculadas en Python (`birth_date_window`, misma regla de cumpleaños y 29-feb), `ST_DWithin` + `ST_Distance` ≤ menor de los dos máximos, anti-join con parejas existentes, tope de parejas activas, **presupuesto de filas** y **cursor rotatorio** por semilla. Equivalencia SQL ≡ dominio probada.
  4. *Generación* (`run_generation`): semillas por menos parejas activas y antigüedad; `choose_partners` reparte entre cubos (afinidad, moderada, exploración determinista por hash, exposición); `INSERT … ON CONFLICT` sobre el par canónico; un generador a la vez (`pg_try_advisory_xact_lock`). La llaman el bucle de la API, la CLI y la reposición bajo demanda acotada.
  5. *Afinidad* `aff-2` (S1; 0–1000, interna): media ponderada solo de los componentes conocidos para ambos: intereses (0,60) y proximidad (0,40). `aff-1` usaba también estilo de vida y rasgos.
  6. *Exposición* `matchmaking_exposure` por persona y periodo (asignadas y vistas por separado).
  7. *Asignación*: reservas con caducidad por Cupido (actual + precarga), `UNIQUE (pareja, Cupido)`, topes estrictos por pareja y por persona/periodo, `rank_for_cupid`, **revalidación en vivo** antes de entregar, al leer y al confirmar la visualización; `authorize_assignment` para la Fase 6.
  8. *Invalidación* dirigida: O(parejas de la persona que cambia); pareja `invalidated` (nunca borrada) y reactivable con `revision + 1`; sus asignaciones abiertas se cierran.
- **API** `/api/v1/cupid/assignments` (listar, reponer, obtener, `view`, `preview-skip` solo en desarrollo) y `/api/v1/media/assignments/{id}/{slot}/{position}/{variant}` (HMAC con clave propia ligado a la asignación + comprobación en BD por petición). Proyección mínima: sin ids de cuenta ni de foto, fecha, género, preferencias, distancia ni puntuaciones.
- **App:** `data/api/apiCupidRepository` + `features/cupid/AssignmentScreen` y `useAssignmentDeck` (cuentas); la baraja demo no cambia. En cuentas no se registran votos hasta la Fase 6.
- **Herramientas de desarrollo** `devtools/matchmaking` (fuera del producto; pueden escribir en tablas de varios módulos y se niegan en staging/producción): población y simulador en memoria, generador de cuentas sintéticas marcadas en `dev_synthetic_accounts`, escenario de aceptación y benchmark.

### Backend — `apps/api`
- FastAPI + Pydantic v2 + pydantic-settings; SQLAlchemy 2 asíncrono con psycopg 3; Alembic.
- `create_app()` factory; configuración por entorno (`APP_ENV`: development, test, staging, production) validada al arrancar.
- API versionada bajo `/api/v1`; OpenAPI en `/api/v1/openapi.json`; Swagger/ReDoc desactivados en producción.
- JSON en camelCase mediante un modelo base común (`ApiModel`).
- Errores homogéneos estilo RFC 9457 (`application/problem+json`) con `request_id`, sin trazas internas.
- Middleware `X-Request-ID` (correlación) + logs JSON estructurados sin datos personales.
- Health: `GET /api/v1/health` (liveness, sin BD) y `GET /api/v1/health/ready` (readiness, `SELECT 1`, 503 si falla).
- Pool de conexiones configurable (`pool_pre_ping`, tamaño, overflow, timeout).
- Migración base vacía (`0001_baseline`) y convención de nombres de restricciones.

### Infraestructura
- `docker-compose.yml`: `db` (imagen PostGIS 16, extensión aún no activada) + `mailpit` (captura de correo de desarrollo) + `api` (aplica migraciones y arranca uvicorn; lee `apps/api/.env`). Todos los puertos ligados a `127.0.0.1`.
- Servidor de desarrollo (Fase 3): API, Metro, Mailpit y PostgreSQL solo en `127.0.0.1`; `tailscale serve` los publica por HTTPS **dentro de la tailnet** (`https://<TS_HOST>` app, `:8443` API, `:8025` Mailpit), nunca `funnel`. `make env` (`infra/scripts/dev-env.sh`) genera `.env` y `apps/api/.env` con secreto aleatorio y CORS del origen de la tailnet; la cookie `Secure` y las comprobaciones CSRF se mantienen. Detrás de `tailscale serve` todos los clientes comparten IP para los límites por IP.
- Base de datos `cupid_test` creada por script de inicialización; las pruebas usan PostgreSQL real.
- CI en GitHub Actions: lint, tipos, pruebas y build web.

## 3. Organización modular del backend (convención)

Monolito modular. Cada módulo de negocio se creará **cuando tenga funcionalidad**, en:

```
src/cupid_api/modules/<modulo>/
  domain/          entidades, value objects, reglas puras (sin FastAPI ni SQLAlchemy)
  application/     casos de uso / servicios, transacciones, puertos
  infrastructure/  modelos SQLAlchemy, repositorios, integraciones
  presentation/    routers FastAPI y esquemas Pydantic (contratos HTTP)
```

Reglas: un módulo solo usa a otro a través de su capa `application` (interfaz pública), nunca sus tablas. Sin claves foráneas «mágicas» entre módulos sin documentarlo. Esto permite extraer más adelante matchmaking, mensajería o notificaciones a servicios propios.

Módulos previstos (orden aproximado de aparición): identity, users, profiles, preferences, location, matchmaking, evaluations, recommendations, matches, messaging, gamification, reputation, rankings, notifications, moderation, admin.

## 4. Pipeline de emparejamiento (etapas 1–2 en la Fase 5 ✅, 3–4 en la Fase 6 ✅, 5–7 en la Fase 7)

> Implementación real de la generación y la asignación: «Fase 5 — Motor de emparejamiento» (arriba) y §9. La asignación usa **reservas temporales por Cupido**, no una cola con `SKIP LOCKED`, porque varios Cupidos deben poder evaluar la misma pareja.

Pipeline con etapas desacopladas (cada una con su tabla/estado e idempotente):

1. **Generación de parejas candidatas** — por candidato, consulta acotada: filtros de elegibilidad (rol candidato activo, edad recíproca, orientación recíproca, no bloqueados, no emparejados ya) + `ST_DWithin` sobre índice GiST (PostGIS) + `LIMIT`. Procesamiento incremental por lotes (cursor) y reevaluación por eventos (perfil/preferencias modificados). Nunca O(n²) global.
2. **Asignación a Cupidos** — cola de trabajo con distribución equilibrada (menos evaluadas primero, excluye conflictos de interés), `SELECT … FOR UPDATE SKIP LOCKED`.
3. **Recepción de evaluaciones** (Fase 6, §10) — voto sobre una asignación autorizada en vivo; `UNIQUE (pair_id, cupid_account_id, cycle)` + `UNIQUE (cupid_account_id, operation_id)` (idempotencia); voto, asignación `completed`, exposición, agregado y actividad en **una** transacción.
4. **Agregación de votos** (Fase 6) — contadores incrementales por pareja y ciclo, **todos los votos con el mismo peso** (la reputación llegará después sin cambiar el modelo); estado de respaldo híbrido (mínimos + límite inferior de Wilson); reconstruible con `make evaluations-reconcile`.
5. **Generación de recomendaciones** (Fase 7, §11) — una **oportunidad compartida** por pareja y ciclo `supported`, revalidada en vivo; bucle periódico con candado + generación perezosa al abrir «Para ti»; topes por persona, orden determinista sin señales de la otra persona, caducidad (14 días).
6. **Aceptación individual** (Fase 7) — una participación por persona; decisión privada e idempotente (`connection_operations`), deshacer controlado.
7. **Creación de match** (Fase 7) — en la transacción de la segunda aceptación, tras bloquear la oportunidad; par canónico con `UNIQUE (account_low, account_high)` ⇒ un solo match por pareja, para siempre, incluso con aceptaciones concurrentes.

Algoritmos deterministas, explicables y configurables; sin dependencia de modelos de IA.

## 5. Escalabilidad y operación (evolución)

| Necesidad | Primera respuesta | Siguiente paso (solo con mediciones) |
|---|---|---|
| Más tráfico API | Réplicas stateless detrás de balanceador | Autoescalado |
| Consultas pesadas | Índices, paginación por cursor, evitar N+1 (`selectinload`) | Réplicas de lectura |
| Rate limiting | Por instancia | Redis 💤 |
| Rankings | Consultas agregadas / vistas materializadas | Redis sorted sets 💤 |
| Tareas asíncronas | Tareas acotadas en proceso / cron | Workers + cola 💤 |
| Chat | WebSockets en la API | Servicio de mensajería separado 💤 |
| Fotos | Ficheros locales tras `ObjectStorage` + URL firmadas + variantes WebP ✅ (Fase 4) | S3 compatible + URL prefirmadas/CDN; procesado en cola si se mide la necesidad |

Observabilidad: logs JSON con `request_id` ✅ → métricas y trazas (OpenTelemetry) 🔜 → Sentry o equivalente (requiere autorización de costes) 🔜. Copia y restauración de BD + fotos (`make backup` / `make restore`) probadas en local y en Compose ✅ (Fase 4); copias cifradas y fuera del servidor antes de la beta 🔜.

Objetivos de rendimiento iniciales: p95 < 300 ms en lecturas y < 500 ms en escrituras de la API con la carga objetivo de la beta. **Medido en la Fase 13** ([infra/load/RESULTS.md](../infra/load/RESULTS.md); un proceso, API, PostgreSQL y generador en la misma máquina de 4 vCPU): ~50–57 req/s limitado por la CPU del único proceso; p95 ≈ 3 s con 100 usuarios virtuales (objetivo **no** alcanzado a esa concurrencia), agotamiento del pool a 500. Endurecimiento de la Fase 13 (entorno obligatorio, guarda contra la evasión de suspensiones, timeouts de PostgreSQL, latidos de bucles): [ADR 0028](decisions/0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md).

## 6. Seguridad por diseño

- Autorización siempre en el servidor; el frontend nunca es la única validación.
- Secretos solo en variables de entorno / gestor de secretos; `.env` ignorado por Git.
- Sin datos personales en logs; errores sin detalles internos.
- Credenciales en el dispositivo con `expo-secure-store`; autenticación con primitivas estándar (Argon2id, JWT corto + refresh rotatorio, OIDC para Apple/Google) ✅ (Fase 3, ADR 0013).
- Límites de frecuencia en memoria por instancia ✅; con varias réplicas → PostgreSQL o Redis 💤 (ADR futuro).
- Separación pública/privada de datos de perfil y ubicación aproximada (municipio; nunca GPS) ✅ (Fase 4).

## 7. Clasificación de datos del perfil y visibilidad (Fase 2; en servidor desde la Fase 4)

| Clase | Datos | Quién los ve | Notas |
|---|---|---|---|
| **Público** | Nombre de pila, edad, ciudad, profesión, bio, intereses (máx. 5), fotos (original + encuadre `crop`) | Propietario, Cupidos que evalúan, quien recibe la recomendación, match futuro | Sin apellidos. A Cupidos nunca se muestra distancia |
| **Privado** | Fecha de nacimiento exacta, preferencias de búsqueda (géneros, edad, distancia: límites estrictos), completitud, roles | Solo el propietario (y el servidor para elegibilidad) | La edad se deriva; nunca se presenta como verificada (Fase 3) |
| **Sensible** (art. 9 RGPD) | Género y géneros buscados (revelan orientación) | Solo el propietario y el servidor | Requiere consentimiento explícito y revisión jurídica antes de usuarios reales |
| **Interno** | Índice de candidatos del motor [5] (copia mínima de género, preferencias, fecha de nacimiento y municipio: se borra con la cuenta y al retirar el consentimiento), parejas, puntuaciones, cubos, asignaciones y exposición [5], coordenadas aproximadas del municipio (PostGIS), claves de almacenamiento y rutas de fichero de las fotos, estados de moderación/procesamiento, versiones, métricas, señales antiabuso | Solo el servidor | A otras personas solo distancia aproximada (redondeada a 5 km) en «Para ti»; las fotos solo por URL firmadas |
| **Cuenta (privado)** [3] | Correo, estado de verificación, fecha de nacimiento declarada, consentimientos, métodos de acceso (correo del proveedor solo enmascarado), sesiones | Solo el propietario (`GET /account`) | Nunca en vistas públicas ni en logs |
| **Secreto** [3] | Hash de contraseña, hashes de tokens y códigos, secreto de firma | Nadie (solo el servidor los verifica) | Nunca en respuestas, logs ni `repr` |

Reglas: la vista pública se construye con una función dedicada (`to_public_view` / `toPublicProfile`) y las pruebas comprueban que no contiene datos privados; no se registran cuerpos de petición ni la cabecera de identidad; no se infiere nada (orientación, personalidad, preferencias) a partir de fotos. **Pendiente de revisión jurídica y de seguridad antes de datos reales:** base legal y consentimiento de datos sensibles, verificación de edad, conservación, exportación y eliminación (RGPD), EIPD, términos y privacidad, moderación de fotos.

## 8. Esquema de perfiles y fotos (implementado en la Fase 4) ✅

Proyecciones (todas probadas sin datos privados): `to_owner_view` (propietario), `to_preview` (vista previa: lo que verán otros), `to_cupid_view` (Cupidos: sin apellidos ni distancia) y `to_recipient_view` (quien recibe la propuesta: distancia aproximada). Las Fases 5+ deben consumirlas desde `profiles.application`, nunca las tablas.

- `profiles(account_id PK/FK → accounts ON DELETE CASCADE, first_name, gender, locality_id → localities, bio, occupation, is_cupid, is_seeking, version, created_at, updated_at)` — `CHECK (is_cupid OR is_seeking)`; sin fecha de nacimiento (está en `accounts`); índice parcial `(gender) WHERE is_seeking`.
- `localities(id = código INE, name, province, province_code, search_name, population, location geography(Point,4326))` — GiST en `location`; búsqueda por prefijo normalizado.
- `search_preferences(account_id PK, genders text[], any_gender, age_min, age_max, max_distance_km, version, updated_at)` — límites estrictos; `CHECK (18 <= age_min <= age_max <= 99)`, `any_gender` exclusivo con `genders`; GIN en `genders`.
- `profile_interests(account_id, interest_id, position 0..4)` (PK compuesta). `profile_lifestyle`, `profile_traits` y `profile_prompts` se eliminaron en `0014` (S1).
- `matchmaking_pair_quips(pair_id PK → matchmaking_pairs, status, text ≤ 280, context_fingerprint, policy_version, provider, model, generations, attempts, claim_token, lease_until, next_attempt_at, last_error, called_on, day_calls, generated_at, …)` (S1, `0015`): una frase por pareja canónica; nunca guarda el contexto enviado.
- `onboarding_drafts(account_id PK, step, values jsonb ≤ 32 KiB, revision, updated_at)`.
- `profile_photos(id uuid PK, account_id, client_upload_id, status, position, replaces_photo_id, storage_key, width, height, byte_size, mime_type, crop_x/y/width/height, moderation_status, failure_code, timestamps)` — `UNIQUE(account_id, position) DEFERRABLE`, posición solo en `ready`, `storage_key ~ '^[0-9a-f]{32}$'`, encuadre todo-o-nada.
- **Elegibilidad (Fase 5):** se recalcula con `compute_eligibility` (perfil completo ∧ consentimiento vigente ∧ cuenta activa ∧ edad declarada 18–99); filtro mutuo de género (`any_gender` explícito; lista vacía ≠ cualquiera), edades dentro de los límites del otro y `ST_DWithin` con la menor distancia máxima. Nunca todos contra todos.

## 9. Esquema del motor de emparejamiento (Fase 5) ✅

Migración `0005_matchmaking`. Todas las claves de cuenta con `ON DELETE CASCADE`; además, los oyentes borran o invalidan en la transacción de eliminación o de retirada del consentimiento.

- `matchmaking_candidates(account_id PK, gender, birth_date, any_gender, accepted_genders text[], age_min, age_max, max_distance_km, locality_id, location geography, interests text[], profile_version, preferences_version, active_pair_count, last_found_count, scan_cursor, joined_at, last_seeded_at, refreshed_at)` — GiST `location`, `(gender, birth_date)`, GIN `accepted_genders`, `(active_pair_count, last_seeded_at)`, `(refreshed_at)`; mismos CHECK que las preferencias.
- `matchmaking_pairs(id, account_low, account_high, status active|invalidated, invalid_reason, bucket, score 0–1000, score_components, engine_version, revision, versiones de perfil y preferencias de ambos, assigned_count, viewed_count, timestamps)` — `CHECK (account_low < account_high)` y `UNIQUE (account_low, account_high)`: un par no ordenado único y sin autoemparejamientos (base de «un solo match» en la Fase 7); índice parcial de selección sobre las activas.
- `matchmaking_assignments(id, pair_id, cupid_account_id, status assigned|viewed|expired|invalidated|released|withdrawn|completed, pair_revision, engine_version, assigned_at, expires_at, delivered_at, viewed_at, closed_at, close_reason)` — `UNIQUE (pair_id, cupid_account_id)`; `completed` reservado a la Fase 6.
- `matchmaking_exposure(account_id, period_start, assigned, viewed, last_assigned_at, last_viewed_at)` — PK compuesta.
- `dev_synthetic_accounts(account_id, dataset, seed, created_at)` — marca de cuentas de pruebas; el índice las excluye en producción.
- Configuración del motor: en código (`EngineConfig`, versión en cada pareja y asignación) + JSON opcional (`MATCHMAKING_CONFIG_PATH`); sin tabla hasta que exista un panel de administración.


## 10. Esquema de evaluaciones comunitarias (Fase 6) ✅

Migración `0006_evaluations` ([ADR 0017](decisions/0017-evaluaciones-comunitarias-y-respaldo.md), [ADR 0018](decisions/0018-ciclos-de-evaluacion.md)). Módulo `evaluations`, que depende de `matchmaking.application`, `profiles.application`, `identity.application` y `core`; `matchmaking` **no** importa `evaluations` (el estado que necesita para asignar vive en `matchmaking_pairs` y lo escribe `evaluations` mediante `matchmaking/application/evaluation_hooks.py`).

- `matchmaking_pairs` + `evaluation_cycle`, `evaluation_open`, `evaluation_priority`; `matchmaking_assignments` + `evaluation_cycle` (`UNIQUE (pair_id, cupid_account_id, evaluation_cycle)`); `matchmaking_exposure` + `evaluated`.
- `evaluations(id, operation_id, cupid_account_id, pair_id, member_low, member_high, assignment_id, cycle, decision fit|no_fit, created_at, assignment_delivered_at, policy_version, cycle_policy_version, engine_version, status valid|invalidated, invalid_reason, invalidated_at, invalidated_by, detached_at)`. Unicidades por operación, asignación y (pareja, Cupido, ciclo). Además:
  - FK compuestas hacia la asignación y la pareja, con `ON DELETE SET NULL (cols)`;
  - `CHECK` de no autoevaluación y `ck_evaluations_pair_needs_assignment`.
- `evaluation_pair_cycles(pair_id, cycle, status open|superseded|expired, support_state, fits, no_fits, valid_count, distinct_cupids, confidence, first/last_vote_at, supported_at, decided_at, policy_version, baseline_low/high jsonb (huellas con hashes, sin texto), material_change_at, …)`.
- `evaluation_cupid_daily(cupid_account_id, day, fits, no_fits, last_at)` — actividad del Cupido (UTC).
- `evaluation_policies` (versión, JSON, SHA-256, activaciones), `evaluation_signals` (señales antiabuso, solo cifras), `evaluation_audit` (invalidaciones, correcciones, ciclos, políticas).
- Política única: `evaluations/domain/policy.py` (presets `default` = `sup-1`, `small-community` = `sup-1-small`; JSON opcional `EVALUATIONS_POLICY_FILE`, `EVALUATIONS_POLICY_PRESET`). El tope de asignaciones por pareja y ciclo del motor sale de ella al arrancar.
- Interfaz para la Fase 7: `evaluations/application/support_queries.py` (`supported_pairs`, `contributing_evaluations`), sin ruta HTTP; quien la use debe revalidar elegibilidad y consentimientos.

## 11. Recomendaciones, decisiones y matches (Fase 7)

Migración `0007_connections` ([ADR 0019](decisions/0019-oportunidades-de-conexion-y-recomendaciones.md), [ADR 0020](decisions/0020-decisiones-matches-y-conexiones.md)). Módulo `connections`, que depende de `matchmaking.application` (`connection_hooks.py`: revalidación de la pareja con el mismo predicado que la entrega a Cupidos y `recommendation_lock`), `evaluations.application` (`support_queries`: parejas respaldadas, soporte por ciclo, votos que contribuyeron; `activity`), `profiles.application`, `photos.application`, `identity.application` y `core`. Nadie importa `connections`.

- `connection_opportunities`: la recomendación **compartida** de una pareja en un ciclo respaldado. Lleva `UNIQUE (pair_id, cycle)` (generación idempotente) y un índice único parcial `(account_low, account_high) WHERE status='open'`. Estado `open|matched|closed` (`expired|declined|invalidated`), instantánea mínima del respaldo, versiones `rec-1` y `attr-1`.
- `connection_participants`: una fila por persona y oportunidad. Su `id` es el **identificador público** de la recomendación. Estado `pending|interested|declined`, con `reversals` y `recoveries`.
- `matches`:
  - `UNIQUE (account_low, account_high)` + `CHECK (account_low < account_high)` + `UNIQUE (opportunity_id)`;
  - estado `active|ended|restricted|unavailable`;
  - celebración por persona;
  - `ended_by` solo interno.
- `connection_evidence`: referencias a los votos válidos que respaldaron la oportunidad (atribución `attr-1`). Las cifras exigen en cada consulta que el voto siga `valid`.
- `connection_operations` (idempotencia por cuenta y `operationId`) y `connection_events` (outbox: solo tipo e ids, sin consumidores hasta las Fases 8–12).
- `matchmaking_pairs.recommendation_lock` (`recommended|matched|declined`): la pareja no se asigna a Cupidos ni abre ciclos mientras haya oportunidad, match o memoria de rechazo.
- Generación: el bucle de la API (60 s, candado consultivo `50_007`) recorre con cursor solo las parejas `supported` **sin** `recommendation_lock` (`supported_pairs(only_unlocked=True)`) y cierra las vencidas; «Para ti» genera de forma perezosa para la persona que lo abre. Una cuenta inactiva es un motivo de revalidación **transitorio** (`account_inactive`): la oportunidad no se entrega ni admite decisiones, pero no se cierra.
- Orden de bloqueo: oportunidad → participaciones → match → pareja. Autorización central: `connections.application.safety.can_connect` (cuentas activas; bloqueos en la Fase 8) y `authorization.authorize_match` (para el chat de la Fase 9).
- Fotos de terceros: `/media/assignments/…` (Cupido) y `/media/connections/{recommendations|matches}/…` (candidatos y conexiones). Cada superficie tiene su clave derivada y comprueba en BD en cada petición.

## 12. Seguridad, bloqueo, denuncias y moderación (Fase 8)

Decisiones: [ADR 0021](decisions/0021-seguridad-transversal-y-bloqueos.md) (política central, bloqueos, restricciones), [ADR 0022](decisions/0022-moderacion-denuncias-medidas-y-administracion.md) (denuncias, casos, medidas, apelaciones, administración, auditoría), [ADR 0023](decisions/0023-publicacion-y-moderacion-de-fotos-y-perfiles.md) (fotos y perfiles). Detalle: [phases/08](phases/08-trust-safety-and-moderation.md).

- **Dependencias:** `identity ← safety ← {profiles, photos, matchmaking, evaluations, connections} ← moderation`. `safety` es la única fuente de «¿pueden interactuar?»; los módulos registran resolutores y oyentes al arrancar.
- **Política central sin caché**, por lotes y con fragmentos SQL; vigencia de medidas evaluada en lectura; bloqueos consultivos de seguridad antes de cualquier bloqueo de fila.
- **Capacidades:** `discover`, `evaluate`, `contact`, `publish`; la suspensión quita todas y revoca sesiones, pero deja entrar para ver la medida, apelar, el centro de seguridad y la cuenta.
- **Bloqueo:** termina el match para siempre, cierra la oportunidad, invalida la pareja y las asignaciones incompatibles; las fotos se revalidan en cada petición; enfriamiento de 90 días tras desbloquear.
- **Moderación:** denuncias por manija (solo lo que se pudo ver), casos agrupados por (sujeto, familia), estados validados en servidor, medidas proporcionadas y apelables, evidencias mínimas con retención, auditoría solo inserción encadenada con SHA-256.
- **Administración:** roles separados de los funcionales y concedidos solo por CLI local; comprobación en BD en cada petición; reautenticación para alto impacto; guarda MFA en staging/producción; panel estático `apps/admin` servido en `/admin/` con CSP estricta.
- **Clasificación de datos (§7) ampliada:** bloqueos, denuncias, casos, evidencias, medidas y auditoría son datos internos; nunca se exponen a la persona denunciada ni a terceros. El denunciante es seudónimo incluso para los moderadores.

**Ajustes tras la revisión de seguridad (D-01..D-07):**
- conflicto de interés en moderación: 404 uniforme para casos propios o denunciados por uno mismo;
- nunca se resuelven apelaciones propias;
- la cola de fotos no permite navegar libremente ni reinstaurar fotos retiradas por una medida;
- las réplicas de decisiones leen en vivo el estado del match;
- el voto repetido se responde sin bloqueos;
- índices de la cola de casos;
- al eliminar una cuenta se borran sus bloqueos (`SafetyLifecycle`), porque las cuentas se conservan como lápida y el `CASCADE` nunca actúa.

## 13. Chat privado entre matches (Fase 9)

Decisión: [ADR 0024](decisions/0024-chat-privado-y-tiempo-real.md). Contrato: [09](phases/contracts/09-contract.md). Detalle: [phases/09](phases/09-private-chat.md).

- **Dependencias:** `identity ← safety ← connections ← chat ← moderation`. `chat` entra en conexiones solo por `connections.application.chat_access` (autorización en vivo, proyección de la otra persona, outbox `connection_events`).
- **Modelo:** `chat_conversations` (PK = id del match, FK compuesta con sus dos miembros; `last_seq`, lectura y no leídos por lado) y `chat_messages` (`seq` por conversación, `sender_side` low/high en lugar del id del emisor, idempotencia `UNIQUE(conversation, side, client_message_id)`, cuerpo 1..2000). Migración `0009_chat`.
- **Autorización:** cada lectura y escritura (HTTP y WebSocket) revalida en BD: `member(contact)` + `authorize_match(...).accessible`. No miembro ⇒ 404 idéntico; miembro sin acceso ⇒ 410 sin motivo. Envíos con el bloqueo consultivo compartido de `safety` antes de autorizar.
- **Tiempo real:** WebSocket `/api/v1/chat/socket`, autenticado con el primer frame (nunca token en URL), `Origin` en lista permitida; hub en memoria de la instancia que solo avisa tras el commit. PostgreSQL es la verdad: el cliente recupera con `after=<seq>`. Revalidación por operación, antes de cada entrega, periódica y por disparos tras commit (cierre de sesión, bloqueo, medidas, fin de match). **Una instancia** hasta `LISTEN/NOTIFY`.
- **Moderación:** objetivos `conversation` y `message`; una denuncia de mensaje guarda solo ese mensaje como evidencia `message_snapshot`.
- **Clasificación de datos (§7) ampliada:** los mensajes son datos privados de las dos personas; nunca en logs, métricas, eventos ni auditoría; la evidencia de moderación es sensible y con retención propia.

## 14. Reputación, niveles, insignias y ranking (Fase 10)

Decisión: [ADR 0025](decisions/0025-reputacion-niveles-insignias-y-ranking.md). Contrato: [10](phases/contracts/10-contract.md). Detalle: [phases/10](phases/10-ranking-levels-badges.md).

- **Dependencias:** `reputation` es el último módulo y nadie lo importa. Lee por fachadas nuevas de solo lectura: `connections.application.reputation_facts` (contribuciones `attr-1`, contactos, créditos recíprocos, outbox, autorización del feedback), `chat.application.reputation_facts` (conversación recíproca como booleano, sin leer `body`), `evaluations.application.reputation_facts` (invalidaciones), `profiles.application.reputation_facts` (nombre de pila de Cupidos activos) y `safety.application.policy`.
- **Dominio puro** (`reputation/domain`): `scoring` (hechos → resultado → estadísticas + reglas antiabuso), `levels` (histéresis), `badges` (catálogo), `ranking` (elegibilidad, bandas, posiciones), `messages`; política versionada `rep-1` y catálogo `badges-1`. Determinista: reprocesar es inocuo.
- **Procesamiento:** cola `reputation_dirty` alimentada por `connection_events` (cursor en la misma transacción), actividad del chat e invalidaciones (cursores de marca de tiempo), feedback (misma transacción), eliminación de cuenta (oyente en posición 0) y barrido diario; recálculo por Cupid con bloqueo consultivo; bucle en proceso (`REPUTATION_INTERVAL_SECONDS`, 60 s). Sin Redis ni colas externas.
- **Ranking:** ejecuciones materializadas cada hora (`reputation_ranking_runs/entries`) con paginación por cursor sobre la última ejecución y filtro en vivo de participación y restricciones.
- **Clasificación de datos (§7) ampliada:** puntuación, anomalías, feedback individual y ledger son **internos**; recomendaciones, conexiones y meses con conexiones son **del propio Cupido**; nivel, sello, insignias, nombre de pila y posición son **públicos solo con participación voluntaria** en el ranking (handle aleatorio, nunca el id de cuenta ni fotos).

## 15. Recompensas y visibilidad (Fase 11)

Decisión: [ADR 0026](decisions/0026-recompensas-y-visibilidad-de-cupidos.md). Contrato: [11](phases/contracts/11-contract.md). Detalle: [phases/11](phases/11-rewards-and-visibility.md).

- **Dentro de `reputation`** (sigue siendo el último módulo; nadie lo importa): `domain/rewards.py` (catálogo `rewards-2`: mismas reglas que `rewards-1`, solo nombres, ADR 0031; estados, concesiones y revocaciones debidas, marcas públicas), `domain/spotlight.py` (política `rwd-1`, selección con rotación, topes y diversidad), `application/rewards.py` (concesión dentro de `recompute_cupid`, caducidad, revocación), `application/spotlight.py` (ejecuciones materializadas y filtro en vivo), `application/rewards_service.py` (rutas).
- **Concesión:** en el recálculo del Cupido, tras las insignias, con el mismo bloqueo consultivo y transacción; `UNIQUE (cupid, recompensa, ocurrencia)` + `ON CONFLICT DO NOTHING`; congelado ⇒ nada. El estado se calcula al leer (`state_of`); el bucle solo marca `expired_at` y escribe el ledger.
- **«Descubrir Cupidos»:** ejecuciones cada 6 h (`reputation_spotlight_runs/entries`, también historial de exposición), lectura con filtro en vivo (consentimiento, alias, recompensa vigente, restricciones, bloqueos con quien mira) y orden estable por espectador. Totalmente separado del motor, de Cupido y de «Para ti».
- **Clasificación de datos (§7) ampliada:** concesiones, fechas y estados son **del propio Cupido**; marcas vigentes y tarjeta, **públicas solo con consentimiento** (ranking o «Descubrir»); historial de exposición y motivos exactos de revocación, **internos**.

## 16. Notificaciones y comunicaciones (Fase 12)

Decisión: [ADR 0027](decisions/0027-notificaciones-y-comunicaciones.md). Contrato: [12](phases/contracts/12-contract.md). Detalle: [phases/12](phases/12-notifications.md).

- **Dependencias:** `notifications` es el último módulo (`… ← reputation ← notifications`) y nadie lo importa. Lee por fachadas de solo lectura `*/application/notification_facts.py` de `identity`, `connections`, `chat`, `reputation` y `moderation`, y por `safety.application.policy`. Ningún productor se ha modificado.
- **Dominio puro** (`notifications/domain`): `catalog` (`ntf-cat-1`: 16 tipos con categoría, prioridad, canales, privacidad, destino, agrupación y caducidad), `rendering` (textos en español; push según el modo genérico/detallado/sin push), `policy` (`ntf-1`: topes, silencio con zona IANA, gracia y enfriamiento del chat, reintentos, retención), `preferences`, `devices`.
- **Flujo:** captura idempotente de los outbox existentes (`connection_events`, `reputation_ledger`, `security_events`, `moderation_actions/appeals`, estado de `chat_conversations`) con cursor + ventana de solape de 2 min, `dedupe_key` única y horizonte de 29 días (por debajo de la retención de eventos, para no recrear avisos tras la purga) → `notification_events` → procesamiento (revalidación en vivo, preferencias, centro in-app con agrupación, decisión de push) → `notification_deliveries` por dispositivo → envío tras el puerto `PushProvider` (Expo o simulado) con nueva revalidación → recibos → mantenimiento. Bucle en proceso (`NOTIFICATIONS_INTERVAL_SECONDS`, 5 s), `FOR UPDATE SKIP LOCKED`, seguro con varias instancias. Sin Redis ni colas externas.
- **Estados de envío:** `pending → processing → sent` (el proveedor aceptó) `→ accepted` (recibo ok de APNs/FCM) · `failed` · `cancelled` · `invalid_token`. Ninguno significa «visto».
- **Clasificación de datos (§7) ampliada:** notificaciones, preferencias y dispositivos son **del propio usuario**; tokens push, eventos, entregas y motivos de omisión son **internos** (nunca salen de la API; los tokens nunca van a logs). Las notificaciones guardan códigos, nombres de catálogo, recuentos e ids, nunca nombres de terceros ni texto de mensajes.
- **Privacidad temporal:** «Mi impacto» se procesa como resumen diario (18:00 UTC, ≥ 6 h después del match) para no dar cronología (ADR 0020 §10). El envío exige una sesión viva (no revocada, no caducada y usada en los últimos `refresh_idle_days`).
- **App:** `src/push/` es el único punto de contacto con `expo-notifications` (carga diferida; sin módulo en web ni en Expo Go Android); el token push vive solo en memoria y en el almacenamiento del ámbito solo se guarda el id del dispositivo; al cerrar sesión se da de baja el dispositivo y se vacía la bandeja.

## 17. Preparación para producción: MFA, moderación `mod-2`, privacidad y eliminación web (Fase 15)

Decisiones: [ADR 0034](decisions/0034-mfa-administrativa-totp.md), [ADR 0035](decisions/0035-moderacion-mod-2-justificacion-y-escaner.md), [ADR 0036](decisions/0036-privacidad-exportacion-contactos-y-eliminacion-web.md). Detalle: [phases/15](phases/15-production-readiness.md). Migración `0019_production_readiness`.

- **Dependencias:** `privacy` es el último módulo (`… ← notifications ← privacy`) y nadie lo importa; lee por fachadas `*/application/privacy_facts.py` de los 11 módulos. `safety/application/moderation_facts.py` da a `moderation` recuentos de bloqueos (nunca las otras personas).
- **MFA** (`moderation/application/mfa.py`, tablas `admin_mfa_factors`, `admin_mfa_recovery_codes`, `admin_mfa_sessions`): TOTP de `cryptography`, secreto AES-256-GCM con clave fuera de la BD, elevación por sesión de inicio de sesión; `require_admin` es la única puerta del panel.
- **Moderación:** catálogo `mod-2`, `moderation_actions.justification` y `moderation_cases.resolution_justification` (internos), objetivos `sla-1` calculados al leer, retención de contenido CSAE (`application/withholding.py`).
- **Escaneo:** puerto `core/content_scan` (`disabled`/`fake`); fotos marcadas ⇒ `needs_review`.
- **Identidad:** `accounts.age_rejected_at` (bloqueo de edad), `consent_records.context`, retos `delete_account` (correo y SMS), `account_deletion_receipts` (hash del token; sondas de limpieza registradas por `photos`). La eliminación web y la de la app comparten el mismo núcleo.
- **Páginas públicas** (`core/public_pages.py`): `apps/public-web/{legal,cuenta,assets}` servidas por la API con CSP estricta, también en producción (a diferencia de `/admin/`).
- **Clasificación de datos (§7) ampliada:** la exportación es del propio usuario; justificaciones, objetivos de tiempo, factores MFA y recibos son **internos**. Inventario completo: [privacy/data-inventory.md](privacy/data-inventory.md).
