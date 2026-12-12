# Informe subagente A — dominio y algoritmo (Fase 5)

## Archivos
- `apps/api/src/cupid_api/modules/matchmaking/domain/`: `config.py`, `compatibility.py`, `affinity.py`, `selection.py`, `exposure.py`, `sparks.py`; `model.py` ampliado (sin romper firmas): `AffinitySignals.distance_limit_km: float = 0.0` (campo nuevo con valor por defecto) y `PairCandidate`.
- `apps/api/tests/matchmaking/domain/`: `factories.py`, `test_compatibility.py`, `test_affinity_selection.py`, `test_sparks_config.py`; además `tests/matchmaking/__init__.py` y `tests/matchmaking/domain/__init__.py` (vacíos; no hay conftest).

## Firmas públicas
- `config`: `EngineConfig` (frozen), `DEFAULT_CONFIG`, `load_engine_config(path|None)`, `validate_config`, `BUCKET_KEYS`.
- `compatibility`: `age_on`, `birth_date_window(age_min, age_max, today) -> (after_excl, on_or_before)`, `accepts_gender`, `check_pair(a, b, distance_km: float|None, today)`.
- `affinity`: `signals(a, b, distance_km)`, `score(signals, config)`.
- `selection`: `choose_partners(seed: CandidateFacts, options, config, salt)`, `rank_for_cupid(candidates: Sequence[PairCandidate], config, cupid_id, salt) -> list[PairCandidate]`, `stable_hash`.
- `exposure`: `period_start(now: datetime|date, period_days)`, `exposure_ok(count, config)`, `below_target`, `exposure_priority`.
- `sparks`: `sparks_for(a, b, distance_km|None, labels=DEFAULT_LABELS, nearby_km=10)`; `a`/`b` = cualquier objeto con `interests/lifestyle/traits` (CandidateFacts vale). `SparkLabels` por defecto = catálogo.

## Fórmulas
- Ventana: `age>=n <=> b <= hoy-n años` (29-feb de hoy en año común ⇒ 28-feb); `age<=m <=> b > hoy-(m+1) años`.
- aff-1: `round(1000*Σ w·v / Σ w)` sobre componentes conocidos de ambos. Pesos: intereses 0.40, estilo 0.20, rasgos 0.15, proximidad 0.25. Solape `v=min(1, compartidos/(min(len a,len b)+1.0))`, conocido solo si ambas listas no vacías. Proximidad `1-d/min(maxA,maxB)` (siempre conocida). Components = enteros 0–1000 por componente conocido.
- choose_partners: cuotas por mayor resto sobre `bucket_mix` (total=min(pairs_per_seed, nº opciones)); órdenes: affinity = score desc; moderate = cercanía a la mediana; explore = `sha256(salt|seed|partner)`; exposure = (bajo objetivo, nuevo, menor exposición, menos parejas activas, hash). Se toma en orden affinity, exposure, moderate, explore; el cupo no cubierto se cede por rondas a los cubos por peso. Deduplica y excluye al propio seed.
- rank_for_cupid: clave ascendente `(0 si algún miembro < min_views_target else 1, menor exposición del miembro (solo en grupo 0), 0 si algún miembro nuevo, assigned_count, -score, sha256(salt|cupid|pair))`; excluye parejas con el Cupido. No aplica el tope duro de exposición ni diversidad (los hace B).
- Sparks: 2 intereses → 1 estilo → 1 rasgo → «Viven cerca» (`d <= nearby_km`), máx. 4, orden de catálogo; `distance None` ⇒ sin nearby.
- Parámetros por defecto: los de §2.4 (+ `overlap_smoothing=1.0`, pesos arriba).

## Decisiones / desviaciones
- `check_pair` acepta `distance_km: float | None`; `None` o falta de `locality_id` ⇒ `LOCATION_UNKNOWN` (no hay distancia que comparar).
- `choose_partners` recibe `seed` como `CandidateFacts` (necesita sus listas y límites para la afinidad).
- El «ceder cupo de cubo vacío» es natural: cada cubo ordena todas las opciones, así que solo cede cuando un cubo tiene cuota 0 o se agotan opciones; el total siempre es min(pairs_per_seed, opciones).
- `load_engine_config`: JSON validado (claves desconocidas, tipos, rangos, `bucket_mix` con las 4 claves y suma 1 ± 1e-6, peso de proximidad > 0) ⇒ `ValueError`. La config se valida también en `DEFAULT_CONFIG`.
- Sin dependencias nuevas.

## Pruebas ejecutadas (reales)
`cd apps/api && uv run ruff check … && ruff format … && mypy … && pytest tests/matchmaking/domain -q`
- ruff check: All checks passed; ruff format: sin cambios pendientes; mypy --strict: Success, 13 archivos.
- pytest: **84 passed** (1,2 s, sin BD). Incluye casos A/B/C/D, géneros múltiples/any_gender/vacío/nonbinary/another, límites exactos de edad y distancia, 0 km, cumpleaños hoy/mañana, bisiestos, misma persona, y equivalencia exhaustiva `birth_date_window` vs `age_on` (10 fechas `today` incluidos 28-feb/29-feb/1-mar bisiestos y no, 2100 no bisiesto, 5 rangos de edad, todas las fechas de nacimiento de 105 años).

## Pendiente / notas para B y el orquestador
- B debe pasar `PairCandidate.member_exposures` en orden (low, high).
- Las pruebas de simulación (D) pueden usar `choose_partners` directamente; no usa BD.
