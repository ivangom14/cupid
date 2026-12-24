# ADR 0025 — Reputación de Cupidos: señales verificables, puntuación conservadora, niveles con histéresis, insignias y ranking voluntario

- Estado: aceptada (Fase 10, 2026-12-23) · pendiente de validación del propietario
- Relacionadas: [0017](0017-evaluaciones-comunitarias-y-respaldo.md), [0019](0019-oportunidades-de-conexion-y-recomendaciones.md) (atribución `attr-1`), [0020](0020-decisiones-matches-y-conexiones.md) («Mi impacto»), [0021](0021-seguridad-transversal-y-bloqueos.md), [0022](0022-moderacion-denuncias-medidas-y-administracion.md), [0024](0024-chat-privado-y-tiempo-real.md) · contrato [10](../phases/contracts/10-contract.md) · fase [10](../phases/10-ranking-levels-badges.md)

## Contexto

Desde la Fase 7, cada oportunidad de conexión guarda en `connection_evidence` referencias a los votos válidos que la respaldaron (`attr-1`), y «Mi impacto» muestra agregados propios. Desde la Fase 9 existe un chat por match. Falta reconocer a los Cupidos que **aciertan**, sin convertir cupii en una competición de actividad ni filtrar nada privado de las parejas recomendadas.

Datos reales disponibles (auditoría 2026-12-23):

| Dato | Fuente | Fiabilidad | Manipulable por |
|---|---|---|---|
| Voto `fit` válido referenciado | `connection_evidence` ⨝ `evaluations.status='valid'` | Alta (idempotente, invalidable por fraude) | Multicuentas que votan (ya mitigado en la Fase 6) |
| Aceptación mutua (match) | `connection_opportunities.status='matched'` | **Muy alta**: dos personas distintas eligen | Cuentas falsas que se aceptan entre sí |
| Oportunidad cerrada sin match | `status='closed'` + `close_reason` + estado de participaciones | Alta | — |
| Conversación recíproca | existe mensaje del lado `low` **y** del `high` en `chat_messages` | Alta como hecho, sin contenido | Las mismas cuentas falsas |
| Feedback voluntario | **no existía**: se crea (§2.3) | Baja-media | Las dos personas del match |
| Restricciones/suspensión | `safety.application.policy` | Alta | — |

No existen señales de dispositivo ni de IP por persona (privacidad): la detección de multicuentas se basa en la estructura de las relaciones (§4).

## Decisión

### 1. Módulo `reputation` y dependencias

`reputation` es el último módulo: lee a los demás solo por fachadas `application/reputation_facts.py` (connections, chat, evaluations, profiles) y la política de `safety`; **nadie lo importa**. No duplica responsabilidades: no crea votos, oportunidades, matches ni mensajes; el único dato propio que recoge de personas es el feedback voluntario.

### 2. Señales y valor de cada resultado

Unidad: una **contribución positiva** = un voto `fit` válido referenciado por `attr-1` (exactamente lo que «Mi impacto» llama «recomendación»). Los votos `no_fit` **nunca** cuentan (ni a favor ni en contra: no se penaliza votar «No encajan», ADR 0017).

| Resultado de la oportunidad | Clasificación | Valor |
|---|---|---|
| Abierta | pendiente | no cuenta todavía |
| Match (aceptación mutua) | acierto | 0,60 base |
| … + ambos escribieron en el chat | acierto | +0,25 |
| … + cada persona que respondió «Sí, tenía sentido» | acierto | +0,075 por persona (máx. 1,0 en total) |
| Cerrada por rechazo o caducidad con alguna decisión | fallo | 0 (nunca negativo) |
| Cerrada por invalidación (bloqueo, consentimiento, eliminación) o caducada sin que nadie decidiera | neutral | no cuenta |

Justificación de los coeficientes: la aceptación mutua es la señal más fuerte y verificable (dos personas distintas eligen), por eso se lleva la mayor parte; la conversación recíproca confirma que la conexión fue a más, pero depende de la conducta posterior de la pareja (peso medio); el feedback es el más subjetivo y manipulable (peso menor). Un acierto vale como mínimo 0,60, así que **no tener conversación ni feedback nunca convierte un acierto en fallo** y nadie es penalizado por no continuar una conversación. El estado posterior del match (terminado, bloqueado) **no** cambia el valor: si lo hiciera, la diferencia revelaría al Cupido un bloqueo o una medida de seguridad.

### 2.1 Puntuación conservadora (interna)

Sea `n` el número de resultados contados (aciertos + fallos) y `S` la suma de valores. Posterior Beta con previa débil: `a = 1 + S`, `b = 4 + n − S` (media previa 0,20; fuerza equivalente a 5 recomendaciones). Puntuación:

```
score = max(0, a/(a+b) − 1,28 · sqrt(a·b / ((a+b)²·(a+b+1))))
```

