# Contrato S1 — Perfil simplificado y frases de Cupido

Orquestador: agente principal. Subagentes Sonnet con **archivos exclusivos**. Nada de commit/push.
Documento de fase: [../S1-simplified-profile-and-quips.md](../S1-simplified-profile-and-quips.md).

## 1. Modelo de perfil nuevo (fuente de verdad: `apps/api/.../profiles/domain/catalog.py`)

- **Información básica**: sin cambios (`firstName`, `cityId`, `gender`; fecha de nacimiento de la cuenta).
- **Fotos**: sin cambios.
- **Sobre ti** (`about`): solo `bio` (≤ 300, opcional), `occupation` (≤ 50, opcional, texto libre) e
  `interests` (lista plana de ids, **máx. 5**, sin categorías). Se eliminan `lifestyle` y `traits`.
- **Preguntas (`prompts`)**: se eliminan por completo (tabla `profile_prompts`, `PromptId`,
  `PROMPT_LABELS`, `RawPrompt`, `validate_prompts`, `prompts` en entradas/salidas, paso del asistente
  `prompts`, requisito `prompts`, moderación `answer:<id>`).
- **Preferencias**: sin cambios funcionales.

### Catálogo de intereses `interests-2` (ids estables, orden de presentación)

| id | etiqueta |
|---|---|
| `sport` | Deporte |
| `music` | Música |
| `travel` | Viajar |
| `food` | Gastronomía |
| `film_series` | Cine y series |
| `nature` | Naturaleza |
| `technology` | Tecnología |
| `art_culture` | Arte y cultura |
| `reading` | Lectura |
| `plans` | Planes y ocio |

`catalog.py` exporta `InterestId` (StrEnum con esos valores), `INTERESTS: tuple[InterestId, ...]`
(orden), `INTEREST_LABELS: dict[InterestId, str]`, `INTERESTS_CATALOG_VERSION = "interests-2"`.
`ProfileLimits.interests_max = 5`, `interests_recommended = 3`. Desaparecen `InterestCategoryId`,
`INTEREST_CATEGORIES`, `LifestyleCategoryId`, `LifestyleId`, `LIFESTYLE_*`, `TraitId`,
`TRAIT_LABELS`, `PromptId`, `PROMPT_LABELS`, `lifestyle_max`, `traits_max`, `prompts_max`,
`prompt_answer_max`.

Catálogo público (`GET /api/v1/profile-catalog` o equivalente actual): `interests: [{id,label}]`
plano (sin `interestCategories`), sin `lifestyleCategories`, `traits`, `prompts`.

Requisitos: obligatorios iguales; recomendados `bio`, `occupation`, `interests` (≥ 3),
`more_photos` (se retiran `prompts` y `lifestyle`). Pasos del asistente:
`basics, photos, about, preferences, preview`.

### Mapeo de datos existentes (migración `0014_simplified_profile`)

Intereses antiguos → nuevos por su categoría: sport→`sport`, music→`music`, travel→`travel`,
food→`food`, screen→`film_series`, culture→`art_culture`, art→`art_culture`, nature→`nature`,
tech→`technology`, reading→`reading`, social→`plans`; animals: `birdwatching`→`nature`,
`dogs`/`cats`/`animal_shelters` se descartan. Deduplicar conservando el primer orden, truncar a 5,
renumerar `position` 0..4 y `CHECK (position BETWEEN 0 AND 4)`. Mismo mapeo en
`matchmaking_candidates.interests`, en los borradores (`onboarding_drafts.values`: quitar
`lifestyle`, `traits`, `prompts`; paso `prompts` → `preview`) y en las huellas de evaluación
(`baseline_low/high`: tags → solo intereses mapeados; quitar `prompts`). Se borran
`profile_prompts`, `profile_lifestyle`, `profile_traits`, columnas `lifestyle`/`traits` del índice
de candidatos y los avisos de moderación **abiertos** de campos `answer:*` (las evidencias y la
auditoría de moderación NO se tocan: son históricas). `downgrade` recrea tablas/columnas vacías
(la pérdida de datos se documenta). La migración no debe fallar con datos vacíos ni con ids
desconocidos (se descartan).

## 2. Motor y módulos consumidores

- `PublicProfile` = `id, first_name, age, city, occupation, bio, interests, photos`.
- `CandidateFacts` sin `lifestyle`/`traits`. Afinidad **`aff-2`**: solo `interests` (solapamiento)
  y `proximity`; pesos y formulación en `config.py`; la elegibilidad y la compatibilidad estricta
  (`check_pair`, `search.py`) no cambian.
