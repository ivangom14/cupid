# Fase 2 — Perfiles, roles y preferencias

**Estado:** ✅ Implementada · 🧪 Probada automáticamente (Jest, pytest, Playwright en Chromium emulado) · ☁️ subida a `claude/cupii-fase-1-dev-n21oq8` (commit `6dc5f31`, autorizado tras la revisión técnica final; CI ✅ API, Mobile y Docker) · 👤 pendiente de validación del propietario en iPhone. Iniciada y cerrada el 2026-12-08. Contrato: [contracts/02-contract.md](contracts/02-contract.md).

> **Continuación (2026-12-08):** la [Fase 2E](02E-ux-refinement.md) refina esta fase tras la validación en Safari. **Las intenciones sentimentales y las preferencias «imprescindibles» (`strict`) descritas en este documento se eliminaron en la 2E** ([ADR 0011](../decisions/0011-sin-intenciones-y-preferencias-como-limites.md)); el asistente pasó de 7 a 6 pasos y los recuentos de pruebas de aquí son históricos. Este documento se conserva como histórico y no se reescribe.

| Bloque | Estado |
|---|---|
| 2A — Modelo de dominio y contratos | ✅ 🧪 (2026-12-08) |
| 2B — Creación y edición de perfiles | ✅ 🧪 |
| 2C — Fotografías y preferencias | ✅ 🧪 |
| 2D — Integración, pruebas y documentación | ✅ 🧪 |
| Revisión técnica final (D-3, fotos en web, generador) | ✅ 🧪 ☁️ |

## Estado inicial verificado (2026-12-08)
- Rama `claude/cupii-fase-1-dev-n21oq8`, árbol limpio, al día con `origin`; último commit `83200a5`. CI en verde en `8d0d2c2`, `150c9a5`, `be0f1a0` y `83200a5`.
- `jest`: **174/174** (22 suites). `make check-api`: **26/26** (PostgreSQL 16 en Docker).

## Objetivo
Experiencia completa de creación, edición y configuración del perfil (roles, fotos, preferencias) probable en iPhone antes de la autenticación real, y estructura de datos preparada para el futuro emparejamiento. El modo demo sigue operativo.

## Alcance
Ver contrato §1–§6. **Fuera de alcance:** autenticación, verificación de edad o identidad, persistencia en PostgreSQL, almacenamiento remoto de fotos, emparejamiento, evaluaciones reales, matches, chat, ranking, niveles, recompensas, notificaciones, monetización.

## Dependencias
Fases 1, 1B y 1C (componentes de foto y perfil, catálogo sintético, sesión local, repositorios intercambiables).

## Bloque 2A — Modelo de dominio y contratos ✅ 🧪
**Subagente A (Sonnet).** Decisiones: [ADR 0008](../decisions/0008-contratos-openapi-y-tipos-generados.md), [ADR 0009](../decisions/0009-modelo-de-perfil-privacidad-y-sandbox.md); detalle en el contrato §8.
- **Backend** `apps/api/src/cupid_api/modules/profiles/{domain,application,infrastructure,presentation}` + `contracts.py`; `core/config.py` (`dev_sandbox_enabled`), `api/v1/router.py` (`build_api_router`), `main.py`.
- **Contratos** `contracts/openapi.json`, `profile-catalog.json`, `validation-cases.json` (94 casos compartidos).
- **App** `scripts/generate-contracts.mjs`, `src/contracts/*`, `src/domain/profile/*`, `Repositories.me` y `src/data/mock/myProfileRepository.ts`. `PublicProfile.isSynthetic` pasa a `boolean`; nueva intención `open_to_options` («Ver qué surge»).
- **Catálogo:** 60 intereses en 12 categorías (incluye `surfing` y `beach_walks`, detectados por la prueba de compatibilidad con el catálogo sintético), 13 opciones de estilo de vida en 9 categorías, 10 rasgos, 6 intenciones, 4 géneros, 6 preguntas.
- **Resultados reales (verificados por el orquestador):** `make check-api` → Ruff, mypy (45 archivos) y pytest **157/157**; `make contracts-check` → al día; app: `tsc`, ESLint, Prettier y Jest **301/301** (27 suites).