Es el límite inferior aproximado del percentil 10. Propiedades:

- **Cupidos nuevos**: sin historial, `score = 0` («En construcción»); un único acierto no da una reputación extraordinaria (0,085) y un mal comienzo no condena (5 fallos y luego 4 aciertos → 0,12).
- **Calidad frente a volumen**: 200 resultados con 20 matches puntúan 0,047; 15 con 9 matches, 0,301. Votar más solo añade fallos si no se acierta.
- **Sin decaimiento temporal**: la inactividad nunca baja a nadie.
- La puntuación **nunca** se muestra: el usuario ve su nivel, un sello cualitativo y requisitos.

Ejemplos reales (`domain/scoring.py`, `rep-1`):

| Trayectoria | S / n | Media | score | Sello | Nivel objetivo |
|---|---|---|---|---|---|
| Nueva (sin historial) | 0,00 / 0 | 0,200 | 0,000 | En construcción | Nuevo Cupido |
| 1 recomendación, 1 match con conversación | 0,85 / 1 | 0,308 | 0,085 | En construcción | Nuevo Cupido |
| 5 resultados, 0 matches | 0,00 / 5 | 0,100 | 0,000 | En construcción | Cupido en prácticas |
| 10 resultados, 4 matches (2 meses) | 2,90 / 10 | 0,260 | 0,120 | Buena | Cupido destacado |
| 20 resultados, 8 matches, 3 conv., 3 meses | 5,55 / 20 | 0,262 | 0,152 | Alta | Cupido experto |
| 40 resultados, 14 matches, 8 conv., 6 meses | 11,60 / 40 | 0,280 | 0,195 | Muy alta | Cupido de confianza |
| 15 resultados, 9 matches, 6 conv., 3 meses | 7,80 / 15 | 0,440 | 0,301 | Excelente | Cupido experto (le falta trayectoria) |
| 200 resultados, 20 matches (volumen) | 13,25 / 200 | 0,070 | 0,047 | En construcción | Cupido en prácticas |

### 2.2 Política versionada `rep-1`

Todos los coeficientes y umbrales están en `reputation/domain/policy.py` (y las condiciones de insignias en `domain/badges.py`). Cambiar cualquier valor exige una versión nueva, que se guarda en cada fila de reputación, entrada del ledger y ejecución del ranking.

### 2.3 Feedback voluntario

- Una pregunta en el detalle de la conexión: «¿Te pareció una buena recomendación?» → «Sí, tenía sentido» / «No mucho». Privada, opcional, editable.
- Una fila por (match, lado) (`reputation_feedback`): reenviar no acumula. Sin ids de cuenta (lado, como el chat).
- Solo suma: «No mucho» no resta nada, porque una mala experiencia personal no es una mala actuación del Cupido.
- Separado de denuncias y bloqueos (rutas, tablas y textos distintos). Nunca se muestra a nadie individualmente; solo entra en la puntuación y en la insignia «Bien valorado» (umbral ≥ 3, sin contador visible).

### 3. Niveles (con histéresis)

| Nivel | Recomendaciones | Conexiones | Meses con conexiones | Calidad (interna) | Conversaciones recíprocas |
|---|---|---|---|---|---|
| 1 Nuevo Cupido | — | — | — | — | — |
| 2 Cupido en prácticas | 3 | — | — | — | — |
| 3 Cupido destacado | 5 | 2 | — | ≥ 0,10 | — |
| 4 Cupido experto | 10 | 4 | 2 | ≥ 0,15 | — |
| 5 Cupido de confianza | 20 | 8 | 3 | ≥ 0,19 | 3 |
| 6 Cupido referente | 40 | 15 | 6 | ≥ 0,23 | 8 |

- Acumulativos; el nivel objetivo es el más alto con todos los requisitos cumplidos.
- **Ascenso inmediato.** **Descenso** solo si el nivel actual deja de sostenerse (requisito incumplido o calidad por debajo del umbral − 0,02) durante **14 días seguidos**; una recuperación dentro del plazo reinicia el contador. Nunca por inactividad.
- Los requisitos `quality` y `conversations` se muestran solo como «cumplido/pendiente» (privacidad §6); la barra de progreso va en pasos del 5 %.
- Cambiar umbrales reajusta a todos en el siguiente recálculo, sin tocar cuentas a mano.

### 4. Antiabuso

