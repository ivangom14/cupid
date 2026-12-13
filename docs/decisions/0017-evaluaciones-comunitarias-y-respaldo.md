# ADR 0017 — Evaluaciones comunitarias: registro idempotente, agregados transaccionales y respaldo híbrido (Wilson)

- Estado: aceptada (Fase 6A, 2026-12-12); parámetros iniciales confirmados por las simulaciones de la 6C ([simulations](../evaluations/simulations.md))
- Relacionadas: [0004](0004-postgresql-fuente-de-verdad.md), [0013](0013-identidad-integrada-en-el-backend.md), [0016](0016-motor-de-emparejamiento-hibrido-acotado.md), [0018](0018-ciclos-de-evaluacion.md) · contrato [06](../phases/contracts/06-contract.md)

## Contexto

La Fase 5 asigna parejas candidatas a Cupidos sin votos. La Fase 6 registra el voto binario de cada Cupido (`fit` = «¡Flechazo!», `no_fit` = «No encajan»), lo agrega por pareja y decide cuándo una pareja tiene **respaldo comunitario** suficiente para que la Fase 7 la proponga a sus candidatos. Tres decisiones distintas: el **algoritmo** decide si dos personas *pueden* ser pareja (preferencias recíprocas), los **Cupidos** opinan si *podrían encajar* y los **candidatos** deciden si quieren conocerse (Fase 7). Un Flechazo nunca es un match, ni lo es una pareja con mucho respaldo.

## Decisión

