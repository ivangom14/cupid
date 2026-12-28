# S1 — Perfil simplificado y frases de Cupido

Estado: ✅ 🧪 implementada en el árbol de trabajo (sin commit), **pendiente de tu validación** · Fechas: 2026-12-27 → 2026-12-28 · Commits: ninguno (no autorizado)
Contrato y reparto: [contracts/S1-contract.md](contracts/S1-contract.md) · ADR [0029](../decisions/0029-perfil-simplificado-sin-preguntas.md) (perfil) y [0030](../decisions/0030-frases-de-cupido-generadas-por-llm.md) (frases LLM).

## Objetivo

1. Perfil mucho más ligero: información básica, fotos, «Sobre ti» (bio, a qué te dedicas, 10 intereses planos con máximo 5) y preferencias; eliminar por completo las preguntas, el estilo de vida y los rasgos en todas las capas.
2. Sustituir «Chispas en común» de la tarjeta de Cupido por una frase graciosa generada por un LLM desde el backend, una sola vez por pareja y con respaldo local.

Fuera de alcance: activar llamadas reales al proveedor, nuevas fases, cambios en Cupido (binario, sin deshacer), en preferencias o en la elegibilidad.

## Auditoría previa (2026-12-27)

- Rama `claude/cupii-fase-1-dev-n21oq8`, último commit `368bea6` (R2). Fases 10–13 y R2 pendientes de validación del propietario.
- El código coincidía con la documentación: «Sobre ti» = bio + profesión + 60 intereses/12 categorías (máx. 10) + 13 opciones de estilo de vida (9 grupos) + 10 rasgos (máx. 3); 6 preguntas (máx. 3). Afinidad `aff-1` con intereses, estilo, rasgos y proximidad; ciclos `cyc-1` con huella de preguntas; moderación con campos `answer:<id>`; chispas calculadas en servidor y cliente.
- **No existía integración LLM**; el patrón reutilizable era el puerto de push (Fase 12).
- La BD de desarrollo de este contenedor estaba en la migración `0002` (sin perfiles): no había datos reales que transformar aquí. Las migraciones solo se ejecutaron contra BD de prueba.

## Funcionalidades implementadas

**Perfil** — modelo nuevo (ADR 0029):

| Sección | Campos | Cambio |
|---|---|---|
| Información básica | nombre, ciudad, género (fecha de la cuenta) | ninguno |
| Fotos | hasta 6, orden, principal, encuadre, validaciones | ninguno |
| Sobre ti | `bio` (≤ 300, contador), `occupation` (≤ 50, contador), `interests` (10 planos, máx. 5) | se eliminan estilo de vida, rasgos y categorías |
| Preferencias | géneros/`anyGender`, edad, distancia | ninguno funcional |
| Preguntas | — | **eliminadas** (tabla, API, paso del asistente, requisitos, moderación, datos de prueba) |

Catálogo `interests-2`: Deporte (`sport`), Música (`music`), Viajar (`travel`), Gastronomía (`food`), Cine y series (`film_series`), Naturaleza (`nature`), Tecnología (`technology`), Arte y cultura (`art_culture`), Lectura (`reading`), Planes y ocio (`plans`). Única fuente: `profiles/domain/catalog.py` → `contracts/profile-catalog.json` → `catalog.generated.ts`.

Asistente: básicos → fotos → sobre ti → preferencias → vista previa (5 pasos; antes 6). Intereses en una rejilla de 2 columnas con icono propio, marca de selección y contador «N/5»; con 5 elegidos el resto queda deshabilitado (`aria-disabled`) con el aviso «Ya tienes 5. Quita alguno para elegir otro.»; con menos de 3 una sugerencia que no bloquea.

**Motor**: afinidad `aff-2` = intereses 0,60 + proximidad 0,40 (solo prioriza, nunca filtra); compatibilidad recíproca y estricta sin cambios. Ciclos `cyc-2` (sin preguntas). Chispas solo en «Para ti» y conexiones (≤ 3 intereses comunes + «Viven cerca»).

