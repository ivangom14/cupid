# Simulaciones del ciclo de recomendaciones (Fase 7B)

Resultados **reales** de `python -m cupid_api.devtools.connections.simulate` (semilla base `20261219`, 3 semillas por escenario, 84 días; ≈ 11 s de CPU). Reproducible: `make connections-simulate OUT=/tmp/conexiones.md` regenera el cuerpo de la sección 3 (el análisis de la sección 2 es de redacción manual). `QUICK=1` ejecuta la versión reducida que usan las pruebas (`tests/devtools/test_connections_simulate.py`).

> **Aviso.** Todo es **sintético**: son **hipótesis de trabajo, no previsiones** ni datos sobre personas reales. La calidad de cada pareja, las tasas de aceptación y de rechazo y los hábitos de uso están inventados para poder comparar parámetros entre sí; los valores absolutos (por ejemplo «17 matches por cada 100 personas») **no se deben leer como lo que ocurrirá** en producción. Un respaldo comunitario o una recomendación **nunca son un match**: solo lo es la aceptación de ambas personas.

## 1. Método

Se usa el código **real** de dominio donde existe y se simula el resto:

- **Real:** la regla de respaldo `sup-1` (`apply_vote` de `evaluations/domain/support.py`: ≥ 5 votos válidos, ≥ 3 Flechazos, límite inferior de Wilson ≥ 0,6 con z = 1,28) y los números de la política `rec-1` (`RecommendationPolicy`: TTL, topes, tamaño de página). El orden de creación replica `generation.plan_batch` (**equilibrio de exposición**: primero la pareja cuyo miembro más expuesto tiene menos oportunidades abiertas); los topes se aplican como `generate_one` (aplazar, no descartar); la entrega usa «más respaldo primero, después las próximas a caducar».
- **Simulado (hipótesis):**
  - **Comunidad**: 300 personas y 60 Cupidos (disjuntos); cada persona se ofrece hasta 6 parejas con otras personas «compatibles» al azar (30 % de probabilidad; 5 % en *restrictivas*), máximo 30 parejas activas por persona. Sin PostGIS ni preferencias reales.
  - **Calidad latente ARTIFICIAL** `q` de cada pareja: 30 % «buenas» (Beta(6, 2)) y 70 % «flojas» (Beta(2, 6)). El motor nunca la ve; solo condiciona los votos (un Cupido vota *fit* con probabilidad `q`) y la aceptación.
  - **Cupidos**: 30 evaluaciones por semana cada uno, las parejas menos evaluadas primero, un voto por Cupido y pareja.
  - **Decisiones**: una persona acepta con probabilidad `0,35 × (0,5 + q)`, descarta con 0,40 y en otro caso lo deja pendiente hasta que caduque. Uso de la app: *diarios* (25 %, prob. 0,5 por día), *semanales* (45 %, 1/7) y *esporádicos* (30 %, 1/21); cada visita decide como mucho 5 recomendaciones.
  - **Generación** una vez al día (el bucle real corre cada minuto: es conservador). Un rechazo no cierra la oportunidad: se cierra al caducar (`declined` si había un rechazo vigente, memoria de rechazo) o al emparejarse.
  - **Atribución** (`attr-1`): cada match cuenta una conexión para cada Cupido que votó *fit* en esa pareja.
- **Escenarios** (§3): base; pocos Cupidos (15) con `sup-1` y con el preset `small-community`; pocos candidatos (30); preferencias restrictivas; usuarios solo semanales o mayoritariamente esporádicos; **topes** 5/10, 10/20 y 20/40 (pendientes/abiertas) en una comunidad **densa** (200 personas, 150 Cupidos, 15 parejas por persona, para que los topes lleguen a actuar); **TTL** 7, 14 y 30 días; aceptación baja (15 %) y alta (60 %).
- **Métricas** con denominadores separados (contrato 07 §7): parejas, oportunidades, participaciones y personas. Distribución de recomendaciones por persona: media, p90, máximo y **Gini**.

## 2. Análisis (los números salen de la §3; media de 3 semillas)