- **Sin puntos por acción**: votar, dar Flechazos o escribir mensajes no suma nada por sí mismo; la automatización no obtiene beneficio y los límites de frecuencia de las Fases 6 y 9 siguen aplicándose.
- **Idempotencia estructural**: la reputación es una función pura de los datos de origen; una misma relación o evento no puede sumar dos veces (un match por pareja para siempre; una evidencia por Cupid y oportunidad; un feedback por lado).
- **Reglas de neutralización** (`apply_abuse_rules`), deterministas y auditadas como anomalías:
  - `close_contact`: el Cupid tiene o tuvo un match con una de las personas recomendadas (multicuenta o círculo cercano);
  - `reciprocal_credit`: una persona recomendada, como Cupido, tiene un acierto en un match del propio Cupid (votos coordinados «yo te recomiendo, tú me recomiendas»);
  - `person_concentration`: más de 2 aciertos alrededor de la misma persona (matches artificiales en torno a una cuenta).
- Las anomalías **no sancionan**: la contribución pasa a neutral y, con 3 o más abiertas, el Cupid queda fuera del ranking «en revisión» hasta que un operador las descarte (`make reputation-dismiss-anomaly`). Cualquier medida la decide moderación (Fase 8).
- **Fase 8**: un Cupid con `evaluate` denegado (restricción o suspensión) queda **congelado** (no gana ni pierde, sin insignias nuevas, fuera del ranking), también en el procesamiento asíncrono. Los votos invalidados por fraude dejan de contar (`JOIN status='valid'`); si con ello una insignia deja de cumplirse **y el fraude es la causa** (contando esos votos seguiría cumpliéndose), se revoca automáticamente (`fraud_recalculation`); si dejó de cumplirse por otro motivo, se conserva como histórico (revisión C-05). Una insignia revocada no se vuelve a conceder por un reintento.
- Riesgo residual documentado: un anillo grande de cuentas falsas sin relación directa entre sí y con matches reales entre ellas no es detectable sin señales de dispositivo; lo limitan la validación de la Fase 6, los topes de exposición, el requisito de meses distintos y la revisión humana.

### 5. Insignias (`badges-1`)

Catálogo en código (`domain/badges.py`), un único fichero para añadir insignias: id estable, categoría, icono, nombre, descripción, condiciones generales y requisitos sobre métricas del backend. Concesión una sola vez (`UNIQUE (cupid, insignia)`), con fecha, versión del catálogo y de la política. Las concedidas se **conservan** aunque cambien los umbrales; solo una revocación trazable (operador por CLI con motivo, o la automática por fraude) las retira. Ninguna depende del contenido del chat ni de la actividad bruta.

| Id | Categoría | Condición |
|---|---|---|
| `first_connection` Primera conexión | Experiencia | 1 conexión |
| `five_connections` Cinco conexiones | Experiencia | 5 conexiones |
| `ten_connections` Hito de trayectoria | Experiencia | 10 conexiones y calidad ≥ 0,10 |
| `good_eye` Buen ojo | Calidad | 2 conexiones entre las 5 primeras recomendaciones con resultado |
| `sharp` Cupido certero | Calidad | calidad ≥ 0,15 con ≥ 10 resultados |
| `connector` Conector | Calidad | 3 conexiones con conversación recíproca |
| `well_received` Bien valorado | Calidad | 3 conexiones con «Sí» de ambas personas |
| `excellent_judgement` Excelente criterio | Calidad | calidad ≥ 0,23 con ≥ 30 resultados |
| `steady` Constancia | Constancia | conexiones en 3 meses distintos |
| `reliable` Fiable | Constancia | conexiones en 6 meses distintos y calidad ≥ 0,15 |
| `trajectory` Trayectoria | Constancia | nivel Cupido destacado o superior durante 90 días seguidos |

### 6. Ranking

- **Voluntario y revocable** (ROADMAP: «entre quienes lo activen»): `ranking_opt_in` es falso por defecto. Al darse de alta se genera un **handle aleatorio nuevo**; al darse de baja desaparece al momento de la clasificación vigente.
- **Elegibilidad**: opt-in, nivel ≥ Cupido destacado, ≥ 10 resultados contados, no congelado, no en revisión, cuenta activa con rol Cupido y sin restricción que niegue `evaluate` (comprobado al construir y otra vez **en vivo** al leer).
- **Orden**: banda de calidad de 0,02 (descendente) → quien alcanzó antes esa banda (estabilidad) → hash estable del handle. Misma banda ⇒ **misma posición** (1, 2, 2, 4). No usa número de votos, Flechazos, recomendaciones ni mensajes.
- **Sin clasificación artificial**: con menos de 5 elegibles no hay ranking («aún no hay suficientes Cupidos»).
- **Actualización**: ejecuciones materializadas (`reputation_ranking_runs/entries`) cada 60 min, con bloqueo consultivo; la lectura pagina por cursor sobre la última ejecución (consistente entre páginas). Evolución de posición frente a la ejecución de hace ~7 días. Se conservan la última y una por día (35 días).
- **Ámbito**: solo general. Ni ciudad, ni género, ni edad: no hay justificación de producto y aumentaría la reidentificación (el diseño admite ámbitos futuros añadiendo una columna `scope` a las ejecuciones).
- **Identidad pública**: nombre de pila, monograma, nivel, sello e insignias destacadas. **Sin fotos**: la foto es un dato del perfil sentimental y mostrarla convertiría la clasificación en una de atractivo.

