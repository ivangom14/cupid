# Informe subagente D1 — simulaciones del algoritmo (Fase 5)

## Archivos
- `apps/api/src/cupid_api/devtools/__init__.py`, `devtools/matchmaking/__init__.py`
- `devtools/matchmaking/population.py`: población sintética en memoria y reproducible (`PopulationConfig`, `generate_population`, `CITIES` con 10 municipios y coordenadas aproximadas, `haversine_km`, `city_distance_matrix`). Reutilizable por el futuro generador de BD (solo ids opacos y ids del catálogo; sin nombres ni fotos).
- `devtools/matchmaking/simulate.py`: `Simulation`, estrategias A/B/C, escenarios, barridos y CLI `python -m cupid_api.devtools.matchmaking.simulate [--scenario NAME|all] [--seed N] [--rounds N] [--out FILE]` (sin `--out` imprime el cuerpo Markdown).
- `apps/api/tests/devtools/{__init__,test_simulation}.py` (10 pruebas, 0,6 s, sin BD).
- `docs/matchmaking/simulations.md` (informe con tablas reales, comparación A/B/C, recomendación y limitaciones).
- No se ha tocado dominio (A), B, móvil ni `DEFAULT_CONFIG`.

## Decisiones / notas
- Usa exactamente `check_pair`, `choose_partners`, `rank_for_cupid`, `exposure_ok` y `DEFAULT_CONFIG`; la persistencia son diccionarios. Estrategia A anula objetivo de vistas y «nuevos» (`min_views_target=0`).
- Filas examinadas = filas visitadas por el cursor (cota superior del SQL real). Distancia haversine entre centros (el motor usa `ST_Distance` geography; documentado).
- Vistas = fracción (80 %) de lo asignado; el resto vence y devuelve plaza. Índice de selección reordenado cada 20 peticiones (aproximación).
- `rank_variant="max_member"` es un experimento local (no modifica el dominio) para comprobar una alternativa de ordenación; resultó peor que la actual.
- Sin dependencias nuevas. `# ruff: noqa: S311` en los dos módulos (PRNG con semilla, no criptográfico).

## Pruebas ejecutadas (reales)
`cd apps/api && uv run ruff check src/cupid_api/devtools tests/devtools` OK · `ruff format` OK · `mypy src/cupid_api/devtools tests/devtools` Success (6 archivos) · `pytest tests/devtools -q`: **10 passed**. Cubren: determinismo por semilla (población y simulación), ids del catálogo y límites válidos, sin lista vacía accidental, roles, haversine, 0 violaciones/duplicados/autoemparejamientos para A/B/C, pares ⊆ compatibles por fuerza bruta, topes, Cupido sin parejas propias ni repetidas, restrictivo < amplio, helpers (Gini, percentiles, mezcla de exploración).
Ejecución completa de la CLI (todos los escenarios y barridos): ~7,5 min de CPU; resultados en el informe.

## Hallazgos clave (n1000 salvo indicación)
- 0 duplicados, 0 autoemparejamientos, 0 violaciones en todas las ejecuciones.
- 2 % (n1000) a 22 % (n100) de personas sin ninguna compatible: techo de cobertura (nunca se relaja nada).
- Demanda abundante: A/B/C cubren igual (98 %). Demanda escasa (0,03): con `selection_window=60`, C no mejora a A (vistos 67,4 % vs 69,5 %; nuevos 60,3 % vs 74,1 %); con ventana 200: 76,1 % vistos y 71,6 % nuevos; con 300: 80,0 % y 79,3 %.
- Afinidad mediana A 506 → C 467 (coste de explorar/exponer). Exploración 0,25: Gini 0,35 → 0,33.
- 85 % de visitas de semilla sin hallazgos (saturación): oportunidad de ahorro con `last_found_count`.

## Recomendación (no aplicada)
Cambiar `DEFAULT_CONFIG.selection_window` de 60 a 200 (300 si el coste SQL lo permite); mantener el resto, con exploración 0,25. Decide el orquestador (archivo de A).

## Pendiente
Validar `scan_budget_rows` y coste con `bench` sobre PostgreSQL real; recalibrar con comportamiento real tras Fase 6-7.
