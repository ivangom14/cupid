# Árbol funcional y técnico de cupii

> Dónde está cada cosa, para qué sirve y en qué fase apareció. Actualizar cuando se añadan módulos o funcionalidades. El *cómo* detallado está en [ARCHITECTURE](ARCHITECTURE.md); el *porqué*, en los [ADR](decisions/README.md).
> Leyenda: ✅ existe · 🟡 parcial (demo/local o solo contrato) · 🔜 futuro (sin código). Fase entre corchetes.

## 1. Mapa funcional

```
cupii
├── Identidad y acceso ............ ✅ [3]  REAL (PostgreSQL): registro, verificación por código, login, sesiones con refresh rotatorio, recuperación, edad declarada, consentimientos, cuenta y seguridad, eliminación
│     ├── Apple / Google .......... 🟡 [3]  verificación de ID tokens en el servidor (probada con JWKS de prueba); Apple en la app tras `EXPO_PUBLIC_APPLE_SIGN_IN`; Google en la app 🔜 (development build)
│     ├── Verificación real de edad  🔜     solo edad declarada (`ageStatus`)
│     └── Sandbox `/me` ........... 🟡 [2]  `X-Dev-User-Id`, aislado, solo desarrollo; lo sustituye la Fase 4
├── Modo demostración ............. 🟡 [3]  sin cuenta, ámbito local `demo`, nunca en producción
├── Perfiles ....................... 🟡 [2]  asistente, edición, vista previa (local, aislado por cuenta [3]); API /me en sandbox; PostgreSQL [4]
├── Preferencias ................... 🟡 [2]  géneros / «cualquier género», edad 18–99, distancia 5–300 km, todo límite estricto; sin intenciones [2E] (privadas, local)
├── Roles de usuario ............... 🟡 [1→2] Cupido / Busco pareja independientes (sesión local); PUT /me/roles en sandbox
├── Fotografías .................... 🟡 [1C→2] galería y recorte [1C]; gestor con selector directo, menú «⋯» y editor de encuadre 4:5 (original + metadatos `crop`, sin subir) [2→2E]; almacenamiento S3 [4]
├── Generación de parejas .......... 🔜 [5]  (parejas actuales: catálogo sintético [1C])
├── Evaluaciones de Cupidos ........ 🟡 [1C] binaria y definitiva, solo en el dispositivo; real [6]
├── Recomendaciones («Para ti») .... 🟡 [1C] demo con apoyo comunitario simulado; real [7]
├── Matches ........................ 🔜 [7–8]
├── Chat ........................... 🔜 [8]
├── Ranking y niveles .............. 🔜 [9–10]
├── Recompensas .................... 🔜 [10]
├── Notificaciones ................. 🔜 [11]
└── Seguridad y moderación ......... 🟡 guardas de demo en producción [1–1C]; clasificación de datos y vista pública [2]; bloqueo/denuncia [8]; moderación [12]
```

## 2. Árbol de directorios relevante

