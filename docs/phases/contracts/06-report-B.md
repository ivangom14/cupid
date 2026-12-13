# Informe del subagente B (dominio de respaldo y simulaciones) — Fase 6

## Archivos
- `apps/api/src/cupid_api/modules/evaluations/domain/policy.py`, `support.py`, `cycles.py` (cuerpos implementados; firmas intactas; `model.py` sin tocar).
- `apps/api/tests/evaluations/domain/{__init__,test_support,test_cycles,test_policy}.py` y `apps/api/tests/evaluations/__init__.py` (vacío; lo creé para que exista el paquete; A puede conservarlo o sobrescribirlo).
- `apps/api/src/cupid_api/devtools/evaluations/{__init__,simulate}.py`, `apps/api/tests/devtools/test_evaluations_simulate.py`.
- `docs/evaluations/simulations.md` (informe con los resultados reales de la ejecución completa).

## Decisiones
- `decide`: `supported` > `not_supported` > `inconclusive` > `collecting`/`pending`. Comparación con umbral con tolerancia 1e-12 (un umbral igual al límite inferior exacto respalda). `wilson_bounds` es exacto en los extremos (f=0 ⇒ lower 0.0; f=n ⇒ upper 1.0) y siempre contiene a p̂.
- `apply_vote`: voto inválido ⇒ devuelve el mismo agregado (también `first/last_vote_at`). `supported_at` se conserva mientras siga `SUPPORTED`, se borra al salir y toma el nuevo instante al volver; `decided_at` igual para cualquier estado final. `replay` ordena por `(at, id)` y encadena `apply_vote` ⇒ equivalencia por construcción (probada con 80 secuencias aleatorias con semilla, empates de `at`, votos inválidos, entrada barajada).
- `assignment_priority`: 0 sin votos o recogida cerrada; 2 si faltan ≤ margen para `min_evaluations` o si ≤ margen votos unánimes (todos fit o todos no_fit) bastarían para decidir; 1 en otro caso; 3 sin uso.
- `new_cycle_due`: nunca si el ciclo no está `open`, tiene 0 votos o `cycle >= max_cycles`; **la caducidad por edad (≥ max_cycle_age_days) prevalece** sobre el cambio material cuando ambas se cumplen; cambio material solo con `material_change_at` y `now - opened_at >= min_cycle_interval_days`.
- `material_change`: Jaccard estricto `< min` es material; ambos conjuntos vacíos = sin cambio; foto principal distinta (o foto a/desde ninguna) ⇒ `photos`; municipio distinto ⇒ `locality`; orden de motivos fijo: photos, bio, tags, prompts, locality. `fingerprint`: NFKD + minúsculas + sin acentos, palabras de ≥ 2 caracteres alfanuméricos, SHA-256 truncado a 8 hex.
- Políticas: `validate_policy` (rangos, `min_fits ≤ min_evaluations ≤ max`, umbrales/Jaccard en (0,1), z en (0,5], `votes_per_minute ≤ daily_cap`, enteros/floats estrictos, sin bool). `load_policy`: JSON `{preset?, support?, cycle?, abuse?}`; el `preset` del fichero prevalece sobre el argumento; claves desconocidas, tipos erróneos y presets desconocidos ⇒ `ValueError`. `policy_fingerprint`: JSON canónico (claves ordenadas, sin espacios) de support/cycle/abuse; **el nombre del preset no entra en el hash** (mismos parámetros ⇒ mismo hash).
- Simulador: votos con números aleatorios comunes (`stable_hash(seed, cupid, pair)`), comprueba en cada voto del escenario D que `apply_vote` ≡ `decide`; comunidades disjuntas (candidatos/Cupidos) y generación de parejas simplificada (documentado en el informe).

## Desviaciones / peticiones
- `SupportPolicy` cambia sus **valores por defecto** a los recomendados: `confidence_z 1.28`, `max_evaluations_per_cycle 15` (antes 1.0 / 12), como pedía el encargo. **A debe sincronizar `matchmaking max_assignments_per_pair` con 15** (el arranque lo comprueba; ya vi el fallo `12 ≠ 15` y desapareció al integrarlo A: mis pruebas pasan con y sin `--noconftest`).
- No cambié `model.py`. No hay dependencias nuevas (no hay hypothesis; propiedad con `random.Random(seed)`).
- Ejecuté `ruff format` solo sobre mis archivos.

## Comandos y resultados reales (desde `apps/api`, `TEST_DATABASE_URL` indicada)
- `uv run pytest -q -p no:cacheprovider tests/evaluations/domain tests/devtools/test_evaluations_simulate.py` ⇒ **180 passed** (~29 s con conftest; ~11 s con `--noconftest`).
- `uv run ruff check <mis ficheros>` ⇒ All checks passed; `uv run ruff format --check` ⇒ 10 files already formatted; `uv run mypy src/cupid_api/modules/evaluations/domain src/cupid_api/devtools/evaluations tests/evaluations/domain tests/devtools/test_evaluations_simulate.py` ⇒ Success, 12 source files.
- `uv run python -m cupid_api.devtools.evaluations.simulate --out ...` (completa: 12 semillas, 60 rondas) ⇒ 390 s de CPU; `--quick` ≈ 6 s. Resultados en `docs/evaluations/simulations.md` (todo sintético; afinidad latente artificial).

## Configuración recomendada (fijada en `PRESETS["default"]` y defaults de `SupportPolicy`)
`sup-1`: min_evaluations 5, min_fits 3, umbral 0,6, z 1,28, máx. por ciclo 15, margen 2. Preset `small-community` (`sup-1-small`): 3 / 2 / 0,6 / 1,0 / 10 / 2.
Números clave (12 semillas, Cupidos calibrados, afinidad artificial): 30×10: 37,6 respaldadas de 176, FP 2,7 %, FN 9,3 %, precisión 91,6 %, 5,8 asignaciones hasta decidir; 100×20: 100,9 de 600, FP 1,9 %, FN 10,7 %, precisión 91,9 %; 100×100: FP 2,1 %, 71 inconclusivas; 10×3 y 300×5: no decide nada con mínimo 5 (menos Cupidos que el mínimo ⇒ usar el preset pequeño, que en 10×3 decide 19,7 de 40, FP 5 %).
