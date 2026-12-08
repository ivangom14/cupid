# Contrato de trabajo — Fase 2 (perfiles, roles y preferencias)

Documento para el orquestador y los subagentes. El estado y los resultados viven en [../02-profiles-and-preferences.md](../02-profiles-and-preferences.md). Si algo de aquí cambia durante la implementación, se actualiza este archivo y se avisa en el informe.

## 1. Principios

- **Una sola fuente de verdad para contratos y vocabulario: Python** (`apps/api`). De ahí salen `contracts/openapi.json` y `contracts/profile-catalog.json`; la app **genera** sus tipos y su catálogo (`npm run contracts:generate`). Nunca se escriben a mano tipos duplicados.
- **Validaciones equivalentes en cliente y servidor**, comprobadas con los mismos casos: `contracts/validation-cases.json` lo ejecutan pytest y Jest.
- **Sin autenticación real** (Fase 3) **ni persistencia en PostgreSQL** (Fase 4). Las rutas `/api/v1/me/*` solo existen en `development`/`test` (sandbox de desarrollo con cabecera `X-Dev-User-Id` y almacén en memoria). En `staging`/`production` no se montan ni aparecen en OpenAPI.
- **La app sigue en modo demo** (`EXPO_PUBLIC_DATA_SOURCE=mock`): el perfil propio se guarda en AsyncStorage, aislado del catálogo sintético. Nunca se presenta como cuenta registrada: «Perfil de prueba · solo en este dispositivo».
- No se toca el diseño de Cupido ni de «Para ti», ni las 26 fotos ni las identidades del catálogo.

## 2. Vocabulario (catálogo con ids estables)

Ids en `snake_case`, globales y estables; las etiquetas (español) son datos, no claves. Etiquetas **sin marca de género gramatical** cuando sea posible.

### 2.1 Intereses (`InterestId`), por categoría (`InterestCategoryId`)
Todas las etiquetas de intereses del catálogo sintético existen tal cual (prueba de compatibilidad).

| Categoría | Etiqueta | Intereses (`id` · etiqueta) |
|---|---|---|
| `sport` | Deporte | `running` Running · `cycling` Ciclismo · `swimming` Natación · `padel` Pádel · `football` Fútbol · `yoga` Yoga · `skating` Patinaje · `climbing` Escalada · `gym` Gimnasio · `surfing` Surf (añadido en 2A) |
| `music` | Música | `live_music` Música en directo · `guitar` Guitarra · `dance` Baile · `flamenco` Flamenco · `singing` Cantar · `festivals` Festivales |
| `travel` | Viajes | `travel` Viajar · `getaways` Escapadas · `beach` Playa · `languages` Idiomas |
| `food` | Gastronomía | `market_cooking` Cocina de mercado · `specialty_coffee` Café de especialidad · `wine` Vino · `baking` Repostería · `tapas` Tapeo |
| `screen` | Cine y series | `indie_film` Cine independiente · `series` Series · `documentaries` Documentales · `classic_film` Cine clásico |
| `culture` | Cultura | `museums` Museos · `theatre` Teatro · `podcasts` Podcasts · `history` Historia · `city_walks` Paseos por la ciudad |
| `nature` | Naturaleza | `hiking` Senderismo · `mountains` Montaña · `gardening` Jardinería · `camping` Acampada · `beach_walks` Paseos por la playa (añadido en 2A) |
| `tech` | Tecnología | `video_games` Videojuegos · `programming` Programación · `science` Ciencia · `gadgets` Gadgets |
| `reading` | Lectura | `books` Libros · `poetry` Poesía · `comics` Cómics · `book_clubs` Clubs de lectura |
| `art` | Arte | `photography` Fotografía · `illustration` Ilustración · `ceramics` Cerámica · `painting` Pintura · `design` Diseño |
| `social` | Vida social | `board_games` Juegos de mesa · `volunteering` Voluntariado · `karaoke` Karaoke · `friends_plans` Planes con amigos |
| `animals` | Animales | `dogs` Perros · `cats` Gatos · `birdwatching` Observar aves · `animal_shelters` Protectoras de animales |

