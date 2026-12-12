# Simulaciones del algoritmo de emparejamiento (Fase 5)

Resultados **reales** de `python -m cupid_api.devtools.matchmaking.simulate` (semilla `20261211`, 40 rondas, ejecución de ~7,5 min de CPU). Reproducible: `cd apps/api && uv run python -m cupid_api.devtools.matchmaking.simulate --out ../../docs/matchmaking/simulations.md` regenera el cuerpo de resultados (las secciones de análisis son de redacción manual).

## 1. Qué se simula

Simulador **en memoria** (sin BD) que llama a las funciones reales del dominio (`check_pair`, `choose_partners`, `rank_for_cupid`, `exposure_ok`; configuración `DEFAULT_CONFIG` «mm-1»). Solo la persistencia está modelada con diccionarios.

- **Generación** (cada ronda): semillas ordenadas por (parejas activas, última siembra) con `< max_active_pairs_per_person`; por semilla se visitan `scan_budget_rows` filas con cursor rotatorio, se filtra con `check_pair` y se eligen `pairs_per_seed` con `choose_partners`.
- **Asignación** (cada ronda): una fracción de Cupidos pide hasta `max_open_per_cupid`; ventana de `selection_window` parejas en orden de índice (`assigned_count`, `score DESC`), `rank_for_cupid`, tope por pareja y por persona/periodo, sin parejas propias, sin repetir pareja por Cupido, una persona como mucho una vez por lote. El 80 % de lo asignado se ve; el resto vence y devuelve su plaza (exposición = asignaciones vistas). Periodo = 7 días (1 periodo simulado).
- **Población** (`devtools/matchmaking/population.py`, reutilizable por el generador de BD): 10 municipios españoles con coordenadas aproximadas reales; edades ~N(31, 8) recortadas a 18-70; géneros 47/47/3/3 % (mujer/hombre/no binario/otro); preferencias: 80 % heterosexual, 10 % mismo género, 6 % mujer+hombre, resto multi-género; 6 % `any_gender` (50 % en no binario/otro); límites «mixtos» (30 % restrictivos: ±1-5 años, 5-30 km; 70 % amplios: ±6-25 años, 50-300 km); 3-10 intereses (con sesgo de popularidad), 0-5 estilos y 0-4 rasgos con ids reales del catálogo; 10 % de perfiles nuevos. Roles por defecto: 10 % solo Cupido, 15 % ambos, resto solo busca.
- **Distancia**: haversine entre centros de municipio (0 km dentro del mismo municipio). El motor real usa `ST_Distance` sobre `geography` (esferoide WGS84): diferencia < ~0,5 % en 1-300 km, despreciable aquí.
- **Filas examinadas** = filas visitadas por el cursor (cota superior: el SQL real descarta muchas por índice). **Elegibles** = todas las parejas compatibles por fuerza bruta con `check_pair` (solo ≤ 1.000 candidatos; `n/d` en 5.000).
- **Estrategias**: **A** solo afinidad (`bucket_mix` 100 % afinidad, sin objetivo de exposición ni «nuevos»); **B** afinidad 60 % + exposición 40 %; **C** = mezcla por defecto (afinidad 35 / moderada 15 / exploración 25 / exposición 25). B y C usan `rank_for_cupid` con el objetivo de vistas y los nuevos; en A se anulan.
- **Demanda por defecto**: 30 % de los Cupidos piden en cada ronda (abundante: ~14 vistas/persona en n1000). El barrido de demanda estudia el régimen escaso.
- Columnas: *Expos.* = vistas por candidato en el periodo (min/p10/p50/p90/max); *Gini* y *Top10 %* sobre todos los candidatos (los sin pareja compatible cuentan 0); *Vistos ≥1 %* = candidatos vistos al menos una vez; *Nuevos vistos %* = nuevos con alguna compatible (o con pareja en 5.000); *Sin compat.* / *<3 alt.* = personas con 0 / menos de 3 parejas compatibles posibles; *Parejas dist./asig.* = parejas distintas vistas / asignaciones vistas; *Pers. dist./Cupido* = mediana de personas distintas por Cupido / (2 × asignaciones); *Dup/Auto/Viol* = duplicados / autoemparejamientos / violaciones de compatibilidad (**siempre 0/0/0**).