## Bloque 2B — Creación y edición ✅ 🧪
**Subagente B (Sonnet).**
- Asistente `/profile/setup` (`features/profile-editor/ProfileSetupWizard.tsx`, `steps/*`): 1 Básico (nombre de pila, fecha → «N años (edad declarada)», ciudad, género privado, modos) · 2 Fotos · 3 Sobre ti (bio, profesión, intereses por categoría plegable, estilo de vida con exclusivas, rasgos) · 4 Qué buscas · 5 Preferencias (privadas, «imprescindible» por criterio) · 6 Preguntas · 7 Vista previa. Solo Cupido ⇒ solo el paso 1.
- Borrador: se guarda en cada cambio de paso y **autoguardado a los 600 ms** de cada cambio (añadido en integración); se recupera en el último paso; volver atrás no pierde datos; «Guardar y seguir luego».
- Edición por secciones `/profile/edit/[section]` con Cancelar (confirmación si hay cambios) y Guardar; vista previa `/profile/preview` con `ProfileDetailSheet` + `toPublicProfile`.
- Primer uso: Bienvenida → asistente → tutorial (si Cupido) → pestañas; `index.tsx` redirige al asistente si hay roles sin perfil `cupidReady`.
- Componentes `src/components/form/`: `TextField`, `DateOfBirthField`, `ChoiceChips`, `NumberStepper`, `StepProgress`, `FormSection`, `FieldErrorText`; `messages.ts` traduce todos los `ValidationCode`.

## Bloque 2C — Fotografías, configuración y UX ✅ 🧪
**Subagente C (Sonnet).**
- `features/profile-photos/`: `PhotoManager` (rejilla de 6, principal, ver, hacer principal, mover antes/después, sustituir, eliminar con confirmación; todo con botones accesibles, sin arrastrar), `photoOps.ts` (operaciones puras), `photoSources.ts` (`expo-image-picker` con `exif: false`, normalización de MIME, validación con el dominio), fotos de prueba ficticias del catálogo etiquetadas.
- Pestaña Perfil: cabecera propia (foto principal, «Nombre, edad», «Perfil de prueba») o CTA «Crea tu perfil» / «Continuar mi perfil»; completitud con enlaces a lo que falta (solo si busca pareja); filas editables por sección; Mi actividad, Mis conexiones, Mis modos (aviso al activar Busco pareja con perfil incompleto) y Configuración (reiniciar borra perfil y borrador; nota de privacidad).
- `app.config.ts`: plugin `expo-image-picker` (permiso de fotos en español, sin cámara ni micrófono).

## Bloque 2D — Integración, pruebas y documentación ✅ 🧪
**Subagente D (Sonnet)** + orquestador. Pruebas añadidas: `apps/api/tests/profiles/test_privacy_security.py`, `apps/mobile/src/data/mock/phase2Security.test.ts`.

**Hallazgos y resolución**
| Id | Gravedad | Hallazgo | Estado |
|---|---|---|---|
| D-2 | Alta (web) | `structuredClone` fallaba con el `source` de las fotos de prueba en web (`require` devuelve un objeto con métodos): no se podía guardar el perfil con fotos en Safari | ✅ Corregido (`clone` conserva `source` por referencia) + 2 pruebas de regresión; Playwright sin parche 69/69 |
| D-1 | Baja (sandbox) | Listas sin tope: un 422 con 200 000 ids ocupaba 11,9 MB | ✅ Topes anti-abuso en los esquemas de entrada (texto 2000, id 64, listas 50), muy por encima de los límites de negocio |
| D-4 | Baja (UX) | Con el 100 % seguía diciendo «Completa tu perfil» | ✅ «Tu perfil está completo» |
| D-6 | Info | La vista previa usaba el id `me` (igual que el resumen de demo) | ✅ `my-profile-preview` |
| D-3 | Media (seguridad) | `APP_ENV` por defecto es `development`: un despliegue sin `APP_ENV` montaría el sandbox | ✅ Corregido en la revisión final: sandbox desactivado por defecto y doble activación explícita ([ADR 0010](../decisions/0010-sandbox-con-doble-activacion-explicita.md)) |
| D-5 | Baja | Si el selector no informa del tamaño, el límite de 10 MB no se comprueba en el cliente; las URI `blob:` de fotos del dispositivo en web no sobreviven a recargar | Documentado (Fase 4 valida en servidor); en web se añade un aviso en el gestor de fotos (revisión final) |

## Revisión técnica final
Solicitada por el propietario antes de su validación en el iPhone (2026-12-08). Sin rediseños ni funcionalidades nuevas.