### 2.2 Estilo de vida (`LifestyleId`), por categoría (`LifestyleCategoryId`)
`exclusive: true` ⇒ como máximo uno de la categoría. Todas las etiquetas de estilo de vida del catálogo sintético existen tal cual.

| Categoría | Etiqueta | Exclusiva | Opciones |
|---|---|---|---|
| `schedule` | Horarios | sí | `early_bird` Madrugar · `night_owl` Trasnochar |
| `activity` | Actividad | no | `regular_exercise` Deporte habitual |
| `pets` | Mascotas | no | `has_dog` Con perro · `has_cat` Con gato |
| `food` | Comida | no | `home_cooking` Cocina en casa · `vegetarian` Cocina vegetariana |
| `work` | Trabajo | no | `remote_work` Teletrabajo |
| `mobility` | Movilidad | no | `car_free` Sin coche |
| `home` | Hogar | no | `houseplants` Plantas en casa |
| `pace` | Ritmo | sí | `quiet_life` Vida tranquila · `spontaneous` Planes de última hora |
| `habits` | Hábitos | no | `non_smoker` No fumo |

### 2.3 Rasgos de personalidad (`TraitId`), voluntarios, máx. 3
`curiosity` Curiosidad · `calm` Calma · `humor` Sentido del humor · `spontaneity` Espontaneidad · `organization` Organización · `empathy` Empatía · `adventure` Aventura · `creativity` Creatividad · `sociability` Sociabilidad · `introspection` Introspección.

### 2.4 Intención (`RelationshipIntent`) — reutiliza el vocabulario existente
`long_term` Relación estable · `long_term_open` Estable, sin prisa · `short_term_open` Algo casual, abierto a más · `open_to_options` Ver qué surge (**nuevo**) · `friends_first` Primero amistad · `figuring_out` Aún lo estoy descubriendo. Cada una con una descripción corta (`description`).

### 2.5 Género (`Gender`) — dato **privado y sensible**
`woman` Mujer · `man` Hombre · `nonbinary` Persona no binaria · `another` Otra identidad. No se muestra en el perfil público. Combinado con `preferences.genders` revela orientación (art. 9 RGPD): requiere consentimiento explícito antes de usuarios reales (Fase 3/13).

### 2.6 Preguntas (`PromptId`)
`sunday` Mi domingo perfecto es… · `date` Mi cita ideal sería… · `laugh` Algo que siempre me hace reír… · `talk` Podría pasar horas hablando de… · `win` La mejor forma de conquistarme es… · `know` Una cosa que deberías saber de mí… (mismos textos que el catálogo sintético).

### 2.7 Límites (`ProfileLimits`, configurables en un único sitio)
| Campo | Regla |
|---|---|
| `firstName` | recortado, 1–30 caracteres, empieza por letra; solo letras (Unicode), espacios, guion y apóstrofo |
| `birthDate` | fecha ISO válida, no futura; **edad declarada** 18–99 (`minAge 18`, `maxAge 99`) |
| `city` | recortado, 2–60 caracteres |
| `bio` | 0–300 caracteres |
| `occupation` | 0–50 caracteres |
| `interests` | 0–10, únicos, del catálogo (`interestsMax 10`, recomendado `interestsRecommended 3`) |
| `lifestyle` | 0–6, únicos, del catálogo, respetando categorías exclusivas |
| `traits` | 0–3, únicos |
| `prompts` | 0–3, `questionId` únicos, respuesta recortada 1–140 caracteres |
| `photos` | 0–6 (`photosMax 6`); `photosMinForSeeking 1`; MIME `image/jpeg`, `image/png`, `image/webp`, `image/heic`; `photoMaxBytes 10 485 760`; lado corto ≥ `photoMinDimension 320` px |
| `preferences.ageMin/ageMax` | 18 ≤ min ≤ max ≤ 99 |
| `preferences.maxDistanceKm` | 1–300 (`distanceOptionsKm`: 5, 10, 25, 50, 100, 200, 300) |
| `preferences.genders` | únicos; ≥ 1 para estar listo para buscar pareja |
| `preferences.intents` | únicos; vacío = cualquiera |