## 2. Resultados por escenario (A/B/C)

### n10: 10 candidatos, 3 Cupidos

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 6 | 6 | 264/444/467 | 0/0/6/12/17 | 0.45 | 25.8 | 70.0 | 70.0 | n/d | 3 | 9 | 0.18 | 0.58 | 0/0/0 | 4000 | 0.0 |
| B | 6 | 6 | 264/444/467 | 0/0/6/12/17 | 0.45 | 25.8 | 70.0 | 70.0 | n/d | 3 | 9 | 0.18 | 0.58 | 0/0/0 | 4000 | 0.0 |
| C | 6 | 6 | 264/444/467 | 0/0/6/12/17 | 0.45 | 25.8 | 70.0 | 70.0 | n/d | 3 | 9 | 0.18 | 0.58 | 0/0/0 | 4000 | 0.0 |

### n30: 30 candidatos, 8 Cupidos

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 24 | 24 | 342/454/552 | 0/0/12/48/48 | 0.55 | 25.0 | 58.1 | 58.1 | 100.0 | 13 | 22 | 0.08 | 0.40 | 0/0/0 | 38440 | 0.1 |
| B | 24 | 24 | 342/454/552 | 0/0/12/48/48 | 0.55 | 25.0 | 58.1 | 58.1 | 100.0 | 13 | 22 | 0.08 | 0.40 | 0/0/0 | 38440 | 0.1 |
| C | 24 | 24 | 342/454/552 | 0/0/12/48/48 | 0.55 | 25.0 | 58.1 | 58.1 | 100.0 | 13 | 22 | 0.08 | 0.40 | 0/0/0 | 38440 | 0.1 |

### n100: 100 candidatos, 25 Cupidos

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 152 | 152 | 350/460/586 | 0/0/18/63/105 | 0.54 | 32.0 | 78.2 | 78.2 | 100.0 | 22 | 58 | 0.11 | 0.68 | 0/0/0 | 408040 | 0.9 |
| B | 152 | 152 | 350/460/586 | 0/0/16/68/126 | 0.54 | 32.1 | 78.2 | 78.2 | 100.0 | 22 | 58 | 0.12 | 0.65 | 0/0/0 | 408040 | 0.9 |
| C | 152 | 152 | 350/460/586 | 0/0/18/71/136 | 0.54 | 32.4 | 78.2 | 78.2 | 100.0 | 22 | 58 | 0.11 | 0.65 | 0/0/0 | 408040 | 0.9 |

### n1000: 1.000 candidatos, 250 Cupidos

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 16797 | 4849 | 373/506/625 | 0/8/21/32/64 | 0.24 | 18.1 | 98.0 | 98.0 | 100.0 | 20 | 69 | 0.46 | 0.98 | 0/0/0 | 3200000 | 7.0 |
| B | 16797 | 4931 | 345/490/631 | 0/7/18/37/113 | 0.36 | 27.2 | 98.0 | 98.0 | 100.0 | 20 | 69 | 0.43 | 0.97 | 0/0/0 | 3200000 | 8.9 |
| C | 16797 | 4725 | 319/467/615 | 0/7/18/38/128 | 0.35 | 27.2 | 98.0 | 98.0 | 100.0 | 20 | 69 | 0.44 | 0.97 | 0/0/0 | 3200000 | 8.5 |

### n5000: 5.000 candidatos, 1.250 Cupidos

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | n/d | 21142 | 373/503/621 | 0/13/20/31/81 | 0.20 | 17.5 | 99.9 | 99.9 | 100.0 | n/d | n/d | 0.41 | 1.00 | 0/0/0 | 3200000 | 21.1 |
| B | n/d | 20540 | 346/487/624 | 0/10/17/35/122 | 0.30 | 24.5 | 99.9 | 99.9 | 100.0 | n/d | n/d | 0.40 | 1.00 | 0/0/0 | 3200000 | 22.1 |
| C | n/d | 20982 | 325/465/615 | 0/10/18/34/128 | 0.29 | 23.8 | 99.9 | 99.9 | 100.0 | n/d | n/d | 0.41 | 1.00 | 0/0/0 | 3200000 | 19.5 |

