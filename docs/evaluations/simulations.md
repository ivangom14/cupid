# Simulaciones del respaldo comunitario (Fase 6C)

Resultados **reales** de `python -m cupid_api.devtools.evaluations.simulate` (semilla base `20261212`, 12 semillas por celda, 60 rondas; ~6,5 min de CPU). Reproducible: `cd apps/api && uv run python -m cupid_api.devtools.evaluations.simulate --out /tmp/resultados.md` regenera el cuerpo de la sección 3 (las secciones de análisis son de redacción manual). `--quick` ejecuta una versión reducida (2 semillas, 20 rondas) que usan las pruebas.

> **Aviso.** Todo es **sintético**. La «afinidad latente» de cada pareja es una **hipótesis artificial** inventada para poder contar falsos positivos y negativos; no es evidencia sobre personas reales ni una probabilidad de éxito sentimental. Un «respaldo» solo dice que la comunidad de Cupidos ha dado información suficiente; **nunca es un match**.

## 1. Método

Se usan las funciones **reales** del dominio: `decide` y `apply_vote` de `modules/evaluations/domain/support.py` (en cada voto del escenario D se comprueba que `apply_vote` coincide con `decide`; si no, la simulación falla) y, para asignar, `rank_for_cupid` con `DEFAULT_CONFIG` de `matchmaking` (la ordenación real: primero personas con pocas vistas, luego `assigned_count` ascendente, luego afinidad del motor y desempate por hash). Solo se simulan la persistencia, la comunidad y las decisiones de los Cupidos.

- **Comunidad.** `candidatos × Cupidos` (conjuntos disjuntos): 10×3, 30×10, 100×20, 100×100, 300×5 (muchos candidatos, pocos Cupidos) y 20×150 (pocos candidatos, muchos Cupidos).
- **Simplificación de la generación de parejas** (compatible con la Fase 5, sin PostGIS ni preferencias): cada candidato, en orden aleatorio, recibe hasta `pairs_per_seed = 6` parejas elegidas al azar dentro de un subconjunto aleatorio «compatible» del resto (30 % de los demás; 50 % en 10×3, 10 % en 300×5, 60 % en 20×150), con máximo 30 parejas activas por persona y sin duplicados. Resultado: 40, 176, 600, 600, 1.800 y 118 parejas. La Fase 5 generó menos parejas en comunidades pequeñas (6/24/152 en n10/n30/n100) por preferencias restrictivas: aquí hay **más parejas por Cupido** de las reales, lo que hace las simulaciones algo más exigentes (peor caso de capacidad).
- **Afinidad latente ARTIFICIAL.** El 30 % de las parejas son «buenas» (q ~ Beta(6, 2), media 0,75) y el 70 % «flojas» (q ~ Beta(2, 6), media 0,25). El motor nunca la ve (su puntuación de afinidad es aleatoria e independiente). **Falso positivo (FP)** = pareja floja respaldada / parejas flojas; **falso negativo (FN)** = pareja buena `not_supported` / parejas buenas; **Prec.** = respaldadas buenas / respaldadas. Los umbrales 0,6/0,7/0,8 se comparan con una `q` media 0,75 de las buenas: con umbral 0,8 es normal que haya muchos FN; **estos valores dependen de la distribución inventada**.
- **Cupidos.** *Calibrado*: vota «fit» con probabilidad `q`. *Aleatorio*: 0,5. *Muy positivo*: `q + 0,3`. *Muy negativo*: `q − 0,3`. *Heterogéneo*: sesgo personal N(0; 0,2) y 10 % de votantes aleatorios. *Coordinado*: 20 % de los Cupidos vota siempre «fit» sobre el 10 % de las parejas (todas flojas), el resto es calibrado. Los votos son números aleatorios comunes (`u(semilla, Cupido, pareja)` fijo), de modo que variantes que comparten asignación son comparables.
- **Participación.** *Regular*: cada ronda cada Cupido pide 3 asignaciones (`max_open_per_cupid`). *Ocasional*: solo el 30 % de los Cupidos participa en cada ronda. Cada asignación se vota al momento (sin caducidad) y un Cupido solo ve una pareja una vez por ciclo. Horizonte: 60 rondas (3.600 asignaciones en 100×20; 1.800 en 30×10). Ventana de 60 parejas por petición (el motor usa 200; menor aquí por velocidad).
- **Reglas comparadas.** **A**: n mínimo y proporción mínima (decide en cuanto n alcanza el mínimo); **B**: solo Wilson (sin mínimos); **C**: Beta-Binomial con previa Beta(2, 2) y decisión por `P(p > umbral) ≥ 0,9` / `≤ 0,1` con n mínimo (solo para comparar); **D**: híbrida real (mínimos + Flechazos mínimos + Wilson). `min_fits` se escala con el mínimo (≈ 60 %, al menos 2); `near_decision_margin = 2`.
- **Métricas.** Parejas generadas; evaluadas (≥ 1 voto); `supported` (Resp.), `not_supported` (No resp.), `inconclusive`, en curso (`collecting`) y pendientes (sin votos) al final del horizonte; **asignaciones hasta decidir** (n medio de las parejas decididas, = evaluaciones por pareja); FP, FN y precisión; efecto de un grupo coordinado; Gini de las evaluaciones entre parejas y entre candidatos (suma de las de sus parejas); variabilidad = media±desviación entre las 12 semillas.
- **Limitaciones del modelo** en §6.

## 2. Análisis

Los números citados salen de las tablas de la §3 (celdas media de 12 semillas).

### 2.1 Reglas A, B, C, D (§3.1)

| Regla | 30×10: resp. / FP / FN / prec. / asig. | 100×20: resp. / FP / FN / prec. / asig. | Lectura |
|---|---|---|---|
| A (% y n mín.) | 65,9 / 14,5 % / 13,9 % / 73,6 % / 5,0 | 212,2 / 15,1 % / 15,7 % / 69,8 % / 5,0 | Decide siempre a n = 5 (`Gini` parejas 0). Mucho respaldo, pero con 5 votos el FP es ~15 %: el ruido muestral pasa por señal |
| B (solo Wilson) | 42,4 / 4,3 % / 14,6 % / 87,9 % / 3,5 | 140,0 / 4,5 % / 16,3 % / 86,3 % / 4,7 | Decide con muy pocos votos (3,5 de media) y concentra las evaluaciones (Gini parejas 0,34–0,40): FN mayor y menos reparto |
| C (Beta-Binomial) | 26,4 / 1,3 % / 10,0 % / 94,2 % / 5,9 | 52,2 / 0,6 % / 9,7 % / 95,5 % / 5,4 | La más prudente, pero deja muchas parejas «en curso» (40 y 191) y es la más difícil de explicar (previa, posterior) |
| **D (híbrida)** | 37,6 / 2,7 % / 9,3 % / 91,6 % / 5,8 | 100,9 / 1,9 % / 10,7 % / 91,9 % / 5,5 | Mejor equilibrio: FP < 3 %, FN ≈ 10 %, explicable («al menos n votos, f Flechazos y apoyo prudente ≥ p») y con parámetros independientes |