- **El cuello de botella es la capacidad de evaluación, no la distribución.** Con 15 Cupidos (450 evaluaciones/semana para 1.544 parejas) la regla `sup-1` **no respalda ninguna pareja** en 84 días, y por tanto no hay recomendaciones ni matches; con el preset `small-community` (mínimo 3 votos, TTL 21 días) se respaldan 261 parejas y hay 16,2 matches/100 personas. Es la misma conclusión de la Fase 6: cada pareja necesita ≥ `min_evaluations` Cupidos distintos con tiempo; si la comunidad es pequeña, usar el preset pequeño.
- **Los topes casi nunca actúan con una comunidad normal**: el máximo de recomendaciones recibidas por una persona es 7 (p90 = 4) frente a topes de 10/20. En la comunidad densa (media de 5,4 recomendaciones, p90 8, máximo 12) los topes 5/10 aplazan pares durante el horizonte (676 pares-día de espera, 1,2 días de retraso medio desde el respaldo) sin cambiar el número de matches de forma apreciable (88 / 84 / 86 oportunidades con match con 5/10, 10/20 y 20/40: diferencias dentro del ruido de 3 semillas). **10/20 se mantiene**: protege de acumulaciones y casi nunca retrasa; 5/10 solo se justifica si la fatiga de «Para ti» se mide como problema real.
- **El TTL es la palanca más sensible**: con 7 días hay 35 oportunidades con match, con 14 días 53 y con 30 días 75; las personas sin respuesta al cerrar bajan de 238 (7 d) a 150 (14 d) y 59 (30 d), pero a costa de que la oportunidad ocupe topes y el tiempo de vida de una recomendación sin interés sea más largo. Los usuarios *semanales* (74 matches) y *esporádicos* (28) muestran la misma dependencia: el TTL de 14 días da «dos fines de semana» a quien entra una vez por semana; con usuarios mayoritariamente esporádicos más de la mitad de las oportunidades caduca sin respuesta (157 de 331).
- **La aceptación mutua es el filtro principal** y es natural que lo sea: con aceptación del 35 % (modulada por `q`) solo el 16,3 % de las oportunidades acaba en match; con 15 % baja al 5,4 % y con 60 % sube al 41,4 %. La mayor parte de las oportunidades cierra como `declined` (alguien descartó): refleja la hipótesis de rechazo (40 %), no un fallo del motor.
- **Reparto**: Gini de recomendaciones por persona ≈ 0,36 (0,22 en la comunidad densa); p90 ≈ 4 y máximo 7: el equilibrio de exposición y los topes impiden que unas pocas personas acumulen oportunidades, aunque el Gini no es 0 porque el número de parejas respaldadas por persona ya es desigual de partida. El 11 % de las personas no recibe ninguna recomendación en el escenario base (sin parejas respaldadas).
- **Atribución**: en el escenario base el 100 % de los Cupidos acumula al menos una conexión y el Gini de conexiones por Cupido es 0,21 (máximo 11); con pocos candidatos (30) solo el 43 % de los Cupidos contribuye (Gini 0,63): con pocas parejas, la contribución se concentra.
- **Preferencias restrictivas** (5 % de compatibilidad) apenas cambian el embudo respecto a la base porque las parejas ya vienen filtradas; el efecto real de unas preferencias restrictivas es tener **menos parejas** (1.497 frente a 1.544 aquí), lo que en la Fase 5 se midió con PostGIS.

## 3. Resultados

_Semilla base 20261219; 3 semilla(s) por escenario (media); horizonte en días en cada tabla._

### 1. Embudo de parejas, oportunidades y participaciones (unidades separadas)