### muchos_cupidos: 30 candidatos, 300 Cupidos

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 10 | 10 | 294/430/559 | 0/0/0/29/36 | 0.69 | 45.0 | 40.7 | 40.7 | 100.0 | 16 | 24 | 0.08 | 1.00 | 0/0/0 | 29160 | 0.1 |
| B | 10 | 10 | 294/430/559 | 0/0/0/29/36 | 0.69 | 45.0 | 40.7 | 40.7 | 100.0 | 16 | 24 | 0.08 | 1.00 | 0/0/0 | 29160 | 0.1 |
| C | 10 | 10 | 294/430/559 | 0/0/0/29/36 | 0.69 | 45.0 | 40.7 | 40.7 | 100.0 | 16 | 24 | 0.08 | 1.00 | 0/0/0 | 29160 | 0.1 |

### pocos_cupidos: 1.000 candidatos, 5 Cupidos

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | n/d | 4839 | 361/506/631 | 0/0/0/1/5 | 0.91 | 91.9 | 98.0 | 11.2 | 8.7 | n/d | n/d | 1.00 | 0.88 | 0/0/0 | 3200000 | 5.5 |
| B | n/d | 4890 | 336/490/631 | 0/0/0/0/3 | 0.93 | 100.0 | 98.0 | 7.8 | 9.6 | n/d | n/d | 1.00 | 0.92 | 0/0/0 | 3200000 | 6.5 |
| C | n/d | 4781 | 315/469/631 | 0/0/0/0/3 | 0.92 | 100.0 | 98.0 | 9.0 | 12.5 | n/d | n/d | 1.00 | 0.92 | 0/0/0 | 3200000 | 6.4 |

### madrid_denso: 500 candidatos, 70 % en Madrid

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 10719 | 3749 | 385/525/631 | 0/1/22/34/54 | 0.37 | 20.8 | 94.7 | 94.7 | 100.0 | 26 | 87 | 0.78 | 0.94 | 0/0/0 | 3200000 | 6.1 |
| B | 10719 | 3712 | 361/508/631 | 0/0/17/39/133 | 0.47 | 30.3 | 94.7 | 87.4 | 87.7 | 26 | 87 | 0.51 | 0.92 | 0/0/0 | 3200000 | 6.3 |
| C | 10719 | 3681 | 353/473/631 | 0/0/17/39/111 | 0.47 | 31.5 | 94.7 | 89.0 | 89.5 | 26 | 87 | 0.50 | 0.93 | 0/0/0 | 3200000 | 6.3 |

### repartido: 500 candidatos repartidos en 10 ciudades

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 2203 | 1688 | 350/462/589 | 0/3/22/34/63 | 0.33 | 19.7 | 95.0 | 95.0 | 100.0 | 25 | 92 | 0.33 | 0.94 | 0/0/0 | 3200000 | 5.6 |
| B | 2203 | 1687 | 325/462/590 | 0/5/19/37/120 | 0.38 | 25.9 | 95.0 | 95.0 | 100.0 | 25 | 92 | 0.33 | 0.94 | 0/0/0 | 3200000 | 6.0 |
| C | 2203 | 1706 | 312/454/590 | 0/5/19/35/115 | 0.38 | 26.0 | 95.0 | 95.0 | 100.0 | 25 | 92 | 0.33 | 0.93 | 0/0/0 | 3200000 | 6.1 |

