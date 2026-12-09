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
- **Fuente de datos intercambiable**: las pantallas consumen interfaces (`CupidRepository`, `RecommendationRepository`, `ProfileRepository`) a través de TanStack Query. Implementación actual: `data/mock` (sintética, en memoria). `EXPO_PUBLIC_DATA_SOURCE=api` se implementará en la Fase 4; mientras tanto falla de forma explícita.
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
- **Autorización reutilizable:** `current_account` (sesión válida, cuenta activa; permite requisitos pendientes) y `require_ready_account` (sin requisitos; 403 `account_requirements_pending`). La identidad sale siempre del token, nunca de identificadores enviados por el cliente. El sandbox `/me/*` sigue aislado y no autentica rutas reales (pruebas).
- **Correo:** en staging/producción SMTP con STARTTLS obligatorio salvo relé en *loopback*; los fallos de envío solo registran la clase del error.
- **Sesión:** acceso JWT HS256 10 min + comprobación de sesión en BD; refresh opaco rotatorio (SHA-256 en BD, detección de reutilización, gracia de 15 s → 409). Nativo: refresh en `expo-secure-store`. Web: cookie `cupii_rt` `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth` + `X-Cupii-Client: web` + `Origin`.
- **App:** `data/http` (cliente fetch con timeout y problem+json → `AuthError`), `data/auth` (`AuthApi`, `tokenStore`, `SessionManager` con renovación *single-flight*), `session/AuthProvider` (estados `loading/signedOut/expired/disabled/signedIn/demo`), `domain/auth` (`resolveAuthRoute`, validación, mensajes), `features/auth` (acceso, registro, verificación, recuperación, requisitos) y `features/account` (cuenta y seguridad). Navegación: `index.tsx` resuelve primero la identidad y después el flujo existente (modo → asistente → tutorial → pestañas).
- **Aislamiento local por cuenta** (hasta la Fase 4): todas las claves de AsyncStorage pasan a `cupii.scope.<accountId|demo>.<clave>`; `DataSourceProvider` y `SessionProvider` reciben el ámbito y la caché de TanStack Query se vacía al cambiarlo (durante el render, antes de que los hijos la lean). Una renovación en vuelo de la sesión anterior se descarta al cerrar sesión (`SessionManager` con generación). Las claves antiguas sin ámbito se borran al arrancar.

  | Clave (por ámbito) | Contenido |
  |---|---|
  | `roles.v1`, `activity.v1`, `onboarding.v1` | Sesión local (roles, actividad, tutorial) |
  | `demo.my-profile.v2`, `demo.profile-draft.v2`, `demo.recommendations.v1` | Perfil de prueba, borrador y respuestas de «Para ti» |
  | `cupii.auth.demo.v1` (global) | Indicador de modo demo (sin datos personales) |
  | SecureStore `cupii.auth.refresh.v1` (solo nativo) | Token de renovación |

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

## 4. Diseño futuro del emparejamiento 🔜

Pipeline con etapas desacopladas (cada una con su tabla/estado e idempotente):

1. **Generación de parejas candidatas** — por candidato, consulta acotada: filtros de elegibilidad (rol candidato activo, edad recíproca, orientación recíproca, no bloqueados, no emparejados ya) + `ST_DWithin` sobre índice GiST (PostGIS) + `LIMIT`. Procesamiento incremental por lotes (cursor) y reevaluación por eventos (perfil/preferencias modificados). Nunca O(n²) global.
2. **Asignación a Cupidos** — cola de trabajo con distribución equilibrada (menos evaluadas primero, excluye conflictos de interés), `SELECT … FOR UPDATE SKIP LOCKED`.
3. **Recepción de evaluaciones** — `UNIQUE (pair_id, cupid_id)` + clave de idempotencia; validación de elegibilidad en la transacción.
4. **Agregación de votos** — contadores por pareja ponderados por reputación (recalculable).
5. **Generación de recomendaciones** — umbrales configurables + equilibrio de exposición + exposición mínima garantizada.
6. **Aceptación individual** — una fila por persona y recomendación.
7. **Creación de match** — transacción única; par canónico `(LEAST(a,b), GREATEST(a,b))` con `UNIQUE` ⇒ un solo match incluso con aceptaciones concurrentes.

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
| Fotos | S3 compatible + URLs firmadas + redimensionado 🔜 | CDN |

Observabilidad: logs JSON con `request_id` ✅ → métricas y trazas (OpenTelemetry) 🔜 → Sentry o equivalente (requiere autorización de costes) 🔜. Backups y restauración probados antes de la beta 🔜.

Objetivos de rendimiento iniciales (a validar con pruebas de carga en Fase 12; **no hay mediciones todavía**): p95 < 300 ms en lecturas y < 500 ms en escrituras de la API con la carga objetivo de la beta.

## 6. Seguridad por diseño