### 2.8 Códigos de error de validación (`ValidationCode`)
`required`, `too_short`, `too_long`, `invalid_format`, `invalid_date`, `future_date`, `underage`, `too_old`, `unknown_option`, `duplicate`, `too_many`, `exclusive_conflict`, `invalid_range`, `out_of_range`, `unsupported_type`, `file_too_large`, `too_small`. Cada error: `{ field, code }` con `field` en ruta camelCase (`basics.firstName`, `prompts[1].answer`, `preferences.ageMax`).

## 3. Modelo de dominio

```
MyProfile (vista del propietario; incluye datos privados)
├── id: uuid
├── roles: { cupid: bool, seeking: bool }                 ← independientes; al menos uno true
├── basics: { firstName?, birthDate? (date, PRIVADO), city?, gender? (PRIVADO, sensible) }
├── about: { bio, occupation?, interests: InterestId[], lifestyle: LifestyleId[], traits: TraitId[] }
├── intent?: RelationshipIntent
├── prompts: { questionId: PromptId, answer }[]
├── photos: PhotoMeta[]                                   ← orden = posición; principal = posición 0
├── preferences?: SearchPreferences (PRIVADO)
├── declaredAge?: int (derivada; nunca «verificada»)  ·  ageVerified: false (Fase 3)
├── completeness: ProfileCompleteness (derivada)
└── updatedAt, version

PhotoMeta { id, position, width, height, mimeType, byteSize, processingStatus: pending_upload|processing|ready|failed,
            moderationStatus: not_reviewed|approved|rejected, url?: string|null (Fase 4: URL firmada) }

SearchPreferences { genders: Gender[], ageMin, ageMax, maxDistanceKm, intents: RelationshipIntent[],
                    strict: { age: bool, distance: bool, intent: bool } }
  Restricciones obligatorias siempre: géneros mutuos, mayoría de edad, rol «Busco pareja» activo, perfil completo.
  Por defecto: strict.age = true, strict.distance = false, strict.intent = false.

ProfileCompleteness { cupidReady, seekingReady, missingRequired: RequirementId[], missingRecommended: RequirementId[], percent }
  RequirementId: first_name, birth_date, city, gender, photo, intent, preference_genders  (requeridos)
                 bio, interests, prompts, more_photos, lifestyle                           (recomendados)
  cupidReady   = first_name ∧ birth_date (edad declarada ≥ 18)
  seekingReady = cupidReady ∧ city ∧ gender ∧ ≥1 foto válida (no failed/rejected) ∧ intent ∧ preferences con ≥1 género
  recomendados: bio no vacía · ≥3 intereses · ≥1 pregunta · ≥2 fotos · ≥1 estilo de vida
  percent      = round(100 · cumplidos / (7 requeridos + 5 recomendados)); solo se muestra a quien busca pareja.
  missingRequired: solo los que faltan para los roles activos (solo Cupido ⇒ como mucho first_name, birth_date).

Elegibilidad futura como candidato (no se implementa el emparejamiento):
  candidate = roles.seeking ∧ completeness.seekingReady   (Fase 4 añade: cuenta activa, no pausada, no bloqueada)

PublicProfileView (lo que ven otras personas; NUNCA birthDate, gender, preferences ni ubicación precisa)
  { id, firstName, age, city, occupation?, bio, interests[], lifestyle[], traits[], intent?, prompts[], photos[] (id, position, width, height, url?) }
```