### prefs_amplias: 500 candidatos, preferencias amplias

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 6926 | 3230 | 373/508/627 | 0/5/20/38/65 | 0.35 | 22.4 | 97.8 | 97.8 | 100.0 | 11 | 36 | 0.60 | 0.94 | 0/0/0 | 3200000 | 5.6 |
| B | 6926 | 3291 | 347/490/630 | 0/6/18/37/150 | 0.39 | 28.8 | 97.8 | 97.6 | 100.0 | 11 | 36 | 0.50 | 0.93 | 0/0/0 | 3200000 | 6.0 |
| C | 6926 | 3174 | 341/469/625 | 0/6/18/34/150 | 0.36 | 27.7 | 97.8 | 97.6 | 100.0 | 11 | 36 | 0.53 | 0.93 | 0/0/0 | 3200000 | 6.2 |

### prefs_restrictivas: 500 candidatos, preferencias restrictivas

| Estr. | Elegibles | Parejas gen. | Afin. p10/50/90 | Expos. min/p10/p50/p90/max | Gini | Top10 % | ≥1 pareja % | Vistos ≥1 % | Nuevos vistos % | Sin compat. | <3 alt. | Parejas dist./asig. | Pers. dist./Cupido | Dup/Auto/Viol | Filas exam. | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 839 | 756 | 353/462/588 | 0/0/20/42/82 | 0.41 | 24.0 | 86.1 | 86.1 | 100.0 | 70 | 227 | 0.15 | 0.95 | 0/0/0 | 3200000 | 5.4 |
| B | 839 | 755 | 353/462/589 | 0/0/18/42/93 | 0.42 | 25.3 | 86.1 | 86.1 | 100.0 | 70 | 227 | 0.15 | 0.94 | 0/0/0 | 3200000 | 5.6 |
| C | 839 | 753 | 350/464/589 | 0/0/18/42/90 | 0.42 | 25.0 | 86.1 | 86.1 | 100.0 | 70 | 227 | 0.15 | 0.94 | 0/0/0 | 3200000 | 5.9 |

## 3. Barridos

Todos sobre n1000 con la estrategia C (salvo el de demanda, que compara A/B/C), tasa de demanda 0,3 salvo indicación.

### Barrido de exploración (n1000, estrategia C variando `explore`)

| explore | Parejas | Afin. p50 | Gini | Top10 % | Vistos ≥1 % | Nuevos vistos % | Pers. dist./Cupido | Filas exam. | Semillas vacías % | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.00 | 4860 | 478 | 0.35 | 27.4 | 98.0 | 100.0 | 0.97 | 3200000 | 85.2 | 7.0 |
| 0.10 | 4833 | 467 | 0.34 | 27.0 | 98.0 | 100.0 | 0.97 | 3200000 | 85.2 | 7.2 |
| 0.25 | 4821 | 471 | 0.33 | 25.6 | 98.0 | 100.0 | 0.97 | 3200000 | 85.2 | 6.8 |
| 0.40 | 4765 | 469 | 0.33 | 26.3 | 98.0 | 100.0 | 0.97 | 3200000 | 85.2 | 7.5 |

### Barrido de límites: `pairs_per_seed` (n1000, estrategia C)

| pairs_per_seed | Parejas | Afin. p50 | Gini | Top10 % | Vistos ≥1 % | Nuevos vistos % | Pers. dist./Cupido | Filas exam. | Semillas vacías % | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|
| 3 | 4317 | 471 | 0.33 | 26.0 | 98.0 | 100.0 | 0.97 | 3200000 | 79.3 | 6.9 |
| 6 | 4725 | 467 | 0.35 | 27.2 | 98.0 | 100.0 | 0.97 | 3200000 | 85.5 | 7.1 |
| 12 | 5655 | 462 | 0.37 | 27.9 | 98.0 | 100.0 | 0.97 | 3200000 | 87.1 | 6.5 |

### Barrido de límites: `max_active_pairs_per_person` (n1000, estrategia C)