- Autorización siempre en el servidor; el frontend nunca es la única validación.
- Secretos solo en variables de entorno / gestor de secretos; `.env` ignorado por Git.
- Sin datos personales en logs; errores sin detalles internos.
- Credenciales en el dispositivo con `expo-secure-store`; autenticación con primitivas estándar (Argon2id, JWT corto + refresh rotatorio, OIDC para Apple/Google) ✅ (Fase 3, ADR 0013).
- Límites de frecuencia en memoria por instancia ✅; con varias réplicas → PostgreSQL o Redis 💤 (ADR futuro).
- Separación pública/privada de datos de perfil y ubicación aproximada 🔜.

## 7. Clasificación de datos del perfil y visibilidad (Fase 2)

| Clase | Datos | Quién los ve | Notas |
|---|---|---|---|
| **Público** | Nombre de pila, edad, ciudad, profesión, bio, intereses, estilo de vida, rasgos, preguntas, fotos (original + encuadre `crop`) | Propietario, Cupidos que evalúan, quien recibe la recomendación, match futuro | Sin apellidos. A Cupidos nunca se muestra distancia |
| **Privado** | Fecha de nacimiento exacta, preferencias de búsqueda (géneros, edad, distancia: límites estrictos), completitud, roles | Solo el propietario (y el servidor para elegibilidad) | La edad se deriva; nunca se presenta como verificada (Fase 3) |
| **Sensible** (art. 9 RGPD) | Género y géneros buscados (revelan orientación) | Solo el propietario y el servidor | Requiere consentimiento explícito y revisión jurídica antes de usuarios reales |
| **Interno** | Ubicación precisa (futura, PostGIS), estados de moderación/procesamiento, métricas, señales antiabuso | Solo el servidor | A otras personas solo distancia aproximada en «Para ti» |
| **Cuenta (privado)** [3] | Correo, estado de verificación, fecha de nacimiento declarada, consentimientos, métodos de acceso (correo del proveedor solo enmascarado), sesiones | Solo el propietario (`GET /account`) | Nunca en vistas públicas ni en logs |
| **Secreto** [3] | Hash de contraseña, hashes de tokens y códigos, secreto de firma | Nadie (solo el servidor los verifica) | Nunca en respuestas, logs ni `repr` |

Reglas: la vista pública se construye con una función dedicada (`to_public_view` / `toPublicProfile`) y las pruebas comprueban que no contiene datos privados; no se registran cuerpos de petición ni la cabecera de identidad; no se infiere nada (orientación, personalidad, preferencias) a partir de fotos. **Pendiente de revisión jurídica y de seguridad antes de datos reales:** base legal y consentimiento de datos sensibles, verificación de edad, conservación, exportación y eliminación (RGPD), EIPD, términos y privacidad, moderación de fotos.

## 8. Esquema previsto para la Fase 4 (no implementado) 🔜

Tablas del módulo `profiles` (y `users`/`identity` de la Fase 3), pensadas para que la generación de candidatos (Fase 5) sea una consulta acotada e indexada, nunca todos contra todos:

- `profiles(user_id PK/FK, first_name, birth_date, city, gender, bio, occupation, is_cupid, is_seeking, seeking_ready, updated_at, version)` (sin `intent`: eliminada en la 2E, ADR 0011) — `CHECK (is_cupid OR is_seeking)`, `CHECK (birth_date <= current_date - interval '18 years')`.
- `profile_locations(user_id, point geography(Point) aproximado, city_id)` — índice GiST; nunca se expone.
- `search_preferences(user_id PK, genders gender[], any_gender bool, age_min, age_max, max_distance_km)` — límites estrictos (sin `intents` ni `strict_*`; ADR 0011) — `CHECK (18 <= age_min AND age_min <= age_max AND age_max <= 99)`.
- `profile_interests(user_id, interest_id, PK(user_id, interest_id))`, `profile_lifestyle(...)`, `profile_traits(...)` — ids del catálogo (texto estable o enum de PostgreSQL); índice por `interest_id` para afinidades.
- `profile_prompts(user_id, question_id, answer, PK(user_id, question_id))`.
- `profile_photos(id uuid PK, user_id, position, storage_key, width, height, mime_type, byte_size, processing_status, moderation_status, created_at, crop_x, crop_y, crop_width, crop_height)` (encuadre normalizado al original, 4:5; el original no se recorta, ADR 0012) — `UNIQUE(user_id, position) DEFERRABLE` para reordenar en una transacción; `CHECK (position BETWEEN 0 AND 5)`.
- **Elegibilidad:** índice parcial `ON profiles (gender, birth_date) WHERE is_seeking AND seeking_ready` + GiST de ubicación; las restricciones obligatorias y los límites de preferencias (géneros, edad, distancia) filtran en SQL; no hay preferencias blandas.
