# ADR 0026 — Recompensas y ventajas de visibilidad de Cupidos: catálogo pequeño sobre la reputación, ventanas acotadas y espacios «Descubrir Cupidos» con rotación

- Estado: aceptada (Fase 11, 2026-12-24) · pendiente de validación del propietario
- **Actualización R3 (2026-12-29, [ADR 0031](0031-pestana-logros-y-catalogo-rewards-2.md)):** catálogo `rewards-2` con las **mismas reglas** y nombres nuevos: «Marco de nivel» (`featured_frame`), «Temporada en Descubrir» (`level_spotlight`), «Promesa de Cupido» (`rising_spotlight`); secciones «En temporada» (`featured`) y «Promesas» (`rising`), ahora en la pestaña «Descubrir» de la clasificación de «Logros». Lo de abajo conserva los nombres originales de `rewards-1`.
- Relacionadas: [0025](0025-reputacion-niveles-insignias-y-ranking.md) (reputación, niveles, insignias, ranking), [0021](0021-seguridad-transversal-y-bloqueos.md), [0022](0022-moderacion-denuncias-medidas-y-administracion.md) · contrato [11](../phases/contracts/11-contract.md) · fase [11](../phases/11-rewards-and-visibility.md)

## Contexto

La Fase 10 calcula en el servidor la reputación de cada Cupido (interna), su nivel con histéresis y 11 insignias históricas, y ofrece una clasificación **voluntaria** con alias aleatorio. El encargo de la Fase 11 pide reconocer con beneficios reales a los Cupidos que aportan valor sin premiar el volumen, sin comprar popularidad, sin perjudicar a quien no es Cupido y sin tocar la calidad de las recomendaciones.

Auditoría (2026-12-24): la Fase 10 está implementada (`1495890`, `d23556d`) y **pendiente de validación del propietario**; la Fase 9 se dio por validada al encargar la 10. No existe ningún perfil público de Cupido fuera de la clasificación (nombre de pila, monograma, nivel, sello, insignias; sin fotos) ni ningún espacio de «descubrimiento» de Cupidos: Cupido y «Para ti» muestran **parejas candidatas**, no Cupidos. Tampoco existe economía interna, pagos ni notificaciones.

## Decisión

### 1. Dentro del módulo `reputation` (no un módulo nuevo)

Las recompensas son una consecuencia directa de la reputación: se evalúan **dentro del recálculo del Cupido** (mismo bloqueo consultivo y misma transacción que nivel e insignias), así que heredan idempotencia, congelación por medidas (Fase 8), reprocesamiento y eliminación de cuenta sin un segundo sistema de eventos. `reputation` sigue siendo el último módulo y nadie lo importa. Ficheros nuevos: `domain/rewards.py` (catálogo `rewards-1`), `domain/spotlight.py` (política `rwd-1` y selección), `application/rewards.py`, `application/spotlight.py`, `application/rewards_service.py`.

No hay una segunda puntuación: las condiciones solo usan **nivel actual** e **insignias no revocadas**, que ya resumen calidad (puntuación conservadora), resultados verificados y trayectoria.

### 2. Catálogo inicial `rewards-1` (5 recompensas)

| Id | Categoría | Tipo | Beneficio | Condición | Duración | Repetible |
|---|---|---|---|---|---|---|
| `featured_frame` Marco de Cupido destacado | Reconocimiento | Permanente | Marco alrededor del monograma en la tarjeta pública | Nivel ≥ Cupido destacado | — | No |
| `trusted_seal` Sello de confianza | Reconocimiento | Condicionada | Sello «De confianza» en la tarjeta pública | Mantener nivel ≥ Cupido de confianza | Mientras se mantenga | No |
| `level_spotlight` Cupido destacado del mes | Visibilidad | Temporal | Elegible para «Cupidos destacados» | Subir a un nivel nuevo ≥ Cupido destacado | 30 días | Una vez por nivel |
| `rising_spotlight` Nuevo Cupido con potencial | Visibilidad | Temporal | Elegible para «Nuevos Cupidos con potencial» | Insignia «Buen ojo» con nivel ≤ Cupido destacado | 14 días | No |
| `sustained_quality` Calidad sostenida | Hito | Permanente | Cinta «Calidad sostenida» en la tarjeta pública | Insignias «Trayectoria» y «Cupido certero» | — | No |

Complementan las insignias (que son el *logro*): la recompensa es el *beneficio* visible o de visibilidad. Ninguna se puede comprar, transferir, regalar ni canjear; no hay monedas, puntos, créditos ni saldo (§7).

Añadir una recompensa = una entrada en `CATALOG` (id estable nuevo, categoría, tipo, beneficio, icono, textos, requisitos); `validate_catalog` comprueba coherencia (temporal ⇔ duración, insignias existentes, beneficio público ⇔ no visibilidad). Cambiar condiciones exige versión nueva del catálogo.