| max_active_pairs_per_person | Parejas | Afin. p50 | Gini | Top10 % | Vistos ≥1 % | Nuevos vistos % | Pers. dist./Cupido | Filas exam. | Semillas vacías % | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|
| 10 | 3891 | 470 | 0.31 | 24.4 | 98.0 | 100.0 | 0.98 | 3200000 | 87.2 | 5.6 |
| 30 | 4725 | 467 | 0.35 | 27.2 | 98.0 | 100.0 | 0.97 | 3200000 | 85.5 | 7.1 |
| 60 | 4725 | 467 | 0.35 | 27.2 | 98.0 | 100.0 | 0.97 | 3200000 | 85.5 | 7.1 |

### Barrido de límites: `scan_budget_rows` (n1000, estrategia C)

| scan_budget_rows | Parejas | Afin. p50 | Gini | Top10 % | Vistos ≥1 % | Nuevos vistos % | Pers. dist./Cupido | Filas exam. | Semillas vacías % | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|
| 100 | 4452 | 451 | 0.30 | 23.0 | 98.0 | 100.0 | 0.98 | 800000 | 75.7 | 3.1 |
| 400 | 4725 | 467 | 0.35 | 27.2 | 98.0 | 100.0 | 0.97 | 3200000 | 85.5 | 6.8 |
| 1000 | 4887 | 471 | 0.34 | 26.8 | 98.0 | 100.0 | 0.97 | 8000000 | 88.4 | 15.0 |

### Demanda de Cupidos (n1000; tasa = fracción de Cupidos que piden en cada ronda)

| estrategia @ tasa | Parejas | Afin. p50 | Gini | Top10 % | Vistos ≥1 % | Nuevos vistos % | Pers. dist./Cupido | Filas exam. | Semillas vacías % | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|
| A @ 0.03 | 4824 | 506 | 0.58 | 36.6 | 69.5 | 74.1 | 1.00 | 3200000 | 85.1 | 5.4 |
| B @ 0.03 | 4859 | 487 | 0.59 | 34.7 | 63.9 | 60.3 | 1.00 | 3200000 | 85.1 | 5.6 |
| C @ 0.03 | 4761 | 467 | 0.53 | 31.0 | 67.4 | 60.3 | 1.00 | 3200000 | 85.5 | 5.7 |
| A @ 0.1 | 4831 | 500 | 0.38 | 23.4 | 93.6 | 94.0 | 1.00 | 3200000 | 85.2 | 5.9 |
| B @ 0.1 | 4859 | 487 | 0.48 | 31.4 | 82.7 | 84.5 | 1.00 | 3200000 | 85.0 | 5.9 |
| C @ 0.1 | 4827 | 467 | 0.42 | 29.2 | 89.7 | 91.4 | 1.00 | 3200000 | 85.1 | 6.3 |
| A @ 0.3 | 4849 | 506 | 0.24 | 18.1 | 98.0 | 100.0 | 0.98 | 3200000 | 85.1 | 7.5 |
| B @ 0.3 | 4931 | 490 | 0.36 | 27.2 | 98.0 | 100.0 | 0.97 | 3200000 | 85.0 | 7.1 |
| C @ 0.3 | 4725 | 467 | 0.35 | 27.2 | 98.0 | 100.0 | 0.97 | 3200000 | 85.5 | 6.7 |

### Experimento de selección (n1000; NO es el dominio actual salvo filas «dominio»)