**Frases de Cupido** (ADR 0030): puerto `core/llm` (`disabled` | `fake` | `anthropic`), tabla `matchmaking_pair_quips` (una fila por pareja canónica), reclamo atómico con `claim_token`, regeneración solo si cambian bio/ocupación/intereses, respaldo local determinista (32 frases originales), `GET /api/v1/cupid/assignments/{id}/quip` y `CupidAssignment.quip`. En la app: burbuja lila con borde de tinta y pie «Una ocurrencia para animar la cita · decides tú», esqueleto mientras carga, un reintento si llega `retryAfterSeconds`, precarga de la siguiente tarjeta y frase local genérica ante error; las acciones «¡Flechazo!» / «No encajan» no cambian. Demo: 17 frases escritas a mano (`data/mock/catalog/quips.ts`), sin red. `make quips-stats` da recuentos agregados.

## Módulos y archivos relevantes

- API: `modules/profiles/**`, `modules/matchmaking/{domain/{affinity,sparks,config,model,quips,quip_fallbacks}.py,application/{quips,sync}.py,infrastructure/{models,search,quip_models}.py,presentation/**,cli.py}`, `modules/{evaluations,connections,moderation}/**` (ajustes), `core/llm/**`, `core/config.py`, `devtools/**`, migraciones `0014_simplified_profile`, `0015_pair_quips`, `migrations/env.py`.
- App: `domain/profile/**`, `features/profile-editor/**` (nuevo `steps/InterestPicker.tsx`; borrado `steps/PromptsStep.tsx`), `features/cupid/{PairCard.tsx,hooks.ts,…}`, `data/api/**`, `data/mock/**` (nuevo `catalog/quips.ts`), `components/{ProfileCard,ProfileDetailSheet}.tsx`, tests.
- Contratos regenerados: `contracts/openapi.json`, `contracts/profile-catalog.json`, `contracts/validation-cases.json` (109 → 94 casos), tipos TS generados.

## Cambios en contratos de API

- `PUT/PATCH /me/profile` y borrador: `about = {bio, occupation, interests}`; `lifestyle`, `traits`, `prompts` ⇒ 422 (campos desconocidos). Sexto interés ⇒ 422 `too_many`.
- Catálogo: `{interests, genders, limits}` (fuera `interestCategories`, `lifestyleCategories`, `traits`, `prompts`; límites sin `lifestyleMax/traitsMax/promptsMax/promptAnswerMax`; `interestsMax = 5`). Requisito nuevo `occupation`; fuera `prompts`, `lifestyle` y `exclusive_conflict`.
- Cupido: `CupidAssignment` sin `sparks`, con `quip: PairQuip | null`; `PairMember` sin `lifestyle/traits/prompts`; nueva ruta `GET /cupid/assignments/{id}/quip`.
- Conexiones: persona sin `lifestyle/traits/prompts`; `ConnectionSpark.kind ∈ {interest, nearby}`.

## Cambios en el modelo de datos

- `0014`: −`profile_prompts`, −`profile_lifestyle`, −`profile_traits`, −`matchmaking_candidates.lifestyle/traits`; `profile_interests.position` 0..4; borradores y huellas de ciclos reescritos; avisos abiertos `answer:*` borrados. Evidencias y auditoría de moderación intactas. Pérdida irreversible documentada en la propia migración.
- `0015`: +`matchmaking_pair_quips` (PK `pair_id` → `matchmaking_pairs` en cascada; `text ≤ 280`; huella, versión, proveedor, modelo, estado, intentos, `claim_token`, arriendo, próximo intento, último error, generaciones, llamadas del día, fechas).

## Dependencias nuevas

- `anthropic>=2.25.0` (API, `uv.lock`): SDK oficial del proveedor, solo dentro de `core/llm/anthropic_adapter.py`; arrastra `httpx2` y dependencias propias. Justificación: reintentos, errores tipados y forma de la API mantenidos por el proveedor en vez de reimplementarlos con `httpx`. Sin dependencias nuevas en la app.

## Variables de entorno