### 2.2 Barridos de D (§3.2; base 5/3, 0,6, z 1,28, máx. 15)

- **Mínimo de evaluaciones** (3/5/10). Más mínimo = menos FP (5,0 → 2,7 → 1,8 % en 30×10) y menos FN, pero decisiones más lentas (4,1 → 5,8 → 10,0 asignaciones) y necesita más Cupidos distintos: con **10 el 100×20 no decide ninguna pareja en el horizonte** (6.000 evaluaciones necesarias > 3.600 disponibles). Con 3 hay `inconclusive` y Gini de parejas 0,26–0,33 (se concentra).
- **Umbral** (0,6/0,7/0,8). Subirlo baja el FP (2,7 → 1,7 → 0,3 %) pero el FN se dispara (9,3 → 18,8 → 32,4 %) y el respaldo cae a la mitad o menos (37,6 → 26,4 → 14,0). Con `q` media 0,75 de las parejas buenas, 0,6 es el umbral que no pierde parejas buenas; **este resultado depende de la distribución artificial**.
- **z de Wilson** (1,0/1,28/1,64). Más z = menos FP (3,9 → 2,7 → 1,8 % en 30×10; 3,1 → 1,9 → 0,9 % en 100×20) con FN estable (9,7 → 9,3 → 5,1 %; 11,0 → 10,7 → 6,5 %), a costa de respaldar menos y dejar más parejas en curso (25 → 29 → 52 en 30×10; 104 → 127 → 214 en 100×20). **z = 1,28 es el punto medio**: -30 a -40 % de FP con -10 a -17 % de respaldo frente a z = 1,0.
- **Máximo por ciclo** (10/15/20; solo importa si hay Cupidos de sobra: 100×100 y 20×150). En 100×100 el máximo 10/15/20 deja `inconclusive` 96,1/71,4/50,1, respaldadas 110,8/118,6/128,9, FP 2,0/2,1/2,3 % y FN 11,0/12,2/13,3 %; las evaluaciones para decidir suben 6,5/7,2/7,7. 15 es un término medio: 20 cuesta ~7 % más asignaciones por pareja decidida, 10 deja muchas parejas inconclusas. En 30×10 y 100×20 el máximo no actúa (pocos Cupidos).

### 2.3 Comparación de configuraciones (§3.3)

| Config. | Parámetros (n mín. / Flechazos mín. / umbral / z / máx.) | Ventajas | Inconvenientes |
|---|---|---|---|
| **permisiva** (= preset `small-community`) | 3 / 2 / 0,6 / 1,0 / 10 | Es la única que decide con 3 Cupidos (10×3: 6 respaldadas y 13,7 no respaldadas de 40); 3 evaluaciones por pareja; la más rápida | FP 5,0–5,4 %, precisión 85–86 %; más concentración (Gini parejas 0,25) y `inconclusive` (63 en 100×20); con 3 votos basta la unanimidad (3/0) o casi |
| **ágil** | 5 / 3 / 0,6 / 1,0 / 15 | Más respaldo que la recomendada (+10–20 %) | FP 3,1–3,9 %, precisión ≈ 89 % |
| **recomendada** (= preset `default`) | **5 / 3 / 0,6 / 1,28 / 15** | FP 1,9–2,7 %, precisión 91,6–93,0 %, FN 9–14 %; explicable; ≈ 5,5–7,2 evaluaciones por pareja decidida; reparto razonable (Gini parejas 0,11–0,22) | Respalda menos parejas que la ágil (37,6 vs 41,6 de 176 en 30×10) y deja 17–21 % de las parejas «en curso» al final del horizonte |
| **estricta** | 10 / 6 / 0,7 / 1,28 / 20 | FP 0,5–0,6 %, precisión 96–97 % | Necesita ≥ 10 Cupidos por pareja: en 100×20 **no decide nada** en el horizonte; FN 13–27 % (por el umbral 0,7); decisiones lentas (10–11,5 asignaciones) |

Comunidades extremas: con **menos Cupidos que el mínimo** no se decide nada (10×3 con la recomendada, 300×5: 5 Cupidos y 1.800 parejas no llegan ni a 900 parejas evaluadas en 60 rondas). Con **muchos Cupidos** (20×150) casi todo se decide (22,8 respaldadas, 81,9 no respaldadas, 13,7 inconclusas de 118; FP 2,0 %). La recomendación operativa es de **dimensionado**: cada pareja necesita ≥ `min_evaluations` Cupidos distintos disponibles; si la comunidad es menor, usar el preset pequeño.

### 2.4 Tipos de Cupido y participación (§3.4; recomendada, 30×10)

- **Calibrado**: FP 2,7 %, FN 9,3 %. **Heterogéneo**: FP 2,9 %, FN 12,2 % (el sesgo individual se promedia). **Coordinado** (20 %): FP 3,3 % (+0,6 pt) con FN 8,3 %.
- **Aleatorio** (0,5 siempre): FP 9,8 %, FN 41,4 %, precisión 31 %: sin señal no hay respaldo útil, pero tampoco se respalda a casi nadie (17 de 176). **Muy positivo**: FP 22,2 % (lo «fácil» se respalda) y 80,9 respaldadas; **muy negativo**: FP 0 % pero FN 55,5 %. Todos los votos pesan igual (ADR 0017): la política **no** corrige sesgos de un Cupido; con los Cupidos de la Fase 10 (reputación) podrían ponderarse.
- **Participación ocasional (30 %)**: con la ordenación actual **no decide nada en el horizonte** (176 en curso): `rank_for_cupid` reparte primero las parejas con menos asignaciones (anchura antes que profundidad), así que todas llegan a ~3 votos antes de que ninguna llegue a 5. Con participación baja el sistema decide tarde (véase §2.7).

### 2.5 Grupo coordinado (§3.5)

Un grupo del 20 % de los Cupidos que vota siempre «fit» sobre el 10 % de las parejas (todas flojas) sube las parejas diana respaldadas de 5,7 % a 9,5 % (30×10) y de 2,2 % a 4,3 % (100×20) con la configuración recomendada (permisiva: 9,0 → 14,7 % y 5,1 → 12,5 %; estricta: 1,4 → 2,3 % y 0 → 0 %). El FP global sube < 1 punto. Como cada Cupido solo vota una vez por pareja y ciclo, el grupo necesita ≥ `min_fits` miembros asignados a la misma pareja (en 100×20 son 4 de 20 y cada pareja ve solo ~6 Cupidos). Mitigaciones ya presentes: un voto por Cupido y pareja y ciclo, límites diarios y señales antiabuso (ADR 0017 §11); la barrera real es subir `min_evaluations`/`min_fits` o z, a costa de rapidez.

### 2.6 ¿Introduce sesgo la parada temprana? (§3.6)