| Escenario | Parejas | Evaluadas | Respaldadas | Con oportunidad | En espera (topes) | Opp. matched | Opp. caducadas | Opp. declined | Opp. abiertas |
|---|---|---|---|---|---|---|---|---|---|
| base | 1544 | 1544 | 327 | 327 | 0 | 53 | 79 | 195 | 0 |
| few_cupids (15) | 1544 | 1544 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| few_cupids (15) + small-community | 1544 | 1544 | 261 | 261 | 0 | 49 | 21 | 103 | 88 |
| few_candidates (30) | 155 | 155 | 33 | 33 | 0 | 5 | 8 | 20 | 0 |
| restrictive prefs (compat 5 %) | 1497 | 1497 | 307 | 307 | 0 | 48 | 77 | 182 | 0 |
| weekly users only | 1544 | 1544 | 332 | 332 | 0 | 74 | 51 | 207 | 0 |
| sporadic-heavy users | 1544 | 1544 | 331 | 331 | 0 | 28 | 157 | 146 | 0 |
| dense, caps 5/10 | 2647 | 2647 | 545 | 545 | 0 | 88 | 123 | 334 | 0 |
| dense, caps 10/20 (default) | 2647 | 2647 | 544 | 544 | 0 | 84 | 132 | 328 | 0 |
| dense, caps 20/40 | 2647 | 2647 | 544 | 544 | 0 | 86 | 133 | 326 | 0 |
| TTL 7 d | 1544 | 1544 | 328 | 328 | 0 | 35 | 130 | 163 | 0 |
| TTL 14 d (default) | 1544 | 1544 | 327 | 327 | 0 | 53 | 79 | 195 | 0 |
| TTL 30 d | 1544 | 1544 | 325 | 325 | 0 | 75 | 32 | 217 | 0 |
| low acceptance (15 %) | 1544 | 1544 | 330 | 330 | 0 | 18 | 75 | 238 | 0 |
| high acceptance (60 %) | 1544 | 1544 | 329 | 329 | 0 | 136 | 94 | 99 | 0 |

### 2. Participaciones y personas

| Escenario | Participaciones | Interesadas | Descartadas | Sin respuesta al cerrar | Personas con rec. % | Personas con match % | Matches / 100 personas | Opp→match % |
|---|---|---|---|---|---|---|---|---|
| base | 653 | 267 | 236 | 150 | 89,0 | 28,8 | 17,6 | 16,3 |
| few_cupids (15) | 0 | 0 | 0 | 0 | 0,0 | 0,0 | 0,0 | 0,0 |
| few_cupids (15) + small-community | 522 | 225 | 209 | 43 | 84,0 | 26,8 | 16,2 | 18,8 |
| few_candidates (30) | 65 | 25 | 24 | 17 | 92,2 | 26,7 | 15,6 | 14,4 |
| restrictive prefs (compat 5 %) | 613 | 249 | 218 | 147 | 88,7 | 28,2 | 16,1 | 15,8 |
| weekly users only | 664 | 311 | 260 | 93 | 88,3 | 38,1 | 24,6 | 22,2 |
| sporadic-heavy users | 662 | 200 | 169 | 293 | 89,9 | 16,0 | 9,3 | 8,4 |
| dense, caps 5/10 | 1090 | 443 | 406 | 241 | 100,0 | 54,5 | 44,0 | 16,1 |
| dense, caps 10/20 (default) | 1089 | 434 | 396 | 258 | 99,8 | 52,0 | 41,8 | 15,4 |
| dense, caps 20/40 | 1089 | 436 | 394 | 259 | 99,7 | 53,0 | 43,0 | 15,8 |
| TTL 7 d | 657 | 224 | 194 | 238 | 88,2 | 20,3 | 11,8 | 10,7 |
| TTL 14 d (default) | 653 | 267 | 236 | 150 | 89,0 | 28,8 | 17,6 | 16,3 |
| TTL 30 d | 649 | 318 | 273 | 59 | 88,6 | 40,0 | 25,1 | 23,3 |
| low acceptance (15 %) | 661 | 152 | 305 | 204 | 90,0 | 11,0 | 5,9 | 5,4 |
| high acceptance (60 %) | 657 | 422 | 110 | 125 | 88,7 | 57,2 | 45,2 | 41,4 |

### 3. Reparto de recomendaciones por persona y tiempos

