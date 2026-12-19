# ADR 0020 — Decisiones individuales, deshacer controlado, matches por aceptación mutua y conexiones

- Estado: aceptada (Fase 7A, 2026-12-19)
- Relacionadas: [0013](0013-identidad-integrada-en-el-backend.md), [0014](0014-almacenamiento-de-fotos.md), [0017](0017-evaluaciones-comunitarias-y-respaldo.md), [0019](0019-oportunidades-de-conexion-y-recomendaciones.md) · contrato [07](../phases/contracts/07-contract.md)

## Contexto

Tres decisiones separadas: el **algoritmo** decide si la pareja es posible, la **comunidad** si podría encajar, y **cada persona** si quiere conocer a la otra. Solo la aceptación de ambas crea un match. Debe ser atómico, idempotente, privado y resistente a carreras.

## Decisión

### 1. Decisiones

- `POST /recommendations/{id}/decision {decision: interested|declined, operationId}`. Identidad solo del token; el `id` es la participación propia (otra ⇒ 404 idéntico a inexistente).
- Antes de **cualquier** decisión se revalida la oportunidad en vivo (ADR 0019 §3). La revalidación no depende de la decisión de la otra persona, así que su resultado no revela nada.
- Misma decisión repetida ⇒ 200 `replayed`. Decisión distinta con la anterior vigente ⇒ 409 `decision_conflict` (hay que deshacer primero). Sin motivo de rechazo y sin penalizar los rechazos.
- **Vocabulario:** «Me interesa» (derecha) y «Descartar» (izquierda), como en las fases anteriores. Se descarta «Ahora no», porque sugiere que volverá y el rechazo es definitivo para esa pareja.

### 2. Idempotencia

- `connection_operations (account_id, operation_id)` es la clave primaria. Guarda el tipo, el sujeto (participación o match), la huella de la petición y el resultado mínimo: estado resultante y match creado por esa operación.
- El mismo `operationId` con la misma petición devuelve el resultado original (200, `replayed: true`). Con otra petición ⇒ 409 `operation_id_reused`. Se puede consultar con `GET /connections/operations/{operationId}` (404 si no existe o es ajena).
- Las operaciones se purgan a los 30 días.

### 3. Creación del match (atómica y única)

En la transacción de la aceptación:
1. Bloquea la oportunidad (`FOR UPDATE`), después las participaciones.
2. Revalida; registra `interested`.
3. Si la otra participación también está `interested`, vuelve a comprobar las cuentas activas y `can_connect`, e inserta en `matches`.
4. Pone la oportunidad en `matched` y la pareja en `recommendation_lock = 'matched'`, y escribe los eventos.

- **Unicidad en PostgreSQL**:
  - `UNIQUE (account_low, account_high)` con `CHECK (account_low < account_high)`: A–B ≡ B–A y sin autoemparejamiento;
  - `UNIQUE (opportunity_id)`.
- El bloqueo de la fila serializa dos aceptaciones simultáneas: la segunda ve la primera y crea el match. La restricción única es la red de seguridad, porque no se confía en «consultar antes de insertar».
- Un reintento devuelve el mismo `matchId`.
- Nunca se recrea automáticamente un match finalizado: la restricción cubre todo el histórico y la generación excluye esas parejas.

### 4. Deshacer en «Para ti» (`rec-1`)

| Acción | Cuándo se permite | Efecto |
|---|---|---|
| `undo` | Solo la **última** decisión propia, dentro de `undo_window_seconds` (10 min), oportunidad abierta | Vuelve a `pending` |
| `withdraw` | Participación `interested`, oportunidad abierta (en cualquier momento) | Retira el interés: vuelve a `pending` |
| `recover` | Participación `declined`, oportunidad abierta; fuera de la ventana de deshacer, **una sola vez** por recomendación | Vuelve a `pending` (aparece de nuevo en «Nuevas») |

- `recover` dentro de la ventana de deshacer sobre la última decisión equivale a `undo`: no consume la única recuperación (aclaración tras la revisión D de la Fase 7; coincide con `rules.can_revert`).
- Máximo `max_reversals_per_recommendation` (3) reversiones de cualquier tipo por recomendación, más el límite por minuto.
- Ninguna reversión consulta ni depende del estado de la otra persona, así que no sirve para averiguar nada.
- **Con match**: cualquier reversión ⇒ 409 `already_matched` con el `matchId`. El match no se borra en silencio: se usa «Finalizar conexión».
- **Carreras** (serializadas por el bloqueo de la oportunidad):
  - si la retirada llega primero, la aceptación posterior de la otra persona no crea match;
  - si la aceptación llega primero y crea el match, la retirada recibe `already_matched`.
- **Caducada o invalidada** ⇒ 410 (`recommendation_expired` / `recommendation_unavailable`). La recuperación nunca reactiva lo que ya no es elegible, porque revalida igual que una decisión.

### 5. Rechazos a largo plazo

- El rechazo se guarda y la otra persona nunca lo conoce: no cambia su recomendación, su orden ni sus contadores.
- **Memoria de rechazo**: si una oportunidad se cierra con un rechazo vigente, la pareja queda en `recommendation_lock = 'declined'`. No se vuelve a recomendar aunque cambien fotos o biografía, se abra un ciclo, vuelva el respaldo o cambie el algoritmo. La única vía es `recover` mientras la oportunidad está abierta.
- Un rechazo no es un bloqueo de seguridad. Los bloqueos (Fase 8) se aplicarán en `can_connect` y no se revierten con ninguna recuperación.