### 3. Ciclo de vida y estados

Solo se guarda la **concesión** (`reputation_rewards`, una fila por `(cupid, recompensa, ocurrencia)` con `UNIQUE`); el estado se calcula al leer:

- `locked` (requisitos sin cumplir) → `available` (cumplidos; la concede el siguiente recálculo, ≤ 60 s) → `unlocked` (permanente) o `active` (temporal en curso, o condicionada con su nivel vigente);
- `inactive`: condicionada cuyo nivel ya no se sostiene (vuelve sola al recuperarlo); `paused`: la cuenta tiene una medida que impide evaluar (Fase 8); `expired`: ventana temporal terminada; `revoked`: retirada trazable, nunca se vuelve a conceder automáticamente.

**Temporales** (UTC): empiezan al concederse y terminan a `starts_at + duración`. La ventana **no se pausa** ni se alarga (ni por una medida ni por acumulación). Una ocurrencia nueva mientras otra está activa crea su propia ventana: la elegibilidad es la unión, nunca la suma (dos ventanas no duplican la exposición). `level_spotlight` se concede solo para el **nivel actual** (`level-N`): saltar dos niveles da una ventana; perder y recuperar un nivel no da ninguna (sin «granjear» oscilaciones). La caducidad no depende de abrir la app: la lectura compara `ends_at` con `now` en vivo y el bucle marca `expired_at` y lo registra en el ledger.

### 4. Cambios de nivel, reputación, fraude y cuenta

| Situación | Permanentes | Condicionadas | Temporales |
|---|---|---|---|
| Sube de nivel | Se conceden las nuevas | Se activan | Nueva ventana si es un nivel nuevo ≥ 3 |
| Baja de nivel (tras la histéresis de 14 días) | Se conservan | `inactive` | Siguen hasta su fin |
| Medida que impide evaluar / suspensión | `paused` (ocultas en lo público) | `paused` | Corre el reloj; fuera de los espacios |
| Insignia revocada por fraude | Se revocan las que dependen de ella (`badge_revoked`) | ídem | ídem |
| Fraude confirmado (operador) | `make rewards-revoke … REASON=fraud_confirmed` | ídem | ídem |
| Tras una revocación por fraude | 90 días sin concesiones nuevas (`fraud_cooldown_days`) | | |
| Eliminación de cuenta | Se borran (FK `ON DELETE CASCADE` + `purge_cupid`); el ledger conserva solo ids y códigos hasta su retención | | |

Una variación puntual de puntuación nunca revoca nada. Al Cupido solo se le muestra un motivo general de revocación (`integrity_review` o `technical_error`), sin detalles de seguridad.

### 5. Visibilidad: «Descubrir Cupidos», separada de la compatibilidad

**Qué se descarta:** cualquier ventaja dentro del motor de emparejamiento, Cupido, «Para ti», el orden del ranking, las preferencias de otros usuarios o la elegibilidad. Un Cupido no es un candidato por ser Cupido: su visibilidad como Cupido no tiene relación con la compatibilidad, y mezclarla con las parejas candidatas haría que la reputación comprara oportunidades sentimentales. Tampoco se construye un perfil social de Cupido nuevo ni mensajes a Cupidos.

**Qué se hace:** un espacio nuevo, **«Descubrir Cupidos»**, dentro de la pestaña «Ranking» (mismo público: cuentas con rol Cupido), con dos secciones:

- «Cupidos destacados» (`featured`, 8 huecos): Cupidos con `level_spotlight` activa;
- «Nuevos Cupidos con potencial» (`rising`, 4 huecos): Cupidos con `rising_spotlight` activa.

Muestra la **tarjeta pública** que ya existía (nombre de pila, monograma, nivel, sello, insignias destacadas) y las marcas de reconocimiento; **sin fotos**, sin apellidos, edad, ciudad ni cifras. Tocarla abre el perfil público (`GET /cupid/public/{handle}`).

**Voluntario:** aparecer exige un consentimiento propio, «Aparecer en Descubrir Cupidos» (`spotlight_opt_in`, falso por defecto, revocable al momento), distinto del de la clasificación (audiencias y finalidades distintas). Ambos comparten el alias aleatorio: pasar de ninguna presencia pública a alguna rota el alias.

**Control de exposición** (política `rwd-1`, `domain/spotlight.py`):