| Escenario | Recs/persona media | p90 | máx. | Gini | Pico abiertas (máx.) | Días respaldo→opp. (media) | Días opp.→match (mediana) | Pares-día aplazados |
|---|---|---|---|---|---|---|---|---|
| base | 2,18 | 4 | 7 | 0,36 | 7 | 0,0 | 5,5 | 0 |
| few_cupids (15) | 0,00 | 0 | 0 | 0,00 | 0 | 0,0 | 0,0 | 0 |
| few_cupids (15) + small-community | 1,74 | 3 | 6 | 0,40 | 6 | 0,0 | 6,2 | 0 |
| few_candidates (30) | 2,18 | 4 | 5 | 0,31 | 5 | 0,0 | 8,5 | 0 |
| restrictive prefs (compat 5 %) | 2,04 | 4 | 6 | 0,36 | 6 | 0,0 | 6,3 | 0 |
| weekly users only | 2,21 | 4 | 7 | 0,36 | 6 | 0,0 | 6,7 | 0 |
| sporadic-heavy users | 2,21 | 4 | 7 | 0,35 | 7 | 0,0 | 7,3 | 0 |
| dense, caps 5/10 | 5,45 | 8 | 11 | 0,22 | 9 | 1,2 | 5,0 | 676 |
| dense, caps 10/20 (default) | 5,44 | 8 | 12 | 0,22 | 11 | 0,0 | 5,8 | 8 |
| dense, caps 20/40 | 5,44 | 8 | 12 | 0,22 | 12 | 0,0 | 5,7 | 0 |
| TTL 7 d | 2,19 | 4 | 7 | 0,36 | 5 | 0,0 | 3,2 | 0 |
| TTL 14 d (default) | 2,18 | 4 | 7 | 0,36 | 7 | 0,0 | 5,5 | 0 |
| TTL 30 d | 2,16 | 4 | 7 | 0,36 | 7 | 0,0 | 9,0 | 0 |
| low acceptance (15 %) | 2,20 | 4 | 7 | 0,35 | 7 | 0,0 | 6,3 | 0 |
| high acceptance (60 %) | 2,19 | 4 | 7 | 0,36 | 6 | 0,0 | 4,8 | 0 |

### 4. Atribución a Cupidos

| Escenario | Cupidos | Cupidos con ≥ 1 conexión % | Gini de conexiones por Cupido | Máx. conexiones de un Cupido |
|---|---|---|---|---|
| base | 60 | 100,0 | 0,21 | 11 |
| few_cupids (15) | 15 | 0,0 | 0,00 | 0 |
| few_cupids (15) + small-community | 15 | 100,0 | 0,14 | 15 |
| few_candidates (30) | 60 | 42,8 | 0,63 | 2 |
| restrictive prefs (compat 5 %) | 60 | 98,3 | 0,24 | 10 |
| weekly users only | 60 | 100,0 | 0,19 | 14 |
| sporadic-heavy users | 60 | 92,2 | 0,31 | 7 |
| dense, caps 5/10 | 150 | 96,4 | 0,28 | 8 |
| dense, caps 10/20 (default) | 150 | 96,2 | 0,29 | 8 |
| dense, caps 20/40 | 150 | 96,4 | 0,28 | 8 |
| TTL 7 d | 60 | 97,2 | 0,29 | 8 |
| TTL 14 d (default) | 60 | 100,0 | 0,21 | 11 |
| TTL 30 d | 60 | 100,0 | 0,18 | 13 |
| low acceptance (15 %) | 60 | 86,1 | 0,38 | 6 |
| high acceptance (60 %) | 60 | 100,0 | 0,12 | 20 |

_CPU: 11 s._

## 4. Limitaciones del modelo

- La calidad `q`, las tasas de aceptación/rechazo y los hábitos de uso son **inventados** y homogéneos; en la realidad dependen de la persona, del perfil, de la hora y de lo que la app muestre.
- No hay segundos ciclos de evaluación (una pareja solo tiene una oportunidad), ni deshacer/retirar/recuperar, ni cuentas que cambian de perfil, desactivan «Busco pareja» o se eliminan (revalidaciones que cierran oportunidades).
- La generación del mundo es una simplificación de la Fase 5: sin PostGIS ni preferencias recíprocas reales; el número de parejas por persona es mayor que el de comunidades reales pequeñas.
- Las evaluaciones por semana y Cupido son constantes; los Cupidos no abandonan ni se saturan.
- Mide el **embudo agregado**; no dice nada de la experiencia ni de la satisfacción. Para cifras reales hay que usar `make connections-stats` sobre datos reales (Fase 7D/benchmarks) y revisar los parámetros con la política versionada (`rec-1`: cualquier cambio exige una versión nueva).