### Qué ve cada quien
| Dato | Propietario | Cupido que evalúa | Quien recibe la recomendación | Match (futuro) |
|---|---|---|---|---|
| Nombre de pila, edad, fotos, bio, intereses, estilo de vida, rasgos, preguntas | ✅ | ✅ | ✅ | ✅ |
| Ciudad | ✅ | ✅ | ✅ | ✅ |
| Profesión | ✅ | ✅ | ✅ | ✅ |
| Intención | ✅ | ✅ (como «chispa») | ✅ | ✅ |
| Distancia aproximada | — | ❌ (ambigua) | ✅ «A unos N km» | ✅ |
| Fecha de nacimiento exacta, género, preferencias, ubicación precisa, completitud | ✅ | ❌ | ❌ | ❌ |
| Apellidos | no se piden | ❌ | ❌ | ❌ |

## 4. API (FastAPI, `/api/v1`)

| Método y ruta | Cuerpo → respuesta | Disponibilidad |
|---|---|---|
| `GET /catalog/profile` | → `ProfileCatalog` (intereses por categoría, estilo de vida, rasgos, intenciones, géneros, preguntas, límites) | Siempre (no personal) |
| `GET /me/profile` | → `MyProfile` (404 problem si no existe) | Solo sandbox dev/test |
| `PATCH /me/profile` | `ProfileUpdate { basics?, about?, intent?, prompts? }` (cada sección presente se sustituye entera; crea el perfil si no existe) → `MyProfile` | Solo sandbox |
| `PUT /me/roles` | `RolesUpdate { cupid, seeking }` → `MyProfile` (422 si ambos false) | Solo sandbox |
| `PUT /me/preferences` | `SearchPreferences` → `MyProfile` | Solo sandbox |
| `GET /me/profile/completeness` | → `ProfileCompleteness` | Solo sandbox |
| `GET /me/profile/preview` | → `PublicProfileView` (422 `required` si faltan nombre o fecha) | Solo sandbox |
| `POST /me/photos` | `PhotoRegistration { mimeType, byteSize, width, height }` → `PhotoMeta` (201, `pending_upload`; la subida real es Fase 4) | Solo sandbox |
| `PUT /me/photos/order` | `PhotoOrder { photoIds }` (permutación exacta) → `MyProfile` | Solo sandbox |
| `DELETE /me/photos/{photoId}` | → 204 | Solo sandbox |

- Errores `application/problem+json`; los de validación de dominio son 422 con `errors: [{ field, code }]` (mismos códigos que §2.8).
- Sandbox: `Settings.dev_sandbox_enabled` (por defecto true solo en `development`/`test`; el validador lo prohíbe en `staging`/`production`). Identidad: cabecera `X-Dev-User-Id` (UUID); sin ella → 401 problem. Almacén en memoria por proceso, acotado (máx. 100 usuarios, se descarta el más antiguo). **No es autenticación**: Fase 3 sustituye la dependencia `current_user_id`.
- Sin datos personales en logs (no se registran cuerpos ni la cabecera).

## 5. Contratos generados

| Archivo | Lo genera | Comprobación |
|---|---|---|
| `contracts/openapi.json` | `uv run python -m cupid_api.contracts export` (app en modo sandbox) | pytest: igual al export actual |
| `contracts/profile-catalog.json` | idem | pytest: igual al export actual |
| `contracts/validation-cases.json` | a mano (casos compartidos) | pytest y Jest los ejecutan |
| `apps/mobile/src/contracts/api.generated.ts` | `npm run contracts:generate` (generador propio `scripts/generate-contracts.mjs`, sin dependencias: subconjunto de OpenAPI 3.1 que usa la API; falla ante cualquier construcción no soportada. `openapi-typescript` 7 exige TypeScript ^5 y el SDK 58 usa TS 6) | `npm run contracts:check` (CI y Jest) |
| `apps/mobile/src/contracts/catalog.generated.ts` | idem (catálogo `as const`) | idem |