**1. Seguridad de las rutas de desarrollo (D-3) ✅** — [ADR 0010](../decisions/0010-sandbox-con-doble-activacion-explicita.md).
- `core/config.py`: `dev_sandbox_enabled = False` por defecto; validador estricto del indicador (solo `true`/`false`/vacío; `1`, `yes`, `on`, `ture`… detienen el arranque); validador de modelo: con el sandbox activo exige `APP_ENV` **explícito** en `development`/`test` y rechaza `staging`/`production`.
- `main.py`: aviso en el log (`cupid_api.sandbox`) cuando el sandbox está activo.
- `Makefile`: nuevo `make api-sandbox` (`APP_ENV=development DEV_SANDBOX_ENABLED=true`); `make api-dev` y `docker compose` arrancan sin sandbox. `apps/api/.env.example`: `DEV_SANDBOX_ENABLED=false` comentado.
- Pruebas: `conftest.py` activa el sandbox explícitamente; `tests/profiles/test_sandbox_gating.py` reescrito (32 pruebas).
- Humo manual con `curl`: `make api-dev` → catálogo 200, `/me` 404 (con y sin cabecera); `make api-sandbox` → `/me` sin cabecera 401, con cabecera 404 «perfil no creado», aviso en el log.

**2. Persistencia de fotos del dispositivo en web — limitación documentada ✅**
- Causa: en web `expo-image-picker` devuelve URI `blob:` (verificado en `ExponentImagePicker.web.js`), válidas solo mientras vive la página.
- Alternativas descartadas: *data URL* en AsyncStorage/localStorage (hasta 6 fotos × 2 copias —perfil y borrador— superan con facilidad la cuota de ~5 MB y fallan en silencio); adaptador IndexedDB (almacenamiento solo web que la Fase 4 tiraría: deuda). Ambas duplicarían en el cliente lo que la Fase 4 resuelve con subida al servidor.
- Hecho: aviso honesto solo en web en `PhotoManager` («En la versión web, las fotos de tu dispositivo se pierden al recargar la página. Las fotos de prueba sí se conservan.») + prueba. Tras recargar, la foto muestra el retrato ilustrado (comportamiento previo, sin errores). Sin dependencias nuevas.
- Nativo: la URI de caché podría purgarla el sistema; la copia a almacenamiento propio (`expo-file-system`) o la subida son de la Fase 4.

**3. Generador de contratos TS — revisado, sin cambios de implementación ✅** — anexo de [ADR 0008](../decisions/0008-contratos-openapi-y-tipos-generados.md).
- Reproducible (dos regeneraciones con el mismo SHA-256; exportador Python con `sort_keys`), falla explícitamente ante construcciones no soportadas, la CI comprueba ambos lados (`contracts check` + `contracts:check`) y no hay divergencia silenciosa (tipos generados + 94 casos compartidos + `satisfies`).
- Hueco encontrado: la rama de fallo de `--check` (de la que depende la CI) no tenía prueba. Añadidas 3 pruebas en `src/contracts/contracts.test.ts` (4 → 7): rechazos de `allOf`/formato desconocido/`required` no declarado, determinismo y `--check` con archivo ausente o editado a mano en un árbol temporal.
- Documentados los motivos de la elección y los criterios de sustitución.

**4. Validación final (resultados reales, 2026-12-08, entorno cloud)**
| Comprobación | Resultado |
|---|---|
| `make check` completo (salida 0) | ✅ API Ruff + mypy (46 archivos) + pytest **189/189**; contratos al día (Python y TS); app ESLint, Prettier, tsc, Jest **397/397** en 36 suites |
| `expo-doctor` | ✅ 20/20 |
| Export web | ✅ |
| Playwright, Chromium emulado, 320×568 · 375×667 · 390×844 · 430×932 (export web servido en local) | ✅ **69/69** en cada tamaño, 0 errores de consola, 0 peticiones externas |
| Aviso de fotos en web | ✅ visible en el paso 2 a 320×568 con el pie visible |
| CI de GitHub sobre `6dc5f31` | ✅ API (ruff, mypy, pytest) · ✅ Mobile (lint, typecheck, jest, web export) · ✅ Docker |

**No probado** (requiere el iPhone del propietario): lo mismo que en la tabla anterior.

## Cambios en contratos de API
Nuevos: `GET /api/v1/catalog/profile` (siempre) y, solo en el sandbox de desarrollo, `GET|PATCH /me/profile`, `PUT /me/roles`, `PUT /me/preferences`, `GET /me/profile/completeness`, `GET /me/profile/preview`, `POST /me/photos`, `PUT /me/photos/order`, `DELETE /me/photos/{id}`. Errores 422 con `errors: [{ field, code }]`. Detalle: contrato §4 y `contracts/openapi.json`.

## Cambios en el modelo de datos
- Sin migraciones (PostgreSQL es de la Fase 4): esquema previsto en [ARCHITECTURE §8](../ARCHITECTURE.md).
- App: `PublicProfile.isSynthetic: boolean`; `RelationshipIntent` + `open_to_options`; nuevas claves `cupii.demo.my-profile.v1` y `cupii.demo.profile-draft.v1`.