- ejecuciones materializadas cada 6 h (`reputation_spotlight_runs/entries`), con bloqueo consultivo; todos ven la misma ejecución, en un orden estable **por espectador** (el primer hueco rota);
- rotación: primero quien nunca apareció y después quien apareció hace más tiempo; desempate por hash del alias y la ejecución;
- tope de 7 apariciones por Cupido en 7 días (≈ 25 % de las ejecuciones), nunca dos ejecuciones seguidas si hay otros esperando, como máximo la mitad de los huecos de «destacados» para un mismo nivel mientras haya otros niveles esperando (sin dejar huecos vacíos), y una sola sección por ejecución;
- la recompensa da **elegibilidad**, no una aparición garantizada; con más candidatos que huecos, el turno llega por rotación.

Las entradas de cada ejecución son el **historial de exposición** (quién apareció, cuándo y en qué sección); no se registra quién vio a quién. Se conservan 35 días (el tope semanal lee los últimos 7).

**Filtro en vivo** al leer (como el ranking): mismo alias, consentimiento vigente, recompensa de visibilidad todavía activa y no revocada, no congelado ni «en revisión», sin restricción que niegue `evaluate`, cuenta activa con rol Cupido y perfil de Cupido completo, y **sin bloqueo en ningún sentido** con quien mira (la Fase 8 sigue siendo la autoridad). Quien mira no se ve a sí mismo en la lista.

### 6. Celebración de desbloqueos

Cada concesión tiene `seen_at`. `GET /cupid/rewards` devuelve las no vistas (no revocadas, vigentes y de los últimos 30 días) y la app muestra una confirmación sobria **una vez**, solo en «Ranking» o en el centro de recompensas (nunca durante una votación, una decisión o el chat); `PUT /cupid/rewards/seen` la marca (idempotente; ids ajenos se ignoran sin revelar nada). Las notificaciones push son de la Fase 12.

### 7. Economía interna: fuera de alcance

No hay monedas, «Flechas», créditos, saldo, compras, transferencias, regalos ni mercados. El ROADMAP mencionaba «Flechas»: se aplazan porque una moneda exige reglas de emisión, caducidad, antifraude y, si alguna vez tuviera precio, obligaciones de consumo y pagos, y no aporta nada que las recompensas por calidad no den ya. Si se retoman, requerirán un ADR propio y aprobación expresa.

### 8. API (`/api/v1/cupid`, rol Cupido, identidad solo del token)

`GET /rewards` (catálogo con estado, requisitos, concesión vigente, contadores, siguiente recompensa, celebraciones y estado de «Descubrir»), `GET /rewards/{rewardId}` (detalle con todas mis concesiones), `GET /rewards/history?cursor&limit` (paginado), `PUT /rewards/seen`, `PUT /spotlight-participation`, `GET /discover` (listas acotadas por la política: sin paginación), `GET /public/{handle}` (tarjeta pública por ranking **o** por «Descubrir», 404 uniforme). Ninguna ruta acepta ids de cuenta, estados, fechas ni huecos del cliente; no existe ruta para concederse nada. Las operaciones administrativas (revocar, reconstruir, estadísticas) son **solo CLI**.

### 9. Privacidad

| Dato | Interno (elegibilidad) | Propio Cupido | Público (solo con consentimiento) | Distribución de exposición |
|---|---|---|---|---|
| Puntuación, anomalías, motivo exacto de revocación | ✓ | — | — | — |
| Nivel, insignias | ✓ | ✓ | ✓ | nivel (diversidad) |
| Recompensas, fechas, estados | ✓ | ✓ | solo marcas vigentes | recompensa de visibilidad activa |
| Historial de exposición | ✓ (CLI, agregados) | «Apareces ahora en …» | — | ✓ |
| Nombre de pila | — | — | ✓ | — |

Nunca: conversaciones, feedback, quién rechazó, denuncias, preferencias, fotos ni datos que permitan deducir relaciones. Ninguna ventaja salta un bloqueo. Base jurídica e información al usuario: **pendientes de revisión jurídica**.

## Consecuencias

- Coste acotado: la concesión se evalúa solo en el recálculo de cada Cupido (no en cada petición); la caducidad es una actualización por índice parcial; «Descubrir» lee una ejecución materializada (≤ 12 entradas) con el filtro en vivo; el historial pagina por cursor.
- Sin infraestructura nueva (PostgreSQL y el bucle existente).
- Riesgos residuales: con muy pocos Cupidos con visibilidad, aparecer en «Descubrir» revela que alguien subió de nivel recientemente (dato que ya es público para quien consiente); un anillo de cuentas falsas que alcance niveles altos obtendría visibilidad (lo limitan la Fase 10, el enfriamiento por fraude y la revocación por CLI).
- Alternativas descartadas: impulsos dentro del motor o de «Para ti» (alteran la compatibilidad), monedas/créditos (economía innecesaria), perfil social de Cupido con fotos (atractivo), exposición sin tope o por pago, un módulo `rewards` separado (duplicaría bloqueo, cola y ciclo de vida de `reputation`).
