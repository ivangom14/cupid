# ADR 0021 — Seguridad transversal: política central, bloqueos y restricciones de cuenta

- Estado: aceptada (Fase 8A, 2026-12-19)
- Relacionadas: [0013](0013-identidad-integrada-en-el-backend.md), [0016](0016-motor-de-emparejamiento-hibrido-acotado.md), [0017](0017-evaluaciones-comunitarias-y-respaldo.md), [0020](0020-decisiones-matches-y-conexiones.md), [0022](0022-moderacion-denuncias-medidas-y-administracion.md) · contrato [08](../phases/contracts/08-contract.md)

## Contexto

Hasta la Fase 7, la única comprobación de seguridad entre personas era «las dos cuentas están activas» (`connections.application.safety.can_connect`). La Fase 8 añade bloqueos personales, restricciones de moderación y suspensiones, que deben aplicarse **en el backend** en todos los módulos (perfiles, fotos, motor, asignaciones, votos, recomendaciones, matches y, después, chat, notificaciones y recompensas) sin duplicar comprobaciones ni crear dependencias circulares.

## Decisión

### 1. Módulo `safety` y dirección de dependencias

```
identity ← safety ← {profiles, photos, matchmaking, evaluations, connections} ← moderation
```

- `safety` solo depende de `identity` (hechos de cuenta y revocación de sesiones). Nunca importa a los demás.
- Los módulos que reaccionan o resuelven objetivos se **registran** al arrancar en `app.state.safety` (igual que los oyentes de ciclo de vida de identidad):
  - `TargetResolver`: matchmaking (`assignment_member`), connections (`recommendation`, `match`); el chat (Fase 9) añadirá `message` y `conversation`;
  - `SafetyListener` (`on_block`, `on_unblock`, `on_restriction_changed`): connections primero, luego matchmaking/evaluations.
- `moderation` aplica medidas **solo** a través de `safety.application.restrictions`. Ningún módulo de producto conoce el panel administrativo.

### 2. Política central (`safety.application.policy`)

Una sola pregunta, «¿pueden interactuar estas cuentas en este contexto?», con funciones por lotes (consultas constantes, sin N+1):

- `authorize_pairs(pairs, context)` (simétrica): ambas cuentas activas, sin bloqueo en ningún sentido y con las capacidades del contexto;
- `authorize_cupid_members(cupid, members)`: sin bloqueo Cupido↔miembro, Cupido con `evaluate`, miembro con `discover`;
- `safety_of_many(ids)`: estado efectivo (unión de restricciones vigentes);
- fragmentos SQL `not_blocked(a, b, context)` y `restricted_accounts(capability)` para las consultas por conjuntos (búsqueda de parejas, selección de asignaciones, generación de recomendaciones).

**Sin caché**: cada respuesta lee PostgreSQL en la transacción de quien pregunta, así que un bloqueo o una medida rigen desde su commit. **Precedencia**: la seguridad prevalece sobre respaldo, afinidad, preferencias, exposición, reputación, recompensas y matches existentes; ninguna actividad o reputación exime.

### 3. Capacidades y restricciones

| Restricción | Quita | Efecto |
|---|---|---|
| `publish` | `publish` | No cambia textos públicos ni fotos; sigue usando la app |
| `evaluate` | `evaluate` | Sin asignaciones ni votos como Cupido |
| `discover` | `discover` | Fuera del motor, de las recomendaciones y de las parejas que ven los Cupidos |
| `contact` | `contact` + `discover` | No decide recomendaciones; sus matches pasan a `restricted` (no terminados); preparado para el chat |
| `suspension` | todas | Solo cuenta, privacidad, eliminación, centro de seguridad, sus medidas y apelaciones; **revoca todas sus sesiones** |

- Varias restricciones coexisten; el estado efectivo es su **unión** (retirar una nunca anula otra vigente).
- **Vigencia en lectura**: en vigor ⇔ `status='active' AND starts_at <= now AND (ends_at IS NULL OR ends_at > now)`. No depende de que una tarea se ejecute a tiempo; `reconcile_expired` solo marca `expired` y vuelve a ejecutar los efectos restaurables (p. ej., reincorporar al índice del motor).
- Las suspensiones **no** cambian `accounts.status` (la persona debe poder entrar para ver la medida y apelar). `identity-disable` sigue siendo la herramienta de operador para cerrar el acceso por completo.
- Comprobación en las rutas (dependencia `member(capability)`, 403 `account_suspended` / `capability_restricted`, ambos sobre el **propio** estado) **y** dentro de los servicios bajo bloqueo (defensa en profundidad frente a peticiones directas y carreras).