1. **Módulo `evaluations`** dentro del monolito. Depende solo de `matchmaking.application` (autorización de la asignación, cierre `completed`, estado de evaluación de la pareja, consultas de parejas), de `profiles.application` (huella de presentación, [0018](0018-ciclos-de-evaluacion.md)) y de `core`. `matchmaking` **no** importa `evaluations`: el estado que necesita para asignar (`evaluation_cycle`, `evaluation_open`, `evaluation_priority`) vive en `matchmaking_pairs` y lo escribe `evaluations` a través de una función de aplicación de `matchmaking`. Así no hay ciclo de dependencias.
2. **Voto inmutable.** Tabla `evaluations` con un voto por fila: id estable, Cupido, pareja, asignación, ciclo, decisión, `operation_id`, fecha UTC, versiones de política y de ciclo, estado de validez (`valid`/`invalidated` + motivo). Sin motivos, comentarios ni puntuaciones. La API no ofrece cambiar ni borrar un voto (**sin deshacer encubierto**); solo las operaciones autorizadas de [§Invalidación](#invalidación) cambian su validez.
3. **Integridad en PostgreSQL**, no en el cliente:
   - `UNIQUE (cupid_account_id, operation_id)`: idempotencia.
   - `UNIQUE (pair_id, cupid_account_id, cycle)`: un voto por Cupido, pareja y ciclo (válido o no: un voto invalidado no se puede «repetir»).
   - `UNIQUE (assignment_id)`: una asignación, un voto.
   - Clave foránea compuesta `(assignment_id, pair_id, cupid_account_id, cycle)` → asignación: el voto pertenece a esa asignación de ese Cupido, esa pareja y ese ciclo.
   - Clave foránea compuesta `(pair_id, member_low, member_high)` → pareja y `CHECK (cupid_account_id NOT IN (member_low, member_high))`: imposible votar una pareja propia, también por SQL directo.
   - `ON DELETE SET NULL (assignment_id, pair_id, member_low, member_high)` (PostgreSQL ≥ 15): si una pareja desaparece (eliminación de cuenta de un candidato), el voto queda **desligado** de las personas pero conserva la actividad del Cupido.
4. **Idempotencia** por `operationId` (UUID que genera el cliente por decisión) en el cuerpo. Bajo el bloqueo del Cupido (`pg_advisory_xact_lock(50002, …)`, el mismo de la asignación):
   - mismo `operationId`, misma asignación y decisión ⇒ 200 con el **resultado original** (`replayed: true`), sin otro voto;
   - mismo `operationId` con otra asignación o decisión ⇒ 409 `operation_id_reused`;
   - otro `operationId` para una asignación ya votada: misma decisión ⇒ 200 `replayed` (doble pulsación o gesto + botón); decisión distinta ⇒ 409 `evaluation_conflict`; **nunca** se sustituye el voto;
   - una carrera que llegue a la restricción única se traduce a lo anterior releyendo.
5. **Una sola transacción por voto**: autorización en vivo (reutiliza `authorize_assignment`: rol, cuenta, consentimientos, visibilidad, compatibilidad recíproca), voto, asignación `completed`, exposición «evaluada», agregado del ciclo, estado de respaldo, estado de evaluación de la pareja y actividad diaria del Cupido. Orden de bloqueos: Cupido (advisory) → exposición → pareja → ciclo → asignación → voto.
6. **Agregados transaccionales** (alternativa más proporcionada frente a vistas materializadas o recálculo en consulta): `evaluation_pair_cycles` (una fila por pareja y ciclo: Flechazos, No encajan, válidos, Cupidos distintos, primera/última evaluación, estado, métrica de confianza, `supported_at`, versión de política) y `evaluation_cupid_daily` (Cupido × día UTC). Actualización incremental en la transacción del voto; el bloqueo de la fila del ciclo serializa los votos concurrentes sobre una pareja. **Reconciliación** idempotente (`make evaluations-reconcile`): reconstruye ambos agregados y los estados **reproduciendo los votos válidos en orden** (`created_at`, `id`) con la misma función de dominio; informa y, con confirmación, corrige.
7. **Respaldo híbrido (alternativa D)**: mínimos de participación + proporción + **límite inferior de Wilson** (comparación en la tabla siguiente). Estados del ciclo: `pending` → `collecting` → `supported` | `not_supported` | `inconclusive`; además `expired`/`superseded` (ciclo cerrado, [0018](0018-ciclos-de-evaluacion.md)) e `invalidated` (efectivo: la pareja ya no está activa en `matchmaking`). La decisión es una **función pura y determinista** de los contadores y la política, de modo que reconciliar no puede dar resultados distintos.
8. **Política versionada y auditable** (`SupportPolicy`, `evaluations/domain/policy.py`, JSON opcional `EVALUATIONS_POLICY_FILE`): única fuente de los umbrales. Al arrancar se registra en `evaluation_policies` (versión, JSON, SHA-256, primera y última activación); cambiar parámetros sin cambiar la versión hace fallar el arranque. Al cambiar de versión, los ciclos **abiertos** se recalculan con la nueva (la reconciliación lo hace en lote); una pareja respaldada puede dejar de estarlo; `supported_at` se conserva si sigue respaldada.
9. **Parada temprana** acotada: la recogida se cierra al decidir (`supported`, `not_supported`) o al llegar al máximo de evaluaciones del ciclo (`inconclusive`). La decisión es una regla operativa, no una prueba estadística: no se presenta como probabilidad de éxito sentimental. Las asignaciones ya entregadas se pueden votar (su voto cuenta y el estado se recalcula).
10. **Sin presión de mayoría**: el Cupido nunca ve contadores, estado ni identidad de otros Cupidos antes ni después de votar; el recibo solo trae su propia actividad.
11. **Antiabuso proporcionado**: límites técnicos (por minuto en memoria, **diario en PostgreSQL** que sobrevive a reinicios), señales registradas que **no** invalidan nada (voto rápido, ráfagas, cuenta reciente, distribución extrema) y que solo consulta un operador (`make evaluations-stats`), e invalidación únicamente por operación autorizada y auditada. Sin *fingerprinting* ni IA.
12. **Todos los votos pesan lo mismo**. No hay reputación, ni ponderaciones, ni penalización por votar «No encajan». Los datos (quién votó qué, en qué ciclo, qué votos contribuyeron a `supported`) quedan preparados para la Fase 10.

## Comparación de reglas de respaldo

| Criterio | A · % mínimo + n mínimo | B · Wilson | C · Beta-Binomial | **D · Híbrida (A + Wilson)** |
|---|---|---|---|---|
| Explicación | Muy fácil | Media («el apoyo es al menos X con confianza Y») | Difícil (previa, posterior) | Media: «al menos n votos, f Flechazos y apoyo prudente ≥ p» |
| Pocas evaluaciones | 1/1 = 100 % si n mínimo bajo | Penaliza muestras pequeñas de forma natural | Depende de la previa | Mínimos + Wilson |
| Estabilidad | Salta en el umbral | Más estable | Estable | Estable |
| Sensibilidad a negativos | Lineal | Mayor con n pequeño | Configurable | Mayor con n pequeño |
| Coste | O(1) | O(1) | O(1) (forma cerrada) | O(1) |
| Configuración | 2 parámetros | 2 (umbral, z) | Previa + umbral | 4–5, cada uno con sentido propio |
| Comunidades pequeñas | Buena si n bajo, frágil | Exige más votos | La previa puede dominar | Ajustable por preset explícito |
| Evolución | Limitada | Admite pesos después | Admite pesos y previas | Admite pesos (Fase 10) sin cambiar el modelo |

Elegida **D**. Fórmula (Wilson, `f` Flechazos de `n`, `p̂ = f/n`, `z` según la confianza):

`lower = (p̂ + z²/2n − z·√(p̂(1−p̂)/n + z²/4n²)) / (1 + z²/n)` y `upper` con `+z·√…`.

- `supported` si `n ≥ min_evaluations`, `f ≥ min_fits` y `lower ≥ support_threshold`;
- `not_supported` si `n ≥ min_evaluations` y `upper < support_threshold` (está claro que no llega);
- `inconclusive` si `n ≥ max_evaluations_per_cycle` sin decisión;
- en otro caso `collecting` (o `pending` con `n = 0`).

Métrica interna `confidence = round(1000·lower)`: nunca se muestra en la app. Ejemplos numéricos y parámetros recomendados: [simulations.md](../evaluations/simulations.md).

## Invalidación

| Causa | Efecto sobre el voto | Quién |
|---|---|---|
| Fraude confirmado, error técnico | `invalidated` + motivo + `invalidated_by`; agregados y estado recalculados en la misma transacción | Operación autorizada `make evaluations-invalidate` (dry-run + `CONFIRM=yes`), auditada |
| Cuenta del Cupido eliminada | `invalidated` (`account_deleted`) y Cupido anonimizado (`cupid_account_id = NULL`); se borra su actividad diaria | Oyente del ciclo de vida de `identity` |
| Cuenta del Cupido deshabilitada | Ningún cambio automático (puede deshabilitarse por motivos ajenos al voto); no puede votar más | Si procede, invalidación autorizada |
| Pareja invalidada (preferencias, rol, consentimiento, visibilidad) | El voto sigue válido en su ciclo; el estado efectivo es `invalidated` y la Fase 7 no la ve | `matchmaking` |
| Candidato eliminado | Pareja borrada ⇒ voto desligado (sin datos de la persona), cuenta en la actividad del Cupido | Cascada `SET NULL` |
| Ciclo caducado o sustituido | Voto válido conservado en su ciclo cerrado (histórico) | [0018](0018-ciclos-de-evaluacion.md) |
| El propio Cupido | **Nunca** puede invalidar ni cambiar su voto | — |

Conservación: los votos se guardan mientras exista la cuenta del Cupido; los desligados e invalidados no contienen datos de candidatos. Plazos definitivos pendientes de la revisión jurídica.

## Consecuencias

- Una fila caliente por pareja en votos concurrentes (medido en la 6E): aceptable porque los topes por pareja (≤ máximo por ciclo) limitan la concurrencia real.
- Los límites por minuto siguen en memoria por instancia (ADR 0016); el diario ya es compartido (PostgreSQL).
- La Fase 7 consume `support_queries.supported_pairs()` y **revalida** elegibilidad y consentimientos antes de proponer nada; no confía en el estado histórico.