```
cupid/
├── README.md · CLAUDE.md · Makefile (`make help`)            punto de entrada, reglas, comandos
├── contracts/                                              [2] contratos generados desde Python (no editar a mano salvo validation-cases)
│   ├── openapi.json            OpenAPI completo (incluye rutas del sandbox)
│   ├── profile-catalog.json    vocabulario con ids estables + límites
│   └── validation-cases.json   casos compartidos pytest/Jest
├── apps/api/                                               FastAPI (monolito modular)
│   ├── src/cupid_api/
│   │   ├── main.py             create_app (factory) ← punto de entrada (uvicorn cupid_api.main:app)
│   │   ├── core/               [1] config (entornos, guardas; dev_sandbox_enabled con doble activación explícita [2], ADR 0010), db, errores RFC 9457, logs, middleware
│   │   ├── api/v1/router.py    build_api_router(settings): health + catálogo + /me (solo sandbox) [2]
│   │   ├── health/             [1] liveness / readiness
│   │   ├── contracts.py        [2] export/check de contracts/*.json
│   │   ├── modules/identity/   [3] identidad REAL (PostgreSQL) — ADR 0013
│   │   │   ├── domain/         vocabulary (enums, códigos de error), email, passwords (+ common_passwords.txt), age, documents, requirements
│   │   │   ├── application/    service (casos de uso transaccionales), ports, dependencies (`current_account`, `require_ready_account`), rate_policy, views
│   │   │   ├── infrastructure/ models + repository (SQLAlchemy), hasher Argon2id, tokens JWT, oidc (JWKS), email_senders (smtp/memory/console) + plantillas, rate_limiter (memoria), breached (HIBP, apagado)
│   │   │   ├── presentation/   schemas (contrato), routers (/auth, /account, /legal), cookies + CSRF, errors, mapping
│   │   │   └── bootstrap.py · maintenance.py · cli.py (disable | enable | purge)
│   │   └── modules/profiles/   [2] primer módulo de negocio
│   │       ├── domain/         catalog.py (enums e ids), models.py, rules.py (edad, validación, completitud, elegibilidad, vista pública), errors.py
│   │       ├── application/    service.py: ProfileService sobre el puerto ProfileStore
│   │       ├── infrastructure/ memory_store.py (sandbox; PostgreSQL en la Fase 4)
│   │       └── presentation/   schemas.py (contratos), mapping.py, routers.py (incl. `PATCH /me/photos/{id}` [2E])
│   ├── migrations/             [1] Alembic: 0001_baseline · 0002_identity [3] (9 tablas de identidad); perfiles en la Fase 4
│   └── tests/                  pytest con PostgreSQL real; tests/profiles/ [2]; tests/identity/ y tests/security/ (+ security/review2/: revisión final) [3]
├── apps/mobile/                                            Expo + React Native
│   ├── app.config.ts           configuración Expo (permiso de fotos [2])
│   ├── patches/                [2E] react-native-web+0.21.4.patch (patch-package; `postinstall`)
│   ├── scripts/                sync-demo-photos.mjs [1C] · generate-contracts.mjs [2]
│   ├── assets/demo-photos/     [1C] 26 fotos sintéticas + manifest.json
│   └── src/
│       ├── app/                rutas finas (Expo Router) ← punto de entrada `expo-router/entry`
│       │   ├── _layout.tsx     proveedores: Query, DataSource, Session, fuentes
│       │   ├── index.tsx       redirección: bienvenida / asistente [2] / tutorial / pestañas
│       │   ├── auth/           [3] acceso, register, verify, login, forgot, requirements, expired, disabled, legal
│       │   ├── account/        [3] cuenta y seguridad, password, sessions, privacy, delete
│       │   ├── welcome.tsx · onboarding.tsx   (welcome = elegir modo, tras la identidad)
│       │   ├── (tabs)/         cupid · recommendations («Para ti») · profile
│       │   └── profile/        [2] setup · preview · edit/[section]
│       ├── features/           pantallas y hooks por funcionalidad
│       │   ├── auth/           [3] pantallas de acceso, guardas (AuthGate/AppGate/AccountGate), ScopedProviders; social/ (puerto + Apple; Google no configurado)
│       │   ├── account/        [3] cuenta y seguridad
│       │   ├── onboarding/     [1B] bienvenida, tutorial
│       │   ├── cupid/          [1B–1C] baraja de parejas, ¡Flechazo!
│       │   ├── recommendations/[1B–1C] Para ti, Revisadas
│       │   ├── profile/        [1B→2] pestaña Perfil: cabecera, completitud, mi perfil, actividad, conexiones, modos, configuración
│       │   ├── profile-editor/ [2] asistente (6 pasos [2E]), edición por secciones, vista previa, hooks, mensajes de error
│       │   └── profile-photos/ [2→2E] PhotoManager, PhotoCropEditor + cropEditorMath [2E], operaciones puras, selector del dispositivo
│       ├── components/         reutilizables [1B–1C] (AppText, Button, Screen, ProfilePhoto, PhotoGallery, ProfileDetailSheet…) + form/ [2→2E: SelectField(.web), OptionRows, Slider, RangeSlider, SliderBase, sliderMath]
│       ├── platform/           [2E] viewportGuard (teclado/scroll) y focusVisible (foco solo con teclado), con variantes `.web`
│       ├── domain/             auth/ [3] (tipos, resolveAuthRoute, validación, mensajes); reglas puras: roles, afinidad, etiquetas [1–1C]; profile/ [2] (tipos, catálogo, edad, fechas y `crop` [2E], validación, completitud, vista pública)
│       ├── contracts/          [2] *.generated.ts (tipos y catálogo desde contracts/)
│       ├── data/               repositorios (interfaces) + DataSourceProvider (por ámbito [3]); mock/ (catálogo sintético [1C], myProfileRepository [2]); http/ y auth/ [3] (cliente API, tokenStore, SessionManager); storageScope.ts [3]
│       ├── session/            [1B] SessionProvider: roles, actividad, tutorial (AsyncStorage, por ámbito [3]); [3] AuthProvider + authContext (estado de identidad)
│       ├── design/ · lib/ · config/   tokens [1B] · swipe, motion, háptica · entorno y marca
│       └── test/utils.tsx      render con proveedores para Jest
├── infra/postgres/init/        [1] crea cupid_test
├── infra/scripts/dev-env.sh    [3] `make env`: crea .env y apps/api/.env (secreto aleatorio, CORS de la tailnet; nunca sobrescribe)
├── docker-compose.yml          [1] PostGIS 16 + API · [3] Mailpit (127.0.0.1:1025/8025)
├── .github/workflows/ci.yml    [1] API, contratos [2], app, Docker
└── docs/                       PRODUCT · ARCHITECTURE · PROJECT_TREE · ROADMAP · DESIGN_SYSTEM · CHANGELOG · QUALITY · DEMO_CATALOG
    ├── phases/                 INDEX + un documento por fase + contracts/ (contratos de trabajo)
    └── decisions/              ADR 0001–0013
```