`LLM_ENABLED=false` · `LLM_PROVIDER=disabled|anthropic` (`fake` solo en `test`) · `LLM_MODEL` · `LLM_API_KEY` · `LLM_TIMEOUT_SECONDS=8` (1–20) · `LLM_MAX_OUTPUT_TOKENS=1024` (64–4096) · `LLM_TEMPERATURE` (vacía; los modelos actuales de Claude la rechazan) · `LLM_EFFORT=low` · `LLM_DAILY_GENERATION_CAP=2000` · `QUIP_ENDPOINT_RATE_PER_MINUTE=30`. Documentadas en `apps/api/.env.example`; la clave nunca va al cliente ni a Git.

## Pruebas ejecutadas y resultados reales

Línea base limpia (worktree en `HEAD` `368bea6`, BD propia): móvil **110 suites / 1293 pruebas OK**, `tsc` OK; API **2450 pruebas OK** (57 min).

| Comprobación | Resultado (2026-12-28) | Tipo |
|---|---|---|
| API `ruff check` + `ruff format --check` (678 archivos) | OK | automatizado |
| API `mypy src tests` (660 archivos) | OK | automatizado |
| API `pytest` completo (PostgreSQL real) | **2534 OK, 0 fallos** (57 min; base 2450) | automatizado |
| `make contracts-check` | Contratos al día | automatizado |
| Migración `0014` con datos heredados sembrados + `downgrade` (`test_migration_0014.py`) y ausencia de deriva modelos ↔ migraciones | OK (incluidas en la suite) | automatizado |
| Pruebas nuevas de frases + `core/llm` (proveedor simulado, sin red) | 93 OK | automatizado |
| App `tsc`, `eslint` (0 avisos), Prettier | OK | automatizado |
| App Jest | **111 suites / 1283 pruebas OK** (menos pruebas que la base porque se retiraron las de funciones eliminadas; se añadieron las nuevas) | automatizado |
| `expo export --platform web` | OK (compila) | automatizado |
| Vista de la demo a 320×568 y 390×844 | revisada por el subagente B en Chromium headless | emulado |
| E2E `infra/e2e` y `infra/load` | **no ejecutados** (actualizados y analizados sintácticamente) | — |
| Dispositivo físico / lector de pantalla / API real con proveedor | **no probado** | — |

Ninguna prueba ha hecho llamadas reales a un LLM.

## Instrucciones de validación

1. `make backup` si tu BD de desarrollo tiene datos; después `make migrate` (aplica `0014` y `0015`; la `0014` borra preguntas, estilo de vida y rasgos para siempre).
2. `make api` + `make app`: completa el asistente (5 pasos), elige 5 intereses y comprueba que no deja un sexto; edita y verifica que se conservan.
3. Como Cupido (`make evaluations-scenario`): la tarjeta muestra la frase de respaldo (proveedor desactivado); votar funciona igual.
4. `make quips-stats`: recuentos sin textos.
5. Solo si autorizas el gasto: `LLM_ENABLED=true LLM_PROVIDER=anthropic LLM_MODEL=… LLM_API_KEY=…` en `apps/api/.env` y reiniciar la API.

## Limitaciones · Deuda técnica · Pendiente

- Activar el proveedor exige tu autorización, revisión jurídica (la bio se envía a un tercero) y actualizar la política de privacidad.
- Mapa de ids antiguos duplicado entre la migración `0014` y el cliente (`migrateInterestIds`, para borradores locales antiguos).
- Un caso de moderación abierto sobre `answer:*` ya no puede «retirar el campo»; ciclos marcados solo por `prompts` pueden abrir un ciclo nuevo.
- Lenguaje neutro garantizado solo por el prompt; la lista de vetos es una red mínima. Una clave o modelo erróneos agotan los 3 intentos de las parejas afectadas.
- A 320 px, el texto «No encajan» queda justo en su botón (no se tocó). En pantallas muy bajas la frase puede requerir scroll.
- Simulaciones y benchmarks del motor no re-ejecutados con `aff-2`.
- `make mobile-export-web` sin `EXPO_PUBLIC_APP_ENV` compila pero la app no arranca (guarda existente).
