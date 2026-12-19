# ADR 0019 — Oportunidades de conexión compartidas, generación híbrida y recuperable, priorización y caducidad

- Estado: aceptada (Fase 7A, 2026-12-19)
- Relacionadas: [0016](0016-motor-de-emparejamiento-hibrido-acotado.md), [0017](0017-evaluaciones-comunitarias-y-respaldo.md), [0018](0018-ciclos-de-evaluacion.md), [0020](0020-decisiones-matches-y-conexiones.md) · contrato [07](../phases/contracts/07-contract.md)

## Contexto

Cuando una pareja A–B alcanza respaldo comunitario (Fase 6), cada persona debe recibir a la otra en «Para ti» y decidir por su cuenta. Hay que representar dos decisiones independientes sobre la misma pareja, sin duplicados, sin que ninguna persona vea la decisión de la otra, y sin perder recomendaciones si el servidor se reinicia.

## Decisión

### 1. Una oportunidad compartida con dos participantes

- `connection_opportunities`: **una fila por pareja y ciclo respaldado** (`UNIQUE (pair_id, cycle)`), con los dos miembros en orden canónico (`account_low < account_high`), el estado compartido, fechas, versiones de reglas y la instantánea mínima del respaldo (`support_valid_count`, `support_fits`, versión de la política).
- `connection_participants`: **dos filas por oportunidad**, una por persona, con su decisión individual. El `id` de la participación es el **identificador público de la recomendación**: cada persona tiene su propio identificador y nunca ve el de la otra ni el de la oportunidad.
- Alternativa descartada: dos recomendaciones independientes relacionadas. Obliga a sincronizar dos estados compartidos (caducidad, invalidación, match) y abre combinaciones inconsistentes. Con una fila compartida, el bloqueo `FOR UPDATE` de esa fila serializa todo lo que afecta a la pareja.
- No se copian perfiles: el perfil se proyecta en vivo al entregar (`public_views_many`).
- **Una sola oportunidad viva por pareja de personas**: índice único parcial `(account_low, account_high) WHERE status = 'open'`.

### 2. Generación híbrida (alternativa C)

- **El estado `supported` del ciclo ya es el registro duradero**: se guarda en la misma transacción que el voto (Fase 6). No hace falta outbox para «se alcanzó el respaldo»: un reinicio no pierde nada, porque la siguiente pasada lo encuentra.
- **Distribución acotada y recuperable**:
  - el bucle de la API (mismo intervalo que el motor, 60 s) recorre `supported_pairs()` por cursor y crea oportunidades, una por transacción corta, con candado consultivo para que haya un único ejecutor;
  - **generación perezosa**: al abrir «Para ti» se generan, con tope, las oportunidades pendientes de las parejas respaldadas de **esa** persona. Así la latencia percibida es la de la petición, sin colas.
- **Reconciliación** (`make connections-reconcile`): lista las parejas respaldadas, activas y válidas sin oportunidad, y las incoherencias (bloqueos de pareja sin oportunidad, participantes huérfanos, matches sin oportunidad). Con `FIX=yes` las corrige por los servicios reales.
- Descartadas: inmediata dentro del voto (acopla `evaluations` con `connections` y alarga la transacción del voto); solo periódica (latencia de hasta un minuto incluso con la app abierta); Redis/colas (sin necesidad medida).

### 3. Requisitos para generar (todos, en vivo)

- pareja `active` y ciclo vigente `supported`;
- sin oportunidad previa para `(pareja, ciclo)` ni oportunidad abierta para esas dos personas;
- **nunca** si existe o existió un match entre ellas;
- **nunca** si alguna rechazó una oportunidad anterior de esa pareja (memoria de rechazo; ver ADR 0020);
- elegibilidad y compatibilidad recíproca de ambas (`candidate_facts_many` + `check_pair`, lo mismo que la entrega a Cupidos: cuentas activas, «Busco pareja», consentimiento, perfil completo, visibilidad, preferencias);
- autorización de seguridad (`connections.application.safety.can_connect`, punto central preparado para la Fase 8);
- topes de cada persona (punto 5). Si alguien está en su tope, la pareja se **aplaza** (no se descarta) y se reintenta en otra pasada.

Al crearla se fija `matchmaking_pairs.recommendation_lock = 'recommended'`: la pareja deja de asignarse a Cupidos y no abre ciclos nuevos mientras la oportunidad está viva (evita que los Cupidos evalúen una pareja que ya está decidiendo, y que un ciclo nuevo retire el respaldo a mitad de la decisión). El bloqueo pasa a `matched` con el match, a `declined` si la oportunidad se cierra con un rechazo, y se borra si caduca sin respuesta o se invalida sin rechazo.

### 4. Máquina de estados de la oportunidad (compartida)