## 3. Relación entre capas

```
Pantalla (app/ → features/) ──hooks TanStack Query──▶ Repositories (data/repositories.ts)
                                                         ├─ mock (data/mock, AsyncStorage por ámbito)  ← hoy
                                                         └─ api  (Fase 4: HTTP /api/v1)      ← mismo contrato
features ──▶ components (presentación) · domain (reglas puras) · session (estado local)
domain/profile ──tipos──▶ contracts/*.generated.ts ◀── generate-contracts.mjs ◀── contracts/*.json ◀── apps/api (Pydantic + catálogo)
apps/api: presentation ──▶ application ──▶ domain ;  application ──puerto──▶ infrastructure (identity: PostgreSQL [3]; profiles: memoria, PostgreSQL en la Fase 4)
Identidad: pantallas ──useAuth()──▶ AuthProvider ──▶ SessionManager (single-flight) ──▶ AuthApi ──▶ http client ──HTTPS──▶ /api/v1/auth|account
           AuthProvider.scope ──▶ DataSourceProvider / SessionProvider (claves `cupii.scope.<id|demo>.*`)
```

Reglas de dependencia: las pantallas no importan `data/mock` (ESLint + `isolation.test.ts`); un módulo backend solo usa otro a través de `application`; `domain` no depende de React, FastAPI ni SQLAlchemy.

## 4. Componentes reutilizables clave

| Componente | Fase | Uso |
|---|---|---|
| `Screen` (`footer` fijo), `ScreenHeader`, `AppText`, `Button`, `IconButton`, `Chip`, `ToggleRow`, `StatTile` | 1B | Toda pantalla |
| `ProfilePhoto`, `PhotoGallery`, `photoCrop` | 1C | Única vía de carga de imágenes; recorte por foco |
| `ProfileDetailSheet` | 1B–1C | Perfil completo; reutilizado en la vista previa del perfil propio [2] |
| `FlechazoMark` | 1C | Símbolo de ¡Flechazo! |
| `form/`: `TextField`, `DateOfBirthField`, `ChoiceChips`, `NumberStepper`, `StepProgress`, `FormSection`, `FieldErrorText` | 2 | Formularios del perfil |
| `form/`: `SelectField`, `OptionRows`, `Slider`, `RangeSlider` · `IconButton` talla `xs` | 2E | Fecha (Día/Mes/Año), género buscado, edad y distancia; botón «⋯» compacto |
| `PhotoManager` | 2 | Gestión de fotos (añadir, principal, mover, sustituir, eliminar, ver) |
| `PhotoCropEditor` | 2E | Encuadre 4:5 con arrastre y pellizco; guarda `crop` sobre el original |
| `form/PasswordField` | 3 | Contraseña con mostrar/ocultar accesible y autocompletado de gestores |

## 5. Pruebas, migraciones y contratos

| Qué | Dónde |
|---|---|
| Pruebas API | `apps/api/tests/` (PostgreSQL real `cupid_test`); perfiles en `tests/profiles/` |
| Pruebas app | junto al código (`*.test.ts(x)`), utilidades en `src/test/utils.tsx` |
| Casos compartidos cliente/servidor | `contracts/validation-cases.json` |
| Migraciones | `apps/api/migrations/versions/` (esquema de perfiles previsto en ARCHITECTURE §8) |
| Contratos | `contracts/*.json` → `apps/mobile/src/contracts/*.generated.ts` (`make contracts`, `make contracts-check`) |
| Datos de demo | `apps/mobile/src/data/mock/catalog/`, `assets/demo-photos/` ([DEMO_CATALOG](DEMO_CATALOG.md)) |

## 6. Dependencias entre fases (lo que cada fase deja preparado)

| De | Para | Qué deja preparado |
|---|---|---|
| 2 / 2E | 3 | Contratos Python → TS, validación de fecha y edad, sandbox aislado |
| 3 | 4 | `require_ready_account` para las rutas `/me/*` reales; almacenamiento local por ámbito de cuenta (a migrar a la API); consentimiento `sensitive_profile_data`; política de eliminación a extender a perfiles y fotos |
| 3 | 6–8 | `account.id` estable como clave de Cupidos, evaluaciones y matches; `security_events` para señales antiabuso |
| 3 | 12–13 | Límites de frecuencia a mover a almacenamiento compartido; verificación de edad real; textos legales definitivos; exclusión del catálogo sintético del paquete de producción |