| variante @ tasa | Parejas | Afin. p50 | Gini | Top10 % | Vistos ≥1 % | Nuevos vistos % | Pers. dist./Cupido | Filas exam. | Semillas vacías % | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|
| A (dominio, ventana 60) @ 0.03 | 4824 | 506 | 0.58 | 36.6 | 69.5 | 74.1 | 1.00 | 3200000 | 85.1 | 5.4 |
| C (dominio, ventana 60) @ 0.03 | 4761 | 467 | 0.53 | 31.0 | 67.4 | 60.3 | 1.00 | 3200000 | 85.5 | 5.8 |
| C ventana 120 @ 0.03 | 4760 | 467 | 0.50 | 30.0 | 72.0 | 64.7 | 1.00 | 3200000 | 85.5 | 5.9 |
| C ventana 200 @ 0.03 | 4772 | 467 | 0.46 | 28.1 | 76.1 | 71.6 | 1.00 | 3200000 | 85.5 | 6.0 |
| C ventana 300 @ 0.03 | 4802 | 467 | 0.43 | 26.9 | 80.0 | 79.3 | 1.00 | 3200000 | 85.4 | 5.9 |
| A ventana 200 @ 0.03 | 4824 | 506 | 0.58 | 36.5 | 69.3 | 73.3 | 1.00 | 3200000 | 85.1 | 6.0 |
| C rank max-miembro (ventana 60) @ 0.03 | 4761 | 467 | 0.56 | 29.4 | 63.7 | 56.9 | 1.00 | 3200000 | 85.5 | 5.1 |
| C rank max-miembro + ventana 200 @ 0.03 | 4769 | 467 | 0.49 | 24.5 | 70.6 | 64.7 | 1.00 | 3200000 | 85.5 | 5.8 |
| A (dominio, ventana 60) @ 0.1 | 4831 | 500 | 0.38 | 23.4 | 93.6 | 94.0 | 1.00 | 3200000 | 85.2 | 5.7 |
| C (dominio, ventana 60) @ 0.1 | 4827 | 467 | 0.42 | 29.2 | 89.7 | 91.4 | 1.00 | 3200000 | 85.1 | 5.8 |
| C ventana 120 @ 0.1 | 4849 | 467 | 0.38 | 27.5 | 92.5 | 93.1 | 1.00 | 3200000 | 85.2 | 6.6 |
| C ventana 200 @ 0.1 | 4830 | 467 | 0.34 | 24.4 | 94.5 | 95.7 | 1.00 | 3200000 | 85.2 | 7.0 |
| C ventana 300 @ 0.1 | 4814 | 470 | 0.34 | 25.5 | 95.1 | 97.4 | 1.00 | 3200000 | 85.3 | 7.8 |
| A ventana 200 @ 0.1 | 4831 | 500 | 0.34 | 21.2 | 95.1 | 97.4 | 1.00 | 3200000 | 85.2 | 6.7 |
| C rank max-miembro (ventana 60) @ 0.1 | 4756 | 467 | 0.43 | 29.5 | 86.9 | 85.3 | 1.00 | 3200000 | 85.4 | 5.9 |
| C rank max-miembro + ventana 200 @ 0.1 | 4804 | 467 | 0.35 | 25.8 | 93.2 | 91.4 | 1.00 | 3200000 | 85.4 | 6.8 |

### Cursor de escaneo (n1000, estrategia C)

| cursor | Parejas | Afin. p50 | Gini | Top10 % | Vistos ≥1 % | Nuevos vistos % | Pers. dist./Cupido | Filas exam. | Semillas vacías % | CPU s |
|---|---|---|---|---|---|---|---|---|---|---|
| cursor inicial aleatorio | 4725 | 467 | 0.35 | 27.2 | 98.0 | 100.0 | 0.97 | 3200000 | 85.5 | 6.5 |
| cursor inicial = 0 | 5624 | 471 | 0.38 | 28.6 | 97.6 | 100.0 | 0.97 | 3200000 | 84.2 | 7.2 |

## 4. Lectura de los resultados