| Estado | Significado | Sale hacia |
|---|---|---|
| `open` | Ambas personas pueden decidir | `matched` (las dos interesadas y revalidación correcta), `closed` |
| `matched` | Existe el match (terminal) | — |
| `closed` | Terminal, con `close_reason`: `expired`, `declined` (caducó con algún rechazo vigente), `invalidated` (falla la revalidación: elegibilidad, compatibilidad, respaldo retirado por invalidación de votos, seguridad, cuenta eliminada) | — |

Estados individuales (`connection_participants.state`): `pending` → `interested` | `declined`, con vuelta a `pending` solo por las reversiones de ADR 0020. Nunca se combinan estados imposibles: un CHECK impide `matched` sin match, y la vista para cada persona se calcula desde su participación (`pending`, `interested`, `declined`) más si la oportunidad sigue abierta. La otra participación **nunca** se devuelve.

Un rechazo **no** cierra la oportunidad antes de tiempo: si la cerrase, la otra persona vería desaparecer su recomendación y deduciría el rechazo. Se cierra al caducar (`declined`) o al invalidarse.

### 5. Priorización y límites (política `rec-1`, versionada)

| Parámetro | `default` | `small-community` |
|---|---|---|
| Recomendaciones sin decidir por persona (`max_pending_per_person`) | 10 | 10 |
| Oportunidades abiertas por persona, cualquier estado (`max_open_per_person`) | 20 | 20 |
| Entregadas por petición (`page_size`) | 5 (máx. 10) | 5 |
| Precarga de fotos en el cliente | 2 recomendaciones | 2 |
| Vida de una recomendación (`ttl_days`) | **14 días** | 21 días |
| Ventana de deshacer (`undo_window_seconds`) | 600 | 600 |

- **Orden de entrega** (solo entre las recomendaciones `pending` de la persona): se calcula de forma determinista con datos que la persona podría conocer o que no dependen de la otra:
  1. límite inferior de Wilson del respaldo de la instantánea (más respaldo primero, en bandas de 0,1 para que la afinidad no lo supere);
  2. próximas a caducar (menos de 48 h) primero dentro de la banda;
  3. número de chispas en común reales;
  4. frescura (`available_at` más reciente).
- **Nunca** entra en el orden la decisión de la otra persona, si la ha visto, ni ninguna señal derivada.
- **Equilibrio de exposición**: en cada pasada la generación ordena las parejas candidatas por `max(abiertas de A, abiertas de B)` ascendente, así quien tiene menos oportunidades recibe antes; los topes por persona impiden acumular cientos.
- **Comunidades pequeñas**: no se relaja nada. El preset `small-community` solo alarga la vida para quien entra poco. Con pocas recomendaciones, la app muestra estados vacíos honestos (ADR 0020).
- Sin boosts, reputación ni recompensas (Fases 10–11).

### 6. Caducidad

- 7 días deja poco margen a quien entra una vez por semana; 30 días mantiene aceptaciones olvidadas y bloquea oportunidades a terceros por los topes. **14 días** por defecto: dos fines de semana para responder.
- Sin cuentas atrás ni avisos de urgencia en la interfaz. La API devuelve `expiresAt` solo para la caché y el orden.
- Al caducar, la oportunidad se cierra (`expired` o `declined`) y **las aceptaciones pendientes se descartan**: no se reutilizan nunca. Una oportunidad nueva para esa pareja solo puede nacer de un **ciclo respaldado posterior** y empieza con las dos decisiones en `pending`.
- La caducidad la aplican el bucle (`expire_due`, por lotes) y la propia entrega (cierra las vencidas de la persona antes de responder).

### 7. Atribución (`attr-1`)

- Al crear la oportunidad se guardan en `connection_evidence` **referencias** a los votos válidos del ciclo que la respaldó (`contributing_evaluations`): voto, Cupido y decisión. Es una fila por Cupido y oportunidad (`UNIQUE (opportunity_id, cupid_account_id)`). No se copian datos de perfil.
- Los votos posteriores a la creación no entran. Los votos de otros ciclos u otras parejas tampoco.
- Una contribución **positiva** es un voto `fit` referenciado. La aportación a una **conexión** es una contribución positiva cuya oportunidad terminó en match.
- Las cifras se calculan con un `JOIN` a `evaluations` que exige `status = 'valid'`. Si un voto se invalida por fraude, la contribución deja de contar sin tocar nada más. Se puede reconstruir siempre.
- Un `no_fit` referenciado no es un fallo del Cupido. Se conserva como evidencia para la Fase 10.

## Consecuencias

- Toda la lógica de la pareja se serializa en la fila de la oportunidad (orden de bloqueo: oportunidad → participaciones → pareja de `matchmaking`).
- `matchmaking` y `evaluations` respetan `recommendation_lock` en la selección de parejas y en la apertura de ciclos.
- Coste acotado: la generación y la entrega trabajan por persona o por lotes con índices; nunca todos contra todos.