### 7. Procesamiento

- **Cola de recálculo** `reputation_dirty` (una fila por Cupid, `ON CONFLICT DO NOTHING`) alimentada por:
  - `connection_events` (outbox existente de la Fase 7) leído con un cursor que avanza **en la misma transacción** que inserta en la cola: un reintento solo repite inserciones idempotentes; un evento confirmado fuera de orden respecto al cursor puede saltarse en la captura, pero lo recoge el barrido diario (≤ 24 h; revisión C-04);
  - actividad del chat (`last_message_at`) e invalidaciones de votos (`invalidated_at`) con cursores de marca de tiempo;
  - el feedback, en la misma transacción que lo guarda;
  - el oyente de eliminación de cuenta (antes de que connections borre las oportunidades);
  - un barrido diario de seguridad (plazos de histéresis, «Trayectoria», cambios no capturados);
  - las restricciones de la Fase 8 encolan al Cupido al aplicarse, levantarse o caducar (oyente de `safety`, revisión C-09).
- Leer la reputación solo recalcula en línea si no hay fila, cambia la congelación o la versión de política/catálogo; lo encolado espera al proceso asíncrono (recálculo diferido, revisión C-06).
- El cursor de la clasificación queda ligado a la ejecución con la que empezó; se conservan las ejecuciones de las últimas 24 h y, si la suya se purgó, responde 422 y la app empieza de nuevo (revisión C-03). `total` no descuenta los bloqueos de quien mira (C-15).
- **Recálculo** por Cupid con bloqueo consultivo transaccional, desde los datos de origen (función pura): duplicados, reintentos, reprocesos y cambios posteriores de estado son inocuos. Un fallo en un Cupid no bloquea la cola.
- No hace falta un outbox nuevo ni Redis/colas: PostgreSQL y el bucle en proceso bastan para el volumen actual (como las Fases 5–9).
- El propio usuario ve un recálculo en línea si su fila no existe o está en la cola (frescura sin recalcular a todos en cada pantalla).

### 8. Auditoría

`reputation_ledger` solo inserción (trigger que impide `UPDATE`; borrado solo por retención de 730 días): cambios de sello/banda, nivel, concesiones y revocaciones de insignias, altas/bajas/retenciones del ranking, congelaciones, anomalías y reprocesos, con actor (`system` o `cli:…`) y versión de la política. Sin PII, sin la puntuación exacta, sin ids de otras personas.

### 9. Privacidad

| Dato | Interno | Solo el propio Cupido | Perfil público / ranking |
|---|---|---|---|
| Puntuación exacta, media, bandas | ✓ | — | — |
| Votos, parejas, personas recomendadas, decisiones, feedback individual | ✓ | — | — |
| Conversaciones recíprocas y feedback (cuentas) | ✓ | solo «cumplido/pendiente» (umbral ≥ 3) | — |
| Recomendaciones, conexiones, meses con conexiones | ✓ | ✓ (como «Mi impacto») | — |
| Nivel, sello, insignias | ✓ | ✓ | ✓ solo si participa en el ranking |
| Nombre de pila | — | — | ✓ solo si participa |
| Posición y su evolución | ✓ | ✓ | ✓ solo si participa |

- Nunca se muestran conversaciones, contenido, quién rechazó, motivos de denuncia, datos del perfil sentimental ni nada que permita reconstruir relaciones. La API nunca devuelve ids de cuenta (handles aleatorios).
- Riesgo residual: un Cupido con muy pocas recomendaciones puede deducir que una pareja concreta conectó (ya ocurría con «Mi impacto», Fase 7); los requisitos de conversaciones y feedback solo se revelan con umbral ≥ 3 y sin contador, y el recálculo es diferido.
- Base jurídica, información en la política de privacidad y evaluación de impacto: **pendientes de revisión jurídica** (el ranking es voluntario y revocable; la reputación interna puede requerir información específica al usuario).

## Consecuencias

- Fase 11 puede consumir nivel, insignias y reputación interna (por `reputation.application`), sin que esta fase conceda ninguna ventaja, recompensa ni visibilidad.
- Coste acotado: recálculo por Cupid proporcional a sus contribuciones (consultas set-based), ranking materializado por hora, lecturas paginadas con índices.
- Alternativas descartadas: puntos por acción (premian volumen), Wilson sin previa (un acierto único quedaría muy arriba), decaimiento temporal (castiga la inactividad), ranking obligatorio (privacidad), fotos en el ranking (atractivo), Redis/colas (sin necesidad medida).