**Sí, un sesgo moderado y conocido.** Comparación en 30×10 (10 Cupidos máximo por pareja, así que «sin parada» = todas las parejas con ≈ 10 votos), configuración recomendada: con parada, FP 2,7 % frente a 1,8 %, FN 9,3 % frente a 6,4 %, precisión 91,6 % frente a 93,9 %, y la proporción observada de Flechazos de las parejas respaldadas **sobreestima** la `q` real en +0,125 frente a +0,082 sin parada (*winner's curse*: se para justo cuando la racha es favorable). A cambio usa **35 % menos asignaciones** (1.144 frente a 1.761) y concentra menos votos en parejas ya claras. En 100×20 (presupuesto de 3.600 asignaciones) la comparación está confundida por el horizonte: sin parada se gastan votos en parejas ya decididas y decide menos parejas (51,5 respaldadas frente a 100,9), con FP 0,5 % frente a 1,9 %. Consecuencias: (1) la métrica `confidence` es una cota de decisión, **no** una estimación insesgada de apoyo (por eso nunca se muestra); (2) el sesgo se acota con los mínimos (`min_evaluations`, `min_fits`) y z; (3) el ciclo siguiente y la revalidación de la Fase 7 corrigen los FP residuales.

### 2.7 Prioridad de asignación (§3.7)

`assignment_priority` (0–3) aplicada como orden estable por encima de `rank_for_cupid` (hipótesis: A decidirá dónde se inserta). Con participación regular en 30×10 no cambia nada (37,4 vs 37,6 respaldadas, mismos FP/FN); con participación ocasional **sí desbloquea decisiones** (8,6 respaldadas + 28,9 no respaldadas frente a 0 en 30×10), con precisión 94,7 %, pero **deja 57 parejas sin ninguna evaluación** y sube el Gini de parejas (0,35): prioriza profundidad sobre anchura y choca con el objetivo de exposición de la Fase 5 (que todas las personas se vean). En 100×20 regular, 109,0 respaldadas frente a 100,9 y 78 en curso frente a 127, también con 57 parejas sin ver. **Recomendación:** usarla solo como **desempate dentro del grupo de exposición** (después de «personas con pocas vistas» y «nuevos»), no por encima. El efecto de «57 sin ver» está acotado por la ventana de 60 parejas de la simulación (el motor usa 200) y es una cota superior del riesgo.

## 3. Resultados completos

_Semilla base `20261212`, 12 semillas por celda (media±desviación), 60 rondas, 3 asignaciones por Cupido y ronda. FP/FN/Prec. se miden frente a la afinidad latente ARTIFICIAL._

#### 1. Reglas A, B, C y D (mismos parámetros nominales: n mín. 5, umbral 0.6, z 1.28, máx. 15)

**Comunidad 30×10**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A · %≥0.6 con n≥5 | 176 | 176±2 | 65.9±6.6 | 110.2±7.4 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 5.0±0.0 | 14.5±3.9 | 13.9±5.0 | 73.6±6.6 | 0.00 | 0.10 |
| B · Wilson z=1.28 ≥0.6 | 176 | 176±2 | 42.4±5.6 | 113.0±6.3 | 0.0±0.0 | 20.7±4.0 | 0.0±0.0 | 3.5±0.2 | 4.3±2.2 | 14.6±2.6 | 87.9±5.6 | 0.34 | 0.15 |
| C · Beta(2,2) P≥0.9 | 176 | 176±2 | 26.4±5.9 | 109.4±6.2 | 0.0±0.0 | 40.2±3.4 | 0.0±0.0 | 5.9±0.1 | 1.3±1.2 | 10.0±3.3 | 94.2±5.0 | 0.16 | 0.11 |
| D · híbrida recomendada | 176 | 176±2 | 37.6±6.0 | 109.1±6.3 | 0.0±0.0 | 29.4±3.7 | 0.0±0.0 | 5.8±0.1 | 2.7±1.9 | 9.3±3.1 | 91.6±5.1 | 0.16 | 0.11 |

**Comunidad 100×20**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A · %≥0.6 con n≥5 | 600 | 600±0 | 212.2±10.8 | 387.8±10.8 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 5.0±0.0 | 15.1±1.5 | 15.7±2.7 | 69.8±2.3 | 0.00 | 0.11 |
| B · Wilson z=1.28 ≥0.6 | 600 | 600±0 | 140.0±12.3 | 411.8±9.1 | 48.2±5.1 | 0.0±0.0 | 0.0±0.0 | 4.7±0.1 | 4.5±1.0 | 16.3±3.3 | 86.3±2.7 | 0.40 | 0.18 |
| C · Beta(2,2) P≥0.9 | 600 | 600±0 | 52.2±4.6 | 356.9±14.7 | 0.0±0.0 | 190.9±15.4 | 0.0±0.0 | 5.4±0.0 | 0.6±0.3 | 9.7±1.4 | 95.5±2.5 | 0.10 | 0.11 |
| D · híbrida recomendada | 600 | 600±0 | 100.9±8.4 | 372.4±12.9 | 0.0±0.0 | 126.7±13.2 | 0.0±0.0 | 5.5±0.0 | 1.9±0.6 | 10.7±1.8 | 91.9±2.5 | 0.11 | 0.11 |

#### 2. Barridos de la regla D (una variable cada vez desde la recomendada 5/3, 0.6, z=1.28, máx. 15)

**Mínimo de evaluaciones — 30×10**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| min 3 | 176 | 176±2 | 43.2±6.2 | 111.6±6.4 | 0.0±0.0 | 21.3±3.9 | 0.0±0.0 | 4.1±0.1 | 5.0±2.4 | 13.1±3.7 | 86.5±5.8 | 0.26 | 0.13 |
| min 5 | 176 | 176±2 | 37.6±6.0 | 109.1±6.3 | 0.0±0.0 | 29.4±3.7 | 0.0±0.0 | 5.8±0.1 | 2.7±1.9 | 9.3±3.1 | 91.6±5.1 | 0.16 | 0.11 |
| min 10 | 176 | 176±2 | 35.0±5.1 | 103.2±6.2 | 0.0±0.0 | 37.9±3.1 | 0.0±0.0 | 10.0±0.0 | 1.8±1.3 | 6.4±2.6 | 93.9±4.1 | 0.00 | 0.10 |

**Umbral — 30×10**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| umbral 0.6 | 176 | 176±2 | 37.6±6.0 | 109.1±6.3 | 0.0±0.0 | 29.4±3.7 | 0.0±0.0 | 5.8±0.1 | 2.7±1.9 | 9.3±3.1 | 91.6±5.1 | 0.16 | 0.11 |
| umbral 0.7 | 176 | 176±2 | 26.4±6.4 | 122.2±7.7 | 0.0±0.0 | 27.5±3.3 | 0.0±0.0 | 5.5±0.1 | 1.7±1.2 | 18.8±4.4 | 92.1±5.3 | 0.14 | 0.11 |
| umbral 0.8 | 176 | 176±2 | 14.0±3.7 | 133.8±6.9 | 0.0±0.0 | 28.2±4.2 | 0.0±0.0 | 5.5±0.1 | 0.3±0.4 | 32.4±6.5 | 96.8±3.9 | 0.14 | 0.11 |

**z de Wilson — 30×10**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| z 1 | 176 | 176±2 | 41.6±7.0 | 109.5±6.4 | 0.0±0.0 | 25.0±4.2 | 0.0±0.0 | 5.7±0.1 | 3.9±2.3 | 9.7±2.8 | 89.5±5.4 | 0.14 | 0.11 |
| z 1.28 | 176 | 176±2 | 37.6±6.0 | 109.1±6.3 | 0.0±0.0 | 29.4±3.7 | 0.0±0.0 | 5.8±0.1 | 2.7±1.9 | 9.3±3.1 | 91.6±5.1 | 0.16 | 0.11 |
| z 1.64 | 176 | 176±2 | 27.7±6.1 | 96.6±5.0 | 0.0±0.0 | 51.8±4.6 | 0.0±0.0 | 5.7±0.2 | 1.8±1.1 | 5.1±2.6 | 92.0±5.1 | 0.17 | 0.11 |

**Mínimo de evaluaciones — 100×20**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| min 3 | 600 | 600±0 | 138.4±10.4 | 404.4±8.9 | 57.2±5.2 | 0.0±0.0 | 0.0±0.0 | 5.4±0.1 | 4.2±0.8 | 13.2±2.3 | 86.9±2.5 | 0.33 | 0.16 |
| min 5 | 600 | 600±0 | 100.9±8.4 | 372.4±12.9 | 0.0±0.0 | 126.7±13.2 | 0.0±0.0 | 5.5±0.0 | 1.9±0.6 | 10.7±1.8 | 91.9±2.5 | 0.11 | 0.11 |
| min 10 | 600 | 600±0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 600.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.00 | 0.11 |

**Umbral — 100×20**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| umbral 0.6 | 600 | 600±0 | 100.9±8.4 | 372.4±12.9 | 0.0±0.0 | 126.7±13.2 | 0.0±0.0 | 5.5±0.0 | 1.9±0.6 | 10.7±1.8 | 91.9±2.5 | 0.11 | 0.11 |
| umbral 0.7 | 600 | 600±0 | 67.8±8.7 | 426.5±13.0 | 0.0±0.0 | 105.8±18.0 | 0.0±0.0 | 5.3±0.1 | 1.0±0.4 | 20.5±2.9 | 94.0±2.1 | 0.13 | 0.12 |
| umbral 0.8 | 600 | 600±0 | 44.0±4.4 | 459.2±13.6 | 0.0±0.0 | 96.8±12.7 | 0.0±0.0 | 5.4±0.0 | 0.3±0.3 | 29.8±4.0 | 97.3±3.0 | 0.12 | 0.12 |

**z de Wilson — 100×20**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| z 1 | 600 | 600±0 | 122.2±12.7 | 373.9±9.8 | 0.0±0.0 | 103.8±13.7 | 0.0±0.0 | 5.5±0.0 | 3.1±0.8 | 11.0±1.7 | 89.2±2.8 | 0.11 | 0.12 |
| z 1.28 | 600 | 600±0 | 100.9±8.4 | 372.4±12.9 | 0.0±0.0 | 126.7±13.2 | 0.0±0.0 | 5.5±0.0 | 1.9±0.6 | 10.7±1.8 | 91.9±2.5 | 0.11 | 0.11 |
| z 1.64 | 600 | 600±0 | 61.2±5.6 | 325.2±10.5 | 0.0±0.0 | 213.5±9.7 | 0.0±0.0 | 5.3±0.0 | 0.9±0.3 | 6.5±1.6 | 93.8±2.1 | 0.10 | 0.12 |

**Máximo por ciclo — 100×100**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| máx. 10 | 600 | 600±0 | 110.8±10.6 | 393.2±10.1 | 96.1±9.9 | 0.0±0.0 | 0.0±0.0 | 6.5±0.1 | 2.0±0.6 | 11.0±1.5 | 92.4±2.3 | 0.15 | 0.12 |
| máx. 15 | 600 | 600±0 | 118.6±9.9 | 410.0±9.9 | 71.4±8.1 | 0.0±0.0 | 0.0±0.0 | 7.2±0.1 | 2.1±0.6 | 12.2±2.0 | 92.3±2.3 | 0.22 | 0.13 |
| máx. 20 | 600 | 600±0 | 128.9±9.6 | 421.0±11.0 | 50.1±8.3 | 0.0±0.0 | 0.0±0.0 | 7.7±0.2 | 2.3±0.7 | 13.3±2.3 | 92.5±2.6 | 0.27 | 0.15 |

**Máximo por ciclo — 20×150 (muchos Cupidos)**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| máx. 10 | 118 | 118±1 | 21.4±3.8 | 79.0±4.9 | 17.9±4.3 | 0.0±0.0 | 0.0±0.0 | 6.4±0.2 | 1.5±1.0 | 11.8±5.1 | 94.3±3.7 | 0.15 | 0.10 |
| máx. 15 | 118 | 118±1 | 22.8±4.1 | 81.9±4.4 | 13.7±3.0 | 0.0±0.0 | 0.0±0.0 | 7.1±0.3 | 2.0±1.4 | 14.1±5.6 | 93.0±4.6 | 0.22 | 0.11 |
| máx. 20 | 118 | 118±1 | 24.8±4.1 | 83.8±3.8 | 9.8±2.3 | 0.0±0.0 | 0.0±0.0 | 7.6±0.4 | 2.4±1.7 | 15.5±5.6 | 92.1±5.5 | 0.26 | 0.13 |

#### 3. Cuatro configuraciones comparadas por comunidad (Cupidos calibrados, participación regular)

**10×3**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| permisiva | 40 | 40±1 | 6.0±1.7 | 13.7±3.0 | 0.0±0.0 | 20.3±3.1 | 0.0±0.0 | 3.0±0.0 | 5.0±3.9 | 1.5±3.4 | 72.6±22.7 | 0.00 | 0.05 |
| ágil | 40 | 40±1 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 40.0±1.4 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.00 | 0.05 |
| recomendada | 40 | 40±1 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 40.0±1.4 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.00 | 0.05 |
| estricta | 40 | 40±1 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 40.0±1.4 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.00 | 0.05 |

**30×10**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| permisiva | 176 | 176±2 | 45.6±6.8 | 111.6±6.2 | 18.9±3.8 | 0.0±0.0 | 0.0±0.0 | 4.7±0.2 | 5.4±2.8 | 13.1±3.9 | 86.3±5.8 | 0.25 | 0.13 |
| ágil | 176 | 176±2 | 41.6±7.0 | 109.5±6.4 | 0.0±0.0 | 25.0±4.2 | 0.0±0.0 | 5.7±0.1 | 3.9±2.3 | 9.7±2.8 | 89.5±5.4 | 0.14 | 0.11 |
| recomendada | 176 | 176±2 | 37.6±6.0 | 109.1±6.3 | 0.0±0.0 | 29.4±3.7 | 0.0±0.0 | 5.8±0.1 | 2.7±1.9 | 9.3±3.1 | 91.6±5.1 | 0.16 | 0.11 |
| estricta | 176 | 176±2 | 22.4±5.3 | 116.8±7.4 | 0.0±0.0 | 36.8±4.1 | 0.0±0.0 | 10.0±0.0 | 0.6±0.8 | 12.9±3.1 | 96.5±4.5 | 0.00 | 0.10 |

**100×20**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| permisiva | 600 | 600±0 | 143.2±10.2 | 393.8±11.3 | 63.0±7.3 | 0.0±0.0 | 0.0±0.0 | 4.7±0.1 | 5.0±1.1 | 12.3±2.0 | 85.2±2.9 | 0.25 | 0.14 |
| ágil | 600 | 600±0 | 122.2±12.7 | 373.9±9.8 | 0.0±0.0 | 103.8±13.7 | 0.0±0.0 | 5.5±0.0 | 3.1±0.8 | 11.0±1.7 | 89.2±2.8 | 0.11 | 0.12 |
| recomendada | 600 | 600±0 | 100.9±8.4 | 372.4±12.9 | 0.0±0.0 | 126.7±13.2 | 0.0±0.0 | 5.5±0.0 | 1.9±0.6 | 10.7±1.8 | 91.9±2.5 | 0.11 | 0.11 |
| estricta | 600 | 600±0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 600.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.00 | 0.11 |

**100×100**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| permisiva | 600 | 600±0 | 139.2±10.3 | 397.5±13.2 | 63.3±9.6 | 0.0±0.0 | 0.0±0.0 | 4.7±0.1 | 4.7±0.7 | 13.1±3.3 | 85.4±2.4 | 0.25 | 0.14 |
| ágil | 600 | 600±0 | 137.8±11.8 | 419.4±9.9 | 42.8±5.8 | 0.0±0.0 | 0.0±0.0 | 6.9±0.1 | 3.1±0.8 | 14.5±2.3 | 90.5±2.4 | 0.21 | 0.13 |
| recomendada | 600 | 600±0 | 118.6±9.9 | 410.0±9.9 | 71.4±8.1 | 0.0±0.0 | 0.0±0.0 | 7.2±0.1 | 2.1±0.6 | 12.2±2.0 | 92.3±2.3 | 0.22 | 0.13 |
| estricta | 600 | 600±0 | 84.4±11.9 | 453.1±8.9 | 62.5±8.3 | 0.0±0.0 | 0.0±0.0 | 11.5±0.1 | 0.5±0.4 | 22.6±2.7 | 97.5±1.7 | 0.11 | 0.12 |

**300×5 (muchos candidatos)**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| permisiva | 1800 | 900±0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 900.0±0.0 | 900.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.50 | 0.18 |
| ágil | 1800 | 900±0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 900.0±0.0 | 900.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.50 | 0.18 |
| recomendada | 1800 | 900±0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 900.0±0.0 | 900.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.50 | 0.18 |
| estricta | 1800 | 900±0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 900.0±0.0 | 900.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.50 | 0.18 |

**20×150 (muchos Cupidos)**

| Config. | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| permisiva | 118 | 118±1 | 27.2±4.6 | 79.7±5.8 | 11.4±2.8 | 0.0±0.0 | 0.0±0.0 | 4.7±0.2 | 4.5±2.5 | 12.1±5.9 | 86.5±6.0 | 0.25 | 0.12 |
| ágil | 118 | 118±1 | 27.2±4.1 | 84.0±3.7 | 7.2±2.3 | 0.0±0.0 | 0.0±0.0 | 6.8±0.3 | 3.0±1.8 | 13.8±5.4 | 91.3±4.9 | 0.20 | 0.11 |
| recomendada | 118 | 118±1 | 22.8±4.1 | 81.9±4.4 | 13.7±3.0 | 0.0±0.0 | 0.0±0.0 | 7.1±0.3 | 2.0±1.4 | 14.1±5.6 | 93.0±4.6 | 0.22 | 0.11 |
| estricta | 118 | 118±1 | 15.9±3.2 | 91.4±4.5 | 11.0±2.3 | 0.0±0.0 | 0.0±0.0 | 11.4±0.2 | 0.5±0.6 | 26.7±7.2 | 97.3±3.4 | 0.10 | 0.10 |

#### 4. Tipos de Cupido y participación (comunidad 30×10)

**permisiva**

| Tipo | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| calibrado | 176 | 176±2 | 45.6±6.8 | 111.6±6.2 | 18.9±3.8 | 0.0±0.0 | 0.0±0.0 | 4.7±0.2 | 5.4±2.8 | 13.1±3.9 | 86.3±5.8 | 0.25 | 0.13 |
| aleatorio | 176 | 176±2 | 36.9±5.0 | 85.8±3.2 | 53.4±5.2 | 0.0±0.0 | 0.0±0.0 | 6.5±0.1 | 20.5±3.7 | 46.8±6.8 | 33.3±7.9 | 0.25 | 0.12 |
| muy positivo | 176 | 176±2 | 93.0±6.1 | 49.2±4.7 | 33.8±6.1 | 0.0±0.0 | 0.0±0.0 | 5.3±0.2 | 31.6±5.4 | 0.5±1.2 | 59.3±6.6 | 0.28 | 0.13 |
| muy negativo | 176 | 176±2 | 11.6±2.8 | 151.3±4.6 | 13.2±3.7 | 0.0±0.0 | 0.0±0.0 | 4.1±0.2 | 0.3±0.4 | 58.0±6.3 | 96.6±4.1 | 0.22 | 0.13 |
| heterogéneo | 176 | 176±2 | 42.2±9.7 | 111.0±12.1 | 22.8±4.4 | 0.0±0.0 | 0.0±0.0 | 5.1±0.3 | 5.8±3.5 | 14.7±7.8 | 83.7±7.6 | 0.26 | 0.13 |
| coordinado (20 %) | 176 | 176±2 | 46.8±5.4 | 108.8±6.7 | 20.6±4.8 | 0.0±0.0 | 0.0±0.0 | 4.9±0.2 | 6.1±2.2 | 11.3±3.4 | 84.6±4.5 | 0.26 | 0.13 |
| participación ocasional (30 %) | 176 | 176±2 | 32.0±5.9 | 64.0±9.1 | 0.0±0.0 | 80.1±8.4 | 0.0±0.0 | 3.1±0.1 | 2.9±1.7 | 3.9±3.4 | 89.2±5.7 | 0.03 | 0.10 |

**ágil**

| Tipo | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| calibrado | 176 | 176±2 | 41.6±7.0 | 109.5±6.4 | 0.0±0.0 | 25.0±4.2 | 0.0±0.0 | 5.7±0.1 | 3.9±2.3 | 9.7±2.8 | 89.5±5.4 | 0.14 | 0.11 |
| aleatorio | 176 | 176±2 | 25.4±4.7 | 79.1±3.1 | 0.0±0.0 | 71.6±4.7 | 0.0±0.0 | 6.3±0.2 | 14.5±4.2 | 41.4±4.9 | 32.6±10.1 | 0.15 | 0.11 |
| muy positivo | 176 | 176±2 | 88.2±5.4 | 43.8±4.8 | 0.0±0.0 | 44.0±4.7 | 0.0±0.0 | 5.8±0.1 | 28.1±4.3 | 0.4±1.2 | 61.8±5.8 | 0.16 | 0.11 |
| muy negativo | 176 | 176±2 | 8.1±2.2 | 150.0±3.5 | 0.0±0.0 | 18.0±2.0 | 0.0±0.0 | 5.4±0.1 | 0.1±0.3 | 55.5±4.4 | 99.1±3.1 | 0.12 | 0.11 |
| heterogéneo | 176 | 176±2 | 38.6±8.9 | 108.5±11.4 | 0.0±0.0 | 29.0±4.8 | 0.0±0.0 | 5.8±0.1 | 4.0±2.9 | 11.7±6.9 | 87.8±7.1 | 0.15 | 0.11 |
| coordinado (20 %) | 176 | 176±2 | 43.0±5.8 | 105.8±7.2 | 0.0±0.0 | 27.2±3.7 | 0.0±0.0 | 5.8±0.1 | 4.3±2.1 | 8.3±3.2 | 88.3±4.6 | 0.15 | 0.11 |
| participación ocasional (30 %) | 176 | 176±2 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 176.1±2.3 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.03 | 0.10 |

**recomendada**

| Tipo | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| calibrado | 176 | 176±2 | 37.6±6.0 | 109.1±6.3 | 0.0±0.0 | 29.4±3.7 | 0.0±0.0 | 5.8±0.1 | 2.7±1.9 | 9.3±3.1 | 91.6±5.1 | 0.16 | 0.11 |
| aleatorio | 176 | 176±2 | 17.0±4.0 | 80.2±2.2 | 0.0±0.0 | 78.9±4.7 | 0.0±0.0 | 6.4±0.2 | 9.8±3.1 | 41.4±4.8 | 31.4±11.4 | 0.14 | 0.11 |
| muy positivo | 176 | 176±2 | 80.9±6.5 | 43.7±4.7 | 0.0±0.0 | 51.5±6.6 | 0.0±0.0 | 5.9±0.1 | 22.2±4.7 | 0.4±1.2 | 67.2±6.0 | 0.17 | 0.11 |
| muy negativo | 176 | 176±2 | 5.0±2.6 | 150.0±3.3 | 0.0±0.0 | 21.1±2.4 | 0.0±0.0 | 5.4±0.1 | 0.0±0.0 | 55.5±4.9 | 100.0±0.0 | 0.12 | 0.11 |
| heterogéneo | 176 | 176±2 | 33.3±8.6 | 108.9±11.5 | 0.0±0.0 | 33.8±6.0 | 0.0±0.0 | 5.9±0.1 | 2.9±2.0 | 12.2±6.8 | 89.6±5.5 | 0.16 | 0.12 |
| coordinado (20 %) | 176 | 176±2 | 39.2±5.8 | 106.1±7.3 | 0.0±0.0 | 30.8±5.0 | 0.0±0.0 | 5.9±0.1 | 3.3±2.3 | 8.3±3.2 | 90.4±5.7 | 0.16 | 0.11 |
| participación ocasional (30 %) | 176 | 176±2 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 176.1±2.3 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.03 | 0.10 |

**estricta**

| Tipo | Parejas | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| calibrado | 176 | 176±2 | 22.4±5.3 | 116.8±7.4 | 0.0±0.0 | 36.8±4.1 | 0.0±0.0 | 10.0±0.0 | 0.6±0.8 | 12.9±3.1 | 96.5±4.5 | 0.00 | 0.10 |
| aleatorio | 176 | 176±2 | 1.8±1.2 | 105.7±4.7 | 0.0±0.0 | 68.6±4.5 | 0.0±0.0 | 10.0±0.0 | 1.2±0.9 | 59.0±3.7 | 14.6±25.9 | 0.00 | 0.10 |
| muy positivo | 176 | 176±2 | 62.1±5.6 | 59.0±6.6 | 0.0±0.0 | 55.0±7.6 | 0.0±0.0 | 10.0±0.0 | 8.7±2.5 | 0.7±0.9 | 83.4±4.3 | 0.00 | 0.10 |
| muy negativo | 176 | 176±2 | 1.2±1.5 | 155.9±3.3 | 0.0±0.0 | 19.0±2.5 | 0.0±0.0 | 10.0±0.0 | 0.0±0.0 | 65.0±5.2 | 50.0±50.0 | 0.00 | 0.10 |
| heterogéneo | 176 | 176±2 | 14.6±7.0 | 118.7±10.8 | 0.0±0.0 | 42.8±4.7 | 0.0±0.0 | 10.0±0.0 | 0.4±0.5 | 17.1±8.5 | 96.6±4.9 | 0.00 | 0.10 |
| coordinado (20 %) | 176 | 176±2 | 22.6±5.3 | 115.2±7.1 | 0.0±0.0 | 38.3±4.1 | 0.0±0.0 | 10.0±0.0 | 0.8±0.7 | 12.9±3.1 | 95.8±4.2 | 0.00 | 0.10 |
| participación ocasional (30 %) | 176 | 176±2 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 176.1±2.3 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.03 | 0.10 |

#### 5. Efecto de un grupo coordinado (20 % de los Cupidos vota siempre «fit» sobre el 10 % de las parejas, todas malas)

| Comunidad | Config. | Dianas respaldadas % (sin grupo) | Dianas respaldadas % (con grupo) | FP % (sin grupo) | FP % (con grupo) |
|---|---|---|---|---|---|
| 30×10 | permisiva | 9.0±7.7 | 14.7±12.1 | 5.4±2.8 | 6.1±2.2 |
| 30×10 | ágil | 8.1±8.7 | 12.8±12.3 | 3.9±2.3 | 4.3±2.1 |
| 30×10 | recomendada | 5.7±8.8 | 9.5±11.9 | 2.7±1.9 | 3.3±2.3 |
| 30×10 | estricta | 1.4±3.3 | 2.3±3.6 | 0.6±0.8 | 0.8±0.7 |
| 100×20 | permisiva | 5.1±1.7 | 12.5±6.0 | 5.0±1.1 | 5.8±1.1 |
| 100×20 | ágil | 3.6±2.3 | 8.2±3.8 | 3.1±0.8 | 3.6±1.0 |
| 100×20 | recomendada | 2.2±1.8 | 4.3±2.5 | 1.9±0.6 | 2.3±0.8 |
| 100×20 | estricta | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 |

#### 6. ¿Sesgo por parada temprana? (con parada vs sin parada hasta el máximo)

| Comunidad | Config. | Variante | Resp. | Asignaciones totales | Asig. hasta decidir | FP % | FN % | Prec. % | p̂ - q medio (respaldadas) |
|---|---|---|---|---|---|---|---|---|---|
| 30×10 | permisiva | con parada | 45.6±6.8 | 833±30 | 4.7±0.2 | 5.4±2.8 | 13.1±3.9 | 86.3±5.8 | 0.182 |
| 30×10 | permisiva | sin parada | 35.0±5.1 | 1761±23 | 4.7±0.2 | 1.8±1.3 | 6.4±2.6 | 93.9±4.1 | 0.082 |
| 30×10 | ágil | con parada | 41.6±7.0 | 1109±24 | 5.7±0.1 | 3.9±2.3 | 9.7±2.8 | 89.5±5.4 | 0.123 |
| 30×10 | ágil | sin parada | 35.0±5.1 | 1761±23 | 5.7±0.1 | 1.8±1.3 | 6.4±2.6 | 93.9±4.1 | 0.082 |
| 30×10 | recomendada | con parada | 37.6±6.0 | 1144±19 | 5.8±0.1 | 2.7±1.9 | 9.3±3.1 | 91.6±5.1 | 0.125 |
| 30×10 | recomendada | sin parada | 35.0±5.1 | 1761±23 | 5.8±0.1 | 1.8±1.3 | 6.4±2.6 | 93.9±4.1 | 0.082 |
| 30×10 | estricta | con parada | 22.4±5.3 | 1761±23 | 10.0±0.0 | 0.6±0.8 | 12.9±3.1 | 96.5±4.5 | 0.097 |
| 30×10 | estricta | sin parada | 22.4±5.3 | 1761±23 | 10.0±0.0 | 0.6±0.8 | 12.9±3.1 | 96.5±4.5 | 0.097 |
| 100×20 | permisiva | con parada | 143.2±10.2 | 2844±48 | 4.7±0.1 | 5.0±1.1 | 12.3±2.0 | 85.2±2.9 | 0.183 |
| 100×20 | permisiva | sin parada | 113.5±7.1 | 3600±0 | 3.7±0.0 | 2.8±0.8 | 8.9±1.9 | 89.3±3.2 | 0.117 |
| 100×20 | ágil | con parada | 122.2±12.7 | 3600±0 | 5.5±0.0 | 3.1±0.8 | 11.0±1.7 | 89.2±2.8 | 0.127 |
| 100×20 | ágil | sin parada | 113.5±7.1 | 3600±0 | 5.3±0.0 | 2.8±0.8 | 8.9±1.9 | 89.3±3.2 | 0.117 |
| 100×20 | recomendada | con parada | 100.9±8.4 | 3600±0 | 5.5±0.0 | 1.9±0.6 | 10.7±1.8 | 91.9±2.5 | 0.134 |
| 100×20 | recomendada | sin parada | 51.5±5.7 | 3600±0 | 5.2±0.0 | 0.5±0.3 | 8.9±1.9 | 95.7±2.3 | 0.150 |
| 100×20 | estricta | con parada | 0.0±0.0 | 3600±0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.000 |
| 100×20 | estricta | sin parada | 0.0±0.0 | 3600±0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.000 |

#### 7. Prioridad de asignación (`assignment_priority`; recomendada, Cupidos calibrados)

| Comunidad | Participación | Orden | Evaluadas | Resp. | No resp. | Inconcl. | En curso | Pend. | Asig. hasta decidir | FP % | FN % | Prec. % | Gini parejas | Gini cand. |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 30×10 | regular | solo `rank_for_cupid` | 176±2 | 37.6±6.0 | 109.1±6.3 | 0.0±0.0 | 29.4±3.7 | 0.0±0.0 | 5.8±0.1 | 2.7±1.9 | 9.3±3.1 | 91.6±5.1 | 0.16 | 0.11 |
| 30×10 | regular | con prioridad | 176±2 | 37.4±5.8 | 108.9±7.0 | 0.0±0.0 | 29.8±3.5 | 0.0±0.0 | 5.8±0.1 | 2.7±1.5 | 9.4±3.5 | 91.8±4.1 | 0.16 | 0.11 |
| 30×10 | occasional | solo `rank_for_cupid` | 176±2 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 176.1±2.3 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.03 | 0.10 |
| 30×10 | occasional | con prioridad | 119±2 | 8.6±4.2 | 28.9±9.3 | 0.0±0.0 | 81.6±13.1 | 57.0±0.0 | 5.0±0.0 | 0.4±0.6 | 1.3±1.5 | 94.7±7.2 | 0.35 | 0.14 |
| 100×20 | regular | solo `rank_for_cupid` | 600±0 | 100.9±8.4 | 372.4±12.9 | 0.0±0.0 | 126.7±13.2 | 0.0±0.0 | 5.5±0.0 | 1.9±0.6 | 10.7±1.8 | 91.9±2.5 | 0.11 | 0.11 |
| 100×20 | regular | con prioridad | 543±0 | 109.0±7.8 | 355.8±9.9 | 0.0±0.0 | 78.2±8.5 | 57.0±0.0 | 5.8±0.1 | 2.0±0.6 | 10.0±1.2 | 92.1±2.6 | 0.25 | 0.14 |
| 100×20 | occasional | solo `rank_for_cupid` | 600±0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 600.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.08 | 0.12 |
| 100×20 | occasional | con prioridad | 543±0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 543.0±0.0 | 57.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.0±0.0 | 0.13 | 0.13 |

#### 8. Escenarios del enunciado (Flechazos/No encajan) bajo cada configuración y preset

| Fl./No enc. | permisiva (perm) | ágil (agil) | recomendada (base) | estricta (estr) | preset default (sup-1) | preset small-community (sup-1-small) |
|---|---|---|---|---|---|---|
| 5/5 (n=10) | inconclusive [0.349, 0.651] | collecting [0.349, 0.651] | collecting [0.312, 0.688] | not_supported [0.312, 0.688] | collecting [0.312, 0.688] | inconclusive [0.349, 0.651] |
| 4/1 (n=5) | collecting [0.579, 0.921] | collecting [0.579, 0.921] | collecting [0.514, 0.938] | collecting [0.514, 0.938] | collecting [0.514, 0.938] | collecting [0.579, 0.921] |
| 3/3 (n=6) | collecting [0.311, 0.689] | collecting [0.311, 0.689] | collecting [0.268, 0.732] | collecting [0.268, 0.732] | collecting [0.268, 0.732] | collecting [0.311, 0.689] |
| 1/9 (n=10) | not_supported [0.039, 0.234] | not_supported [0.039, 0.234] | not_supported [0.030, 0.282] | not_supported [0.030, 0.282] | not_supported [0.030, 0.282] | not_supported [0.039, 0.234] |
| 15/15 (n=30) | not_supported [0.410, 0.590] | not_supported [0.410, 0.590] | inconclusive [0.386, 0.614] | not_supported [0.386, 0.614] | inconclusive [0.386, 0.614] | not_supported [0.410, 0.590] |

_CPU: 390 s._

## 4. Fórmula y ejemplos numéricos (configuración recomendada: z = 1,28)

Para `f` Flechazos de `n` evaluaciones válidas, `p̂ = f/n`:

`lower = (p̂ + z²/2n − z·√(p̂(1−p̂)/n + z²/4n²)) / (1 + z²/n)`  y  `upper` con `+z·√(…)`.

Reglas (`decide`): `supported` si `n ≥ 5 ∧ f ≥ 3 ∧ lower ≥ 0,6`; `not_supported` si `n ≥ 5 ∧ upper < 0,6`; `inconclusive` si `n ≥ 15` sin decisión; en otro caso `collecting` (`pending` con n = 0). `confidence = round(1000·lower)` (interna).

Notación Flechazos/No encajan. Con z = 1,28: z² = 1,6384.

| Caso | n | p̂ | z²/2n | z·√(…) | 1 + z²/n | lower | upper | Estado |
|---|---|---|---|---|---|---|---|---|
| 5/5 | 10 | 0,500 | 0,0819 | 0,2183 | 1,1638 | (0,5+0,0819−0,2183)/1,1638 = **0,312** | **0,688** | `collecting` (upper ≥ 0,6; faltan votos o llegar al máximo → `inconclusive` a n = 15) |
| 4/1 | 5 | 0,800 | 0,1638 | 0,2816 | 1,3277 | **0,514** | **0,938** | `collecting` (lower < 0,6; con un Flechazo más, 5/1 sigue en 0,575, y 6/1 lo respalda: 0,623) |
| 3/3 | 6 | 0,500 | 0,1365 | 0,2948 | 1,2731 | **0,268** | **0,732** | `collecting` |
| 1/9 | 10 | 0,100 | 0,0819 | 0,1465 | 1,1638 | **0,030** | (0,1+0,0819+0,1465)/1,1638 = **0,282** | `not_supported` (upper < 0,6) |
| 15/15 | 30 | 0,500 | 0,0273 | 0,1200 | 1,0546 | **0,386** | **0,614** | n = 30 supera el máximo (15): en la práctica la pareja se cierra antes como `inconclusive`; con z = 1,0 ya sería `not_supported` (upper 0,590) |

Casos que sí respaldan: 5/0 (lower 0,753), 6/1 (0,623), 3/0 solo en el preset pequeño (z = 1,0: 0,75). La tabla §3.8 muestra los cinco casos bajo todas las configuraciones y presets. «5/5» de `small-community` es `inconclusive` porque n = 10 alcanza el máximo de ese preset.

## 5. Recomendación

### Configuración inicial (preset `default`, `sup-1`)

| Parámetro | Valor |
|---|---|
| `min_evaluations` | **5** |
| `min_fits` | **3** |
| `support_threshold` | **0,6** |
| `confidence_z` | **1,28** (≈ 90 % unilateral) |
| `max_evaluations_per_cycle` | **15** (el tope por pareja del motor, `max_assignments_per_pair`, debe valer lo mismo: hoy 12) |
| `near_decision_margin` | 2 |

Motivos: (1) frente a la regla A baja el FP del ~15 % al ~2–3 %; (2) frente a B no decide con 3 votos ni concentra evaluaciones; (3) frente a C es explicable y casi igual de prudente; (4) z = 1,28 reduce un ~30 % los FP frente a z = 1,0 con FN estable y ~10 % menos respaldo; (5) 5 evaluaciones por pareja es el mínimo que, con la ordenación actual, una comunidad de ≥ 20 Cupidos resuelve en el horizonte; (6) 15 deja ~12 % de inconclusas en 100×100 (frente a 16 % con 10) y no encarece de forma notable. Ventajas: precisión ~92 %, poco FP, parámetros con significado propio. Inconvenientes: 17–21 % de las parejas siguen en curso al final del horizonte en comunidades medianas, y no decide con menos de 5 Cupidos disponibles.

### Preset `small-community` (`sup-1-small`)

`min_evaluations 3 · min_fits 2 · umbral 0,6 · z 1,0 · máx. 10 · margen 2`. Ventajas: decide con 3 Cupidos y con ~3–5 evaluaciones por pareja. Inconvenientes: FP 5 % (precisión 85–86 %), en la práctica exige unanimidad (3/0) para respaldar con n = 3, más concentración de evaluaciones y más parejas `inconclusive`; **se debe usar solo mientras haya menos de ~10 Cupidos activos** y cambiar al preset `default` al crecer (cambiar de versión recalcula los ciclos abiertos, ADR 0017 §8). No se recomienda un preset más permisivo (n mínimo 2): con 2 votos la unanimidad es poco informativa.

### Otras recomendaciones

- La **ordenación por `assigned_count`** retrasa las decisiones cuando la participación es baja; ver §2.7 (desempate, no prioridad dominante).
- Con el mínimo de 5 y menos de 5 Cupidos disponibles el sistema no decide nunca: monitorizar «parejas pendientes por falta de Cupidos» en `make evaluations-stats`.
- Revisar los parámetros con datos reales (distribución de votos, no la sintética) antes de usar el respaldo como filtro en la Fase 7; hasta entonces el respaldo es un criterio de **proponer o no proponer**, nunca una afirmación sobre las personas.

## 6. Limitaciones

- **Datos sintéticos.** La afinidad latente, los tipos de Cupido y la mezcla 30/70 son hipótesis; las tasas de FP/FN **no** se trasladan a personas reales y los umbrales «óptimos» dependen de ellas. No es evidencia con personas reales.
- **No es una probabilidad de éxito sentimental.** La afinidad latente modela «a un Cupido le parece que encajan», no que la pareja funcione; el respaldo no predice relaciones y nunca es un match.
- Generación de parejas simplificada (sin geografía, preferencias ni límites de edad reales); número de parejas por Cupido mayor que el real en comunidades pequeñas.
- Cupidos y candidatos son conjuntos disjuntos (en la app una persona puede ser ambos, aunque no evalúa sus propias parejas).
- Cada asignación se vota al instante; no se modelan caducidades, abandonos, votos invalidados ni cambios de perfil/ciclos (cubiertos por pruebas de dominio y la 6E).
- Horizonte fijo de 60 rondas; los resultados «en curso» dependen de él. Ventana de selección de 60 (el motor usa 200).
- El grupo coordinado es el caso más simple (siempre «fit» sobre dianas); no se modelan adversarios adaptativos ni cuentas falsas.
- Votos con números aleatorios comunes: variantes comparables pero no independientes entre sí; la variabilidad entre semillas está en las tablas.