### 6. Matches y conexiones

| Estado | Significado |
|---|---|
| `active` | Conexión vigente |
| `ended` | Una persona la finalizó (unilateral; `end_reason = ended_by_participant`), o se retiró el consentimiento de datos sensibles (`consent_withdrawn`) |
| `restricted` | Reservado para la Fase 8 (seguridad) |
| `unavailable` | Cuenta eliminada (`account_deleted`) |

- **Cuenta inactiva con una recomendación abierta** (hallazgo D-01): es un motivo **transitorio**. La oportunidad no se entrega ni admite decisiones (410 genérico) pero no se cierra; si la cuenta se rehabilita antes de caducar, vuelve. Si no vuelve, la cierra la caducidad; si se elimina, el ciclo de vida.
- **Cuenta deshabilitada**: no cambia la fila. La autorización comprueba en vivo que ambas cuentas estén activas; si no, la conexión no aparece en la lista, su detalle responde `unavailable` y no se sirven fotos. Si la cuenta se rehabilita, vuelve.
- **Finalizar** (`POST /matches/{id}/end`): idempotente. Se guarda `ended_by` solo para auditoría y Fase 8, y **nunca** se devuelve. La otra persona solo ve que la conexión ya no está (`ended`), sin saber quién la finalizó.
- **Cambios normales** (preferencias, edad buscada, distancia, desactivar «Busco pareja», perfil incompleto) **no** tocan un match existente. Sí lo hacen la eliminación de cuenta, la retirada del consentimiento de datos sensibles (revisión jurídica pendiente) y, en la Fase 8, los bloqueos y las restricciones.
- **Celebración una vez por persona**: `low_celebrated_at` y `high_celebrated_at`. `GET /matches` marca `celebrate: true` hasta `POST /matches/{id}/celebrated`. Quien no estaba conectado la ve al volver.
- **Contratos para el chat (Fase 9)**: `MatchDetail.chat = {available: false}` y la función `connections.application.authorization.authorize_match(session, account_id, match_id)`. El chat dependerá solo de eso, nunca de tablas de evaluaciones.

### 7. Fotos

- URL firmadas propias (`/media/connections/{recommendations|matches}/{handle}/{posición}/{variante}`) con una clave derivada distinta de las de `/media/photos` y `/media/assignments`.
- Caducan a los 10 minutos (alineadas a la mitad del TTL) y nunca después de la oportunidad.
- En **cada** petición se comprueba en BD:
  - recomendación: la oportunidad está abierta y sin caducar, las dos cuentas activas y la foto `ready` en esa posición;
  - match: está `active` y las dos cuentas activas.
- Cualquier fallo devuelve el mismo 404. Límite de revocación: solo la caché del navegador, con `max-age` igual al mínimo del tiempo restante.

### 8. Eventos internos (outbox mínima)

- `connection_events` se escribe en la misma transacción que el cambio, con estos tipos:
  - `recommendation_created`, `decision_recorded`, `recommendation_expired`, `recommendation_invalidated`;
  - `match_created`, `match_ended`, `match_unavailable`;
  - `contribution_recorded`.
- Solo lleva identificadores de oportunidad o match y el tipo: ni personas, ni decisiones, ni preferencias.
- Hoy no tiene consumidores. Se purga a los 30 días. Las Fases 8–12 añadirán consumidores idempotentes con su propio cursor (`id` creciente).

### 9. Eliminación de cuenta

El listener de `connections` se registra **antes** que el de `matchmaking`, porque necesita los vínculos que este borra.

- Las oportunidades abiertas de la persona se cierran (`invalidated`). Las no emparejadas se **borran** con sus participaciones y evidencias: no hubo conexión y no queda rastro.
- Sus matches pasan a `unavailable` y se borran sus participaciones (decisiones personales). Se conservan el match y la evidencia de la oportunidad emparejada como **hecho histórico** de que existió una conexión legítima. Las cifras de los Cupidos no cambian y no se identifica a nadie.
- Su propia evidencia como Cupido se borra (sus votos se anonimizan en la Fase 6) y sus operaciones también.
- Pendiente de revisión jurídica: si conservar el match con el id de una cuenta-lápida es suficiente o hay que desvincularlo. El id no se considera anónimo por sí mismo.

### 10. «Mi impacto» y privacidad de los Cupidos

- `GET /cupid/impact` da solo cifras **agregadas y propias**:
  - parejas evaluadas y Flechazos (Fase 6);
  - parejas respaldadas a las que contribuyó con un Flechazo;
  - recomendaciones comunitarias a las que contribuyó;
  - conexiones en las que participó positivamente.
- Nunca da listas, perfiles, nombres, fechas por pareja, si una conexión sigue activa ni quién la finalizó.
- Riesgo residual documentado: un Cupido con muy poca actividad puede deducir que una pareja concreta conectó al ver subir el contador. Mitigación: sin identidades ni cronología. Se revisará en la Fase 10.
- Textos honestos: «Has contribuido a 3 conexiones», nunca «enamorado».

## Consecuencias

- La creación del match es la única escritura en `matches` (no hay ruta ni herramienta que la cree directamente). Los datos sintéticos de prueba pasan por las decisiones reales.
- La autorización de conexiones queda centralizada en `connections.application.authorization` y `safety`, lista para bloqueos y denuncias.