`make contracts` regenera todo; `make check` incluye las comprobaciones.

## 6. App (Expo) — capas y contratos internos

### 6.1 Dominio (`src/domain/profile/`, puro, sin React)
- `types.ts`: alias de los tipos generados (`Gender`, `InterestId`, `LifestyleId`, `TraitId`, `PromptId`, `RelationshipIntent`, `SearchPreferences`, `ProfileCompleteness`, `ValidationCode`…) + tipos propios de la app:
  - `MyPhoto = { id, ref: {kind:'sample', key} | {kind:'device', uri} | {kind:'remote', url}, source: { uri } | number (resuelta por el repositorio, no se persiste), width, height, mimeType, byteSize: number|null, processingStatus, moderationStatus, focus?: {x,y} }`
  - `MyProfile = { basics, about, intent, prompts, photos: MyPhoto[], preferences, updatedAt }` (los roles viven en la sesión; la completitud se calcula).
  - `ProfileFormValues` (borrador editable; la fecha como `{ day, month, year }` en texto) y `ProfileDraft = { step: WizardStepId, values: ProfileFormValues, updatedAt }`.
- `catalog.ts`: catálogo generado + utilidades (`interestLabel`, `interestsByCategory`, `labelToInterestId`…).
- `age.ts`: `declaredAge(birthDate, today)`, `parseBirthDate(parts)`.
- `validation.ts`: validadores por sección que devuelven `{ field, code }[]` (mismos casos que el servidor).
- `completeness.ts`: `computeCompleteness(profile, roles, today)`.
- `publicView.ts`: `toPublicProfile(profile, today)` → `PublicProfile` existente (reutiliza `ProfileDetailSheet`); `isSynthetic: false`, retratos ilustrados neutros como respaldo, sin fecha ni género ni preferencias.
- `defaults.ts`: `defaultPreferences(declaredAge)`, `emptyFormValues()`.
- `PublicProfile.isSynthetic` pasa a `boolean` (el perfil propio no es sintético).

### 6.2 Datos (`src/data/`)
```ts
interface MyProfileRepository {
  getCatalog(): Promise<ProfileCatalog>;
  getMyProfile(): Promise<MyProfile | null>;          // null = aún no creado
  saveProfile(input: MyProfileInput): Promise<MyProfile>;  // valida; lanza ProfileValidationError({field,code}[])
  updatePreferences(p: SearchPreferences): Promise<MyProfile>;
  getDraft(): Promise<ProfileDraft | null>;
  saveDraft(d: ProfileDraft): Promise<void>;
  discardDraft(): Promise<void>;
  listSamplePhotos(): Promise<MyPhoto[]>;              // fotos ficticias de prueba (mock); api ⇒ []
}
Repositories.me: MyProfileRepository
```
- Mock: AsyncStorage `cupii.demo.my-profile.v1` y `cupii.demo.profile-draft.v1`; persiste `ref`, nunca `source`; `demo.reset()` borra ambas. Valida con el dominio. Las fotos de prueba reutilizan `DEMO_PHOTOS` (solo lectura) y se etiquetan «Foto de prueba (ficticia)».
- Roles: siguen en `SessionProvider` (`cupii.roles.v1`); la API ya tiene `PUT /me/roles` para la Fase 4.