## Dependencias nuevas
| Dependencia | Versión | Motivo |
|---|---|---|
| `expo-image-picker` | ~58.0.10 (`npx expo install`) | Elegir fotos de prueba del dispositivo; módulo oficial de Expo incluido en Expo Go; sin EXIF; no sube nada |

Descartada: `openapi-typescript` (peer `typescript ^5` incompatible con TS 6 del SDK 58) → generador propio sin dependencias (ADR 0008). Sin dependencias Python nuevas.

## Pruebas ejecutadas y resultados reales (2026-12-08, entorno cloud)
| Comprobación | Resultado |
|---|---|
| `make check-api` (Ruff, mypy estricto, pytest con PostgreSQL 16 real) | ✅ **167/167** (antes 26) |
| `make contracts-check` | ✅ al día |
| App: `tsc`, ESLint `--max-warnings 0`, Prettier | ✅ |
| App: Jest | ✅ **393/393** en 36 suites (antes 174/22) |
| `expo-doctor` | ✅ 20/20 |
| Export web | ✅ 14,3 MB (antes 14,0 MB) |
| Casos compartidos `validation-cases.json` | ✅ 94 casos idénticos en pytest y Jest |
| **Playwright, Chromium emulado** (UA de iPhone, táctil) en 320×568, 375×667, 390×844 y 430×932 | ✅ **69/69** comprobaciones en cada tamaño, sin parches: alta completa con fotos, error de edad, borrador tras recargar, edición con cancelar/guardar, solo Cupido, activar Busco pareja, regresión de Cupido y Para ti, rutas `/profile*`; 0 errores de consola, 0 peticiones externas, sin scroll horizontal, botones del pie visibles, fotos sin deformar |

**No probado (requiere el iPhone del propietario):** Safari/WebKit real, Expo Go, selector de fotos real del dispositivo (iOS), teclado numérico y autocompletado de iOS, VoiceOver, texto grande.

## Instrucciones de validación
Batería P1–P20 del README (iPhone por Tailscale). API: `make api-sandbox` y Swagger en `/docs` con la cabecera `X-Dev-User-Id` (con `make api-dev` las rutas `/me` no existen).

## Limitaciones
- Todo es local y de demo: el perfil vive en este dispositivo; no hay cuenta, ni autenticación, ni sincronización.
- La API `/me` es un sandbox en memoria: se pierde al reiniciar; la app aún no la llama (`EXPO_PUBLIC_DATA_SOURCE=api` sigue sin implementar).
- Fotos del dispositivo: en web su `blob:` no sobrevive a recargar (aviso en el gestor; se muestra el respaldo ilustrado); en nativo la URI de caché podría limpiarla el sistema. Se resuelve con la subida de la Fase 4.
- La edad es declarada; no hay verificación.
- Las capturas de pantalla se tomaron antes del ajuste final de un texto de completitud («Ya puedes aparecer en propuestas de la comunidad»).

## Deuda técnica
- Validación escrita en Python y TS (mismos casos; vocabulario y límites únicos).
- Roles en `SessionProvider` y no en el repositorio (`PUT /me/roles` listo para la Fase 4).
- Generador de tipos propio: criterios de sustitución en el anexo de ADR 0008.
- `ProfileRepository.getMe()` (resumen sintético «Ana») ya no se usa en la cabecera; retirar cuando no haga falta.
- D-5 (tamaño no informado por el selector).

## Tareas pendientes
- Validación del propietario (P1–P20). Commit y push: hechos tras la revisión final (autorizados). No empezar la Fase 3 sin aprobación expresa.

## Impacto sobre fases posteriores
- **Fase 3:** sustituir `current_user_id` (cabecera de sandbox) por autenticación real; verificación de edad (18+) sobre `birthDate` declarada; consentimiento explícito para género y preferencias; retirar el sandbox o limitarlo a pruebas.
- **Fase 4:** implementar `ProfileStore` en PostgreSQL (ARCHITECTURE §8), repositorio `api` de `me`, roles en servidor, subida de fotos (URL firmada, EXIF, redimensionado, `processingStatus`), exportación/eliminación de datos.
- **Fase 5:** elegibilidad = `seeking ∧ seekingReady` + restricciones obligatorias (géneros mutuos, edad, rol) en SQL con índices; preferencias flexibles (`strict`) para la puntuación; intereses, estilo de vida e intención por ids estables.
- **Fase 12:** moderación de fotos (`moderationStatus`).