- Evaluaciones: política de ciclos **`cyc-2`** (sin `prompts_jaccard_min`; `tags` = intereses).
- Conexiones («Para ti», detalle de match): conservan «chispas» solo de **intereses comunes** y
  «Viven cerca» (`kind: interest | nearby`); persona sin `lifestyle/traits/prompts`.
- Cupido (`CupidAssignment`): **se retiran `sparks`** y se añade `quip` (§3).

## 3. Frases de Cupido (`quip`) — módulo `matchmaking` + `core/llm`

- Proveedor tras un puerto `core/llm` (`disabled` | `fake` (solo `test`) | `anthropic` con el SDK
  oficial `anthropic`). Desactivado por defecto. Variables: `LLM_ENABLED=false`,
  `LLM_PROVIDER=disabled`, `LLM_MODEL=`, `LLM_API_KEY=`, `LLM_TIMEOUT_SECONDS=8`,
  `LLM_MAX_OUTPUT_TOKENS=1024`, `LLM_TEMPERATURE=` (opcional; los modelos actuales de Claude la
  rechazan), `LLM_EFFORT=low`, `LLM_DAILY_GENERATION_CAP=2000`.
- Tabla `matchmaking_pair_quips` (migración `0015_pair_quips`, después de 0014): una fila por
  pareja (`pair_id` PK, FK a `matchmaking_pairs` ON DELETE CASCADE; la pareja ya es canónica
  `account_low < account_high`, por tanto A+B = B+A). Guarda texto, huella del contexto (SHA-256),
  versión de prompt/política (`quip-1`), proveedor, modelo, estado, intentos, `claim_token`,
  `lease_until`, `next_attempt_at`, `last_error` (código), `generations`, fechas. Nunca el contexto
  enviado.
- Contexto enviado (minimizado, orden canónico): por persona `bio` (≤ 300), `occupation`,
  etiquetas de `interests`. **Nunca** nombres, edad, ciudad, género, preferencias, fotos, correo,
  ubicación, votos, mensajes, denuncias ni moderación.
- API: `CupidAssignment.quip: PairQuip | null` (solo si hay frase `ready` con huella vigente) y
  `GET /api/v1/cupid/assignments/{id}/quip` → `PairQuip { text, source: "generated"|"fallback",
  retryAfterSeconds: int | null }`, autorizado en vivo como el resto de rutas de la asignación y
  con límite por cuenta. Nunca 5xx por fallos del proveedor: siempre una frase (respaldo local
  determinista por pareja).
- Concurrencia: reclamo atómico `INSERT … ON CONFLICT DO UPDATE … WHERE … RETURNING` en una
  transacción corta; la llamada al proveedor fuera de la transacción; escritura condicionada por
  `claim_token`. Quien no gana el reclamo recibe respaldo con `retryAfterSeconds`.
- Regeneración: solo si cambia la huella (bio, ocupación o intereses de cualquiera de los dos);
  fotos, nombre, ciudad o preferencias no la cambian. Tope de generaciones por pareja y reintentos
  con espera creciente.

## 4. Reparto de archivos

| Subagente | Exclusivos |
|---|---|
| **A** (perfil + BD + motor) | `apps/api/src/cupid_api/modules/{profiles,evaluations,connections,moderation}/**`, `modules/matchmaking/{domain/{affinity,sparks,model,config,compatibility}.py,infrastructure/{search,models}.py,application/{sync,generation,pairs,queries}.py}`, `apps/api/src/cupid_api/devtools/**`, `apps/api/migrations/versions/0014_simplified_profile.py`, `apps/api/tests/**` salvo `tests/matchmaking/quips/**` y `tests/core/llm/**`, `infra/e2e/**`, `infra/load/**`, `contracts/validation-cases.json` |
| **D** (LLM + frases) | `apps/api/src/cupid_api/core/llm/**`, `core/config.py`, `modules/matchmaking/{domain/quips.py,domain/quip_fallbacks.py,application/quips.py,infrastructure/quip_models.py,presentation/**,bootstrap.py,application/context.py}`, `apps/api/migrations/versions/0015_pair_quips.py`, `apps/api/tests/matchmaking/quips/**`, `apps/api/tests/core/llm/**`, `apps/api/pyproject.toml`, `apps/api/uv.lock`, `apps/api/.env.example` |
| **B** (móvil, después) | `apps/mobile/**` (salvo `*.generated.ts`, que regenera el orquestador con `make contracts`) |
| Orquestador | `contracts/openapi.json`, `contracts/profile-catalog.json`, tipos generados, `Makefile`, docs |

D también actualiza `matchmaking/presentation/schemas.py` y `mapping.py` para `PairMember` (sin
`lifestyle/traits/prompts`) porque son suyos. Si un subagente necesita tocar un archivo ajeno, lo
anota en su informe en vez de editarlo.