1. **Corrección**: en todas las ejecuciones, duplicados = 0, autoemparejamientos = 0 y violaciones de compatibilidad recíproca = 0 (se re-comprueba cada pareja generada con `check_pair`). Los topes (30 parejas activas/persona, 12 asignaciones/pareja) se respetan.
2. **Cobertura limitada por la compatibilidad, no por el algoritmo**: con preferencias mixtas, 2 % (n1000) a 22 % (n100) de las personas **no tienen ninguna pareja compatible** y 7-15 % menos de 3; con preferencias restrictivas, 70 de 500 (14 %) sin ninguna. Ninguna estrategia puede cubrirlas (y nunca se relaja un límite). En pools pequeños (n10/n30) el pool es el cuello de botella: 58-70 % de personas con alguna pareja.
3. **Con demanda abundante A, B y C cubren lo mismo** (98 % en n1000, 99,9 % en n5000; 100 % de nuevos): la exposición solo se diferencia con demanda escasa.
4. **Con demanda escasa** (tasa 0,03: ~1,4 vistas/persona) el orden por defecto de `rank_for_cupid` con ventana 60 **no mejora** la cobertura frente a A: A 69,5 % vistos / 74,1 % nuevos, C 67,4 % / 60,3 %, y B/C elevan el máximo de exposición (113-128 frente a 64 con demanda abundante). Causa: el cupo «bajo objetivo» ordena por el miembro menos expuesto, y su pareja ya popular viaja de acompañante; además la ventana de 60 parejas en orden de índice contiene pocas personas distintas. **Palanca real: `selection_window`**. Con ventana 200: C pasa a 76,1 % vistos / 71,6 % nuevos (Gini 0,53 → 0,46) con tasa 0,03 y a 94,5 % / 95,7 % (Gini 0,42 → 0,34) con tasa 0,1; ventana 300: 80,0 % / 79,3 % y 95,1 % / 97,4 %. Ordenar por el miembro **más** expuesto (variante experimental local, no es el dominio) no ayuda con ventana 60 (63,7 %) y con ventana 200 queda por debajo de la ordenación actual (70,6 % frente a 76,1 %): no se recomienda cambiarla.
5. **Afinidad**: la mezcla C reduce la mediana de afinidad de las parejas generadas 506 → 467 en n1000 (A → C) y el p10 373 → 319: es el coste esperado de explorar y de priorizar exposición; el p90 apenas cambia (625 → 615). Las parejas siguen siendo todas compatibles.
6. **Exploración** (barrido): 0 → 0,25 baja el Gini 0,35 → 0,33 y el top-10 % 27,4 → 25,6 %; con 0,4 no mejora (0,33 / 26,3 %) y genera menos parejas (4.765) y mediana de afinidad 469. Con 0 % no hay mejora de cobertura porque ya es del 98 %; la exploración se justifica por **variedad/serendipia**, que esta simulación no mide.
7. **Límites**: `pairs_per_seed` 3 → 6 → 12: 4.317 → 4.725 → 5.655 parejas (Gini 0,33 → 0,35 → 0,37; sin cambio de cobertura). `max_active_pairs_per_person` 30 y 60 dan resultados idénticos (no se alcanza el tope); con 10 se generan 3.891 parejas y mejor Gini (0,31). `scan_budget_rows` 100 → 400 → 1.000: 4.452 → 4.725 → 4.887 parejas con coste 1 : 4 : 10 en filas y CPU (3,0 / 7,2 / 14,4 s): rendimientos decrecientes.
8. **Coste y desperdicio**: 3,2 M filas examinadas y ~7 s CPU por 40 rondas en n1000; ~19 s en n5000 (lineal en semillas × presupuesto, no en N). El **85 % de las visitas de semilla no encuentran nada nuevo** (el pool se satura: personas sin compatibles y parejas ya generadas se reintentan cada ronda). Es coste, no calidad; mitigación posible: espaciar la resiembra de semillas con `last_found_count = 0` (el índice ya guarda ese campo).
9. **Cursor**: empezar en 0 (`scan_cursor` NULL) genera más parejas (5.624 frente a 4.725) pero algo más concentradas (Gini 0,38 frente a 0,35); la diferencia es pequeña, ambos son válidos. Recomendable cursor inicial derivado del id para no sesgar hacia los primeros UUID.
10. **Muchos Cupidos / pocos candidatos**: en 30 candidatos con 300 Cupidos solo hay 10 parejas elegibles: se agotan (`Parejas dist./asig.` 0,08, repeticiones de personas entre Cupidos inevitables) y los topes por pareja/persona frenan la saturación; el estado «sin parejas» debe ser frecuente y normal. **Pocos Cupidos / muchos candidatos** (5 Cupidos, 1.000 candidatos): la cobertura la limita la demanda (8-11 % vistos), no el motor; el *Top10 %* ≈ 100 es un artefacto (solo se expone a unos cientos de personas).
11. **Madrid denso** (70 % en Madrid): más parejas por persona pero con A el 94,7 % de vistos frente a 87,4-89,0 % en B/C (nuevos 100 % frente a 87,7-89,5 %): con muchas personas en una ciudad la ventana de 60 parejas cubre aún menos personas distintas (hipótesis coherente con el punto 4; no se ha probado por separado con ventana mayor en este escenario). **Repartido**: 95 % vistos en las tres estrategias, p50 de afinidad 454-462.