### 4. Contextos de interacción

`pair_generation`, `assignment`, `evaluation`, `recommendation`, `decision`, `match`, `match_photo`, `profile_view` y, reservados, `chat`, `notification`, `reward`. Cada contexto define las capacidades necesarias (`safety.domain.policy.REQUIRES`).

### 5. Concurrencia

Bloqueos consultivos de transacción (`pg_advisory_xact_lock`), por cuenta y por pareja: los escritores (bloquear, desbloquear, aplicar o retirar una restricción) toman el exclusivo; las operaciones vigiladas (voto, decisión, match, asignación) toman el compartido **antes** de comprobar la política. O la operación vigilada confirma antes, o ve el bloqueo o la medida. Orden: los bloqueos de `safety` van primero en la transacción, ordenados, antes de cualquier bloqueo de fila.

### 6. Bloqueos personales

1. **Modelo** `user_blocks`: id estable, quien bloquea, quien es bloqueado, estado `active|lifted`, origen (`profile`, `cupid_pair`, `recommendation`, `connection`, `safety_center`, `report`), fechas, versión de política. PostgreSQL garantiza: `CHECK (blocker_id <> blocked_id)`, índice único parcial de bloqueos activos por sentido, coherencia estado/fecha. Repetir es idempotente (devuelve el existente).
2. **Objetivo por manija**: el cliente nunca envía el id de cuenta de otra persona; envía algo que tiene legítimamente (asignación + lado, recomendación propia, match propio). Se resuelve en vivo o dentro de una **ventana reciente de 30 días** para interacciones terminadas. Manija desconocida, ajena, antigua o reservada ⇒ el mismo 404.
3. **Efectos** (oyentes, misma transacción), solo sobre los recursos de esas dos cuentas:
   - pareja candidata A–B invalidada (`blocked`) y fuera del motor (predicado SQL);
   - asignaciones abiertas incompatibles cerradas: Cupido A con parejas que contienen a B y viceversa;
   - oportunidad abierta cerrada (`invalidated`), sin poder recuperarla ni deshacerla;
   - match activo **terminado** (`end_reason='safety'`), para siempre: un desbloqueo no lo restaura y `UNIQUE(account_low, account_high)` impide otro;
   - fotos por asignación, recomendación o match: cada petición vuelve a comprobar la política, así que una URL ya firmada o precargada deja de servirse;
   - un Cupido que bloquea desde una pareja sale de esa asignación **sin votar** (`safety_exit`).
4. **Histórico**: los votos legítimos anteriores se conservan; no se borran datos por bloquear (se impide el acceso, no se elimina).
5. **Desbloqueo** explícito desde el centro de seguridad: no restaura matches, aceptaciones, conversaciones ni medidas; no anula denuncias; no toca el bloqueo inverso. **Enfriamiento de 90 días**: un bloqueo retirado sigue excluyendo nuevas parejas, recomendaciones y decisiones durante 90 días; después, solo un ciclo completamente nuevo (pareja, votos y decisiones nuevas) podría volver a proponerlos. Nunca se reutilizan aceptaciones antiguas.
6. **Privacidad**: sin notificación ni mensaje al bloqueado. Lo que desaparece lo hace con los mismos estados genéricos que ya existen por otras causas (`recommendation_unavailable`, match `ended` sin decir quién ni por qué, asignación que deja de estar disponible, 404 de fotos). Nadie puede consultar quién le ha bloqueado. No se promete que sea imposible inferirlo.

### 7. Eventos

`safety_events` (solo ids): `user_blocked`, `user_unblocked`, `restriction_applied|revoked|expired`, `safety_exit`. El chat (Fase 9) y las notificaciones (Fase 12) los consumirán de forma idempotente.

## Consecuencias

- Un único punto que cambiar cuando aparezcan nuevas superficies (chat, notificaciones, recompensas).
- Coste: 2–3 consultas indexadas más por operación vigilada (medido en la Fase 8E).
- La ventana reciente y el enfriamiento son parámetros versionados (`saf-1`); cambiarlos exige nueva versión.

## Adenda (2026-12-20): eliminación de cuenta

Las cuentas eliminadas se conservan como lápida: la fila no se borra, así que el `ON DELETE CASCADE` de `user_blocks` nunca se ejecuta. `SafetyLifecycle`, el oyente de identidad, borra en la misma transacción los bloqueos que hizo la cuenta y los que recibió. Las restricciones se conservan como registro de la medida.