### 6.3 Pantallas y rutas
- `src/app/profile/setup.tsx` → asistente; `src/app/profile/edit/[section].tsx` → edición por secciones (`basics`, `photos`, `about`, `intent`, `preferences`, `prompts`); `src/app/profile/preview.tsx` → vista previa. Las rutas son finas: importan de `features/`.
- Primer uso: Bienvenida (modo) → asistente (paso 1 obligatorio; resto según roles) → tutorial (si Cupido) → pestañas. `index.tsx` redirige al asistente si hay roles pero no hay perfil con `cupidReady`.
- Pasos: 1 Básico (nombre, fecha → «N años (declarada)», ciudad, género, modos) · 2 Fotos · 3 Sobre ti (bio, profesión, intereses por categoría, estilo de vida, rasgos) · 4 Qué buscas · 5 Preferencias (privadas) · 6 Preguntas · 7 Vista previa. Solo Cupido ⇒ paso 1 y fin. Volver atrás nunca pierde datos; cada cambio de paso guarda el borrador.
- `PhotoManager` (`src/features/profile-photos/`), controlado: `<PhotoManager photos max onChange testID />`; añadir (fotos de prueba o del dispositivo), principal, mover antes/después, sustituir, eliminar, previsualizar. Validación de formato, tamaño y dimensiones. Adaptador `pickDevicePhoto()` con `expo-image-picker` (sin subir nada; sin EXIF).
- Perfil (pestaña): cabecera con mi foto principal (o CTA «Crea tu perfil»), completitud (solo si busca pareja), «Ver como me ven», secciones editables, Mi actividad como Cupido, Mis conexiones, Mis modos (activar «Busco pareja» con perfil incompleto ⇒ aviso con CTA para completarlo), Configuración (reiniciar demo borra también perfil y borrador).

## 7. Reparto de archivos (exclusivo)

| Subagente | Archivos |
|---|---|
| **A — dominio y contratos** | `apps/api/**`, `contracts/**`, `apps/mobile/src/contracts/**`, `apps/mobile/scripts/generate-contracts.mjs`, `apps/mobile/src/domain/**`, `apps/mobile/src/data/repositories.ts`, `apps/mobile/src/data/mock/myProfileRepository*.ts`, `apps/mobile/src/data/mock/mockRepositories.ts` (solo para conectar `me`), `apps/mobile/src/data/mock/index.ts` |
| **B — creación y edición** | `apps/mobile/src/features/profile-editor/**`, `apps/mobile/src/app/profile/**`, `apps/mobile/src/app/index.tsx`, `apps/mobile/src/features/onboarding/WelcomeScreen*.tsx`, `apps/mobile/src/components/form/**` (+ exportación en `components/index.ts`) |
| **C — fotos, configuración y UX** | `apps/mobile/src/features/profile-photos/**`, `apps/mobile/src/features/profile/**`, `apps/mobile/app.config.ts` (permisos de fotos) |
| **D — pruebas, seguridad y regresiones** | pruebas nuevas transversales, `.github/**`, revisión; no modifica código de producción sin acuerdo del orquestador |
| **Orquestador** | `package.json`/lockfiles (dependencias), `Makefile`, `docs/**`, `README.md`, `CLAUDE.md`, integración |

## 8. Decisiones de la implementación 2A (donde el contrato no decidía)
- Entrada y salida separadas: los esquemas `*Input` aceptan `str`/`list[str]` para que las reglas devuelvan códigos del dominio; los de salida usan enums tipados. Un tipo JSON incorrecto da el 422 genérico de FastAPI.
- `basics`: si la sección está presente, `firstName` y `birthDate` son obligatorios; ciudad y género, opcionales.
- Códigos: roles ambos false → `roles`/`required`; `ageMin > ageMax` → `preferences.ageMin`/`invalid_range`; lado corto < 320 → `photo.width|height`/`too_small`; 7.ª foto → `photos`/`too_many`; orden no permutación → `photoIds[i]` `unknown_option`/`duplicate` o `photoIds`/`required`.
- `PUT /roles`, `PUT /preferences` y `POST /photos` crean el perfil si no existe (roles por defecto: Cupido).
- Completitud: `percent = floor((200·n + 12) / 24)` (redondeo idéntico en Python y TS); `missingRecommended` siempre completo.
- Almacén mock versionado (`{ v: 1, … }`); lo corrupto se descarta; el borrador se sanea campo a campo.