## 5. Configuración inicial recomendada

Se mantiene `DEFAULT_CONFIG` salvo **un cambio recomendado** (no aplicado, es dominio de A; lo decide el orquestador):

| Parámetro | Actual | Recomendado | Justificación |
|---|---|---|---|
| `selection_window` | 60 | **200** (300 si el coste SQL lo permite) | Única palanca que mejora cobertura y reparto con demanda escasa: vistos 67,4 → 76,1 % (80,0 % con 300), nuevos 60,3 → 71,6 %, Gini 0,53 → 0,46 con tasa 0,03; 89,7 → 94,5 % y Gini 0,42 → 0,34 con tasa 0,1. Coste: leer 200 filas del índice parcial por petición (+~1 s CPU de simulación por 40 rondas). |
| `bucket_mix` | afinidad 0,35 / moderada 0,15 / exploración **0,25** / exposición 0,25 | sin cambio (exploración **25 %**) | Mejor equilibrio del barrido: Gini 0,35 → 0,33 y top-10 % 27,4 → 25,6 %; 0,4 no mejora y reduce parejas y afinidad. Bajar a 0,10 también es defendible si se prefiere afinidad (la mediana apenas varía: 478 → 467 → 471 → 469 para 0 / 0,10 / 0,25 / 0,40); se deja 0,25 por la variedad que la simulación no mide. |
| `pairs_per_seed` | 6 | sin cambio | 3 pierde 9 % de parejas; 12 genera 20 % más pero concentra (Gini 0,37) sin mejorar cobertura. |
| `max_active_pairs_per_person` | 30 | sin cambio | No se alcanza con 6 por semilla; funciona como red de seguridad. |
| `scan_budget_rows` | 400 | sin cambio (revisar con `bench` sobre SQL real) | 100 da el 94 % de las parejas con el 25 % del coste; 1.000 cuesta 2,5× por +3 %. Decidir con el coste real de la consulta. |
| `seeds_per_run` | 200 | sin cambio | No se ha barrido; el 85 % de visitas vacías indica margen de ahorro más que de aumento. |

Estrategia recomendada: **C** (mezcla por defecto) con `selection_window` ampliado. Frente a A pierde ~40 puntos de afinidad mediana (506 → 467) a cambio de variedad y de un reparto no peor con demanda abundante; con ventana ≥ 200 supera a A en cobertura de nuevos con demanda escasa.

## 6. Limitaciones

- **No es evidencia de éxito sentimental**: mide cobertura, reparto, variedad, corrección y coste. La «afinidad» es una heurística interna sin calibrar.
- **Datos sintéticos**: distribuciones inventadas (géneros, edades, orientaciones, popularidad de intereses, 10 municipios); no hay calibración con comportamiento real ni con matches reales (no existen todavía; Fase 6-7).
- Modelo de demanda simplificado: Cupidos homogéneos, vistas independientes (80 %), un periodo de 7 días, sin altas/bajas ni cambios de perfil, sin concurrencia, sin votos (Fase 6).
- El índice de selección se reordena cada 20 peticiones (el real, en cada consulta); filas examinadas = cota superior sin índices; distancias haversine entre centros.
- Una sola semilla de población (`20261211`) salvo el determinismo comprobado por pruebas; no se calculan intervalos de confianza. Diferencias < ~2 puntos entre estrategias no son concluyentes.
- Ninguna estrategia relaja una restricción: la cobertura de personas sin parejas compatibles es 0 por diseño.
