# ADR 0022 — Denuncias, casos de moderación, medidas, apelaciones, administración y auditoría

- Estado: aceptada (Fase 8A, 2026-12-19)
- Relacionadas: [0013](0013-identidad-integrada-en-el-backend.md), [0021](0021-seguridad-transversal-y-bloqueos.md), [0023](0023-publicacion-y-moderacion-de-fotos-y-perfiles.md) · contrato [08](../phases/contracts/08-contract.md)

## Contexto

cupii necesita que cualquier persona denuncie un perfil, una foto o un comportamiento, y que el propietario (y, más adelante, otros moderadores) revise, decida y aplique medidas proporcionadas, auditadas y apelables, sin servicios externos y sin convertir el panel en una puerta a datos privados.

## Decisión

### 1. Denuncia ≠ infracción

Una denuncia es una comunicación que se evalúa. Nada se decide automáticamente por número de denuncias; varias denuncias no son pruebas independientes; la reputación del denunciante no da ventajas. Denunciar no registra ningún voto y es independiente de bloquear (se puede hacer cualquiera de las dos, o ambas).

### 2. Objetivos y autorización

- Mismas manijas que los bloqueos (ADR 0021 §6.2) y, además, `photo` y `profile` **a través** de una de ellas (`via` + `position`). Solo se denuncia lo que la persona pudo ver legítimamente (en vivo o en la ventana reciente de 30 días); el resto ⇒ 404 uniforme.
- Desde Cupido, el objetivo indica el lado (`a|b`), así que queda claro a quién se denuncia; la denuncia saca al Cupido de esa pareja **sin voto** (`safety_exit`). No es un «saltar» general: solo existe dentro del flujo de denuncia o bloqueo.
- `message` y `conversation` quedan reservados para la Fase 9 (sin resolutor ⇒ 404).

### 3. Categorías (identificadores estables)

| Id | Prioridad inicial | Familia (agrupación) | Objetivos |
|---|---|---|---|
| `underage` | 0 crítica · procedimiento restringido | `minor` | perfil, foto, persona |
| `threats` | 0 | `violence` | persona |
| `safety_risk` | 0 | `violence` | persona |
| `sexual_content` | 1 | `sexual` | foto, perfil, persona |
| `fake_profile` | 1 | `identity` | perfil, foto, persona |
| `scam` | 1 | `fraud` | perfil, persona |
| `harassment` | 1 | `abuse` | persona |
| `hate` | 2 | `abuse` | perfil, foto, persona |
| `abusive_behaviour` | 2 | `abuse` | persona |
| `inappropriate_photos` | 2 | `content` | foto |
| `unauthorized_photos` | 1 | `identity` | foto |
| `spam` | 3 | `fraud` | perfil, persona |
| `other` | 3 | `other` | todos |

Descripción opcional ≤ 1000 caracteres; nunca se piden documentos ni pruebas sensibles en el formulario.

### 4. Casos y agrupación

- Un caso por (persona denunciada, tipo de sujeto, recurso, **familia**) mientras esté abierto (índice único parcial). Denuncias concurrentes se adjuntan en vez de duplicar.
- Familias distintas ⇒ casos distintos: una amenaza no queda oculta dentro de un caso de spam.
- La prioridad del caso es la más grave de sus denuncias (nunca baja sola). `underage` marca el caso como **restringido** (solo supervisores).

### 5. Estados del caso

```
open → in_review → (awaiting_info ↔ in_review) → resolved_no_violation | resolved_actioned → closed
open|in_review|awaiting_info → escalated → in_review (supervisor)
resolved_* → in_review   (reapertura: solo supervisor; el histórico se conserva)
```

Transiciones validadas en el servidor (`moderation.domain.cases`), con versión optimista (`expectedVersion`, 409) y evento en `moderation_case_events`. Resolver exige una decisión registrada. El frontend no puede fijar estados arbitrarios.

### 6. Evidencias y conservación

- **Mínimas**: al crear el caso se guarda una instantánea de los campos de texto denunciados con la versión del perfil, la referencia de la interacción y, para fotos, una **referencia con retención** (`profile_photos.moderation_hold_until`): el original no se borra mientras dure, y **no** se copia.
- Acceso restringido por permiso, registrado en la auditoría (`evidence.viewed`); las fotos se sirven con `Cache-Control: no-store` y no se cargan automáticamente en casos restringidos.
- Retención propuesta (pendiente de revisión jurídica): 180 días tras el cierre del caso; después se purgan instantáneas y retenciones (`moderation-purge`).
- Contenido potencialmente ilegal (sobre todo explotación infantil): procedimiento específico pendiente de asesoramiento jurídico. El sistema no genera copias, miniaturas ni exportaciones; las pruebas usan solo fixtures inocuos.

### 7. Medidas

`no_violation`, `warning`, `correction_request`, `content_removal` (foto o campo), `restrict_publish|evaluate|discover|contact`, `suspension_temporary` (con fin), `suspension_indefinite`, `permanent_disable` (suspensión sin fin, marcada como definitiva y apelable). Cada medida registra caso, cuenta, tipo, motivo, moderador, inicio, fin, estado, versión de política (`mod-1`) y revocación. Las de tipo restricción crean una fila en `account_restrictions` (ADR 0021). Una **medida preventiva** (`preventive=true`, `restrict_contact` temporal) se permite en casos críticos mientras se revisan; caduca sola y debe resolverse.

Permisos por medida:

| Medida | Moderador | Supervisor |
|---|---|---|
| `no_violation`, `warning`, `correction_request`, `content_removal` | sí | sí |
| `restrict_*`, suspensión temporal ≤ 7 días, preventiva ≤ 72 h | sí | sí |
| suspensión > 7 días, indefinida, `permanent_disable` | no | sí (autenticación reciente) |
| Revocar una medida | solo las propias en 24 h | sí |

### 8. Apelaciones

- Una por medida (`UNIQUE(action_id)`), con texto opcional ≤ 1000, idempotente por `operationId`.
- Estados `pending → in_review → upheld | rejected`, o `closed` si la medida ya no existe.
- La revisa un supervisor **distinto** de quien aplicó la medida (si solo existe un supervisor, el servidor lo permite y lo marca en la auditoría como `same_reviewer`).
- Apelar **no** suspende la medida. Estimar revoca la medida (y su restricción); no restaura contenido retirado definitivamente ni matches terminados.
- La persona ve el tipo de medida, el motivo por categoría, fechas, estado y resultado; nunca quién denunció, cuántas personas, sus descripciones ni notas internas.

### 9. Administración

- **Roles** (`admin_grants`), separados de los roles funcionales: `moderator`, `supervisor`, `admin` (técnico). Varios por cuenta. Nunca por correo codificado, parámetros del frontend, cabeceras de desarrollo, rol Cupido, actividad o reputación.
- **Concesión solo por CLI local** (`make admin-grant ID=… ROLE=…`, `admin-revoke`, `admin-list`): requiere acceso al servidor y a la base de datos, queda en la auditoría como `actor_kind='cli'`, no muestra correos ni tokens. **No hay endpoint para conceder permisos**, así que nadie puede autoconcederse privilegios desde el panel.
- **Autenticación**: la misma cuenta y sesión de cupii (Argon2id, refresh rotatorio) y, en cada petición, comprobación en BD de concesión vigente, cuenta activa y sin suspensión ⇒ revocación inmediata. Acciones de alto impacto: inicio de sesión de los últimos 15 min (`403 reauthentication_required`).
- **MFA**: estrategia documentada (TOTP RFC 6238 con librería auditada y códigos de recuperación, o passkeys/WebAuthn). Hasta implantarla, la API administrativa responde `503 admin_mfa_required` en `staging` y `production`. Tailscale no sustituye a la autenticación.
- **Panel**: aplicación web estática ligera (`apps/admin`, HTML + módulos JS sin dependencias nuevas), servida por la propia API en `/admin/` solo si `ADMIN_PANEL_ENABLED` (por defecto en desarrollo), con CSP estricta, `X-Frame-Options: DENY` y `no-store`. Consume `/api/v1/admin/*`; sin segundo backend ni lógica duplicada. Acceso por la tailnet (`https://<TS_HOST>:8443/admin/`).
- Sin exportaciones masivas, sin navegación libre por perfiles o fotos: se llega a una cuenta desde un caso, una apelación o un id concreto; toda consulta de detalle queda auditada.

### 10. Auditoría

`moderation_audit_log`: operación, actor, tipo de actor, acción, recurso, caso, motivo, estado anterior y posterior (códigos), resultado e id de correlación (`request_id`). Sin contraseñas, tokens, códigos, secretos, fotos ni texto privado innecesario. **Solo inserción** (trigger que rechaza UPDATE/DELETE salvo la purga de retención) y **encadenada con SHA-256** (`prev_hash`, `entry_hash`; `moderation-audit-verify`). Protege frente a la aplicación y sus operadores, **no** frente a un superusuario de la base de datos. Retención propuesta: 2 años (pendiente de revisión jurídica).

### 11. Abuso de denuncias

- Idempotencia por `operationId`; duplicado (misma persona, mismo objetivo y categoría en 24 h) ⇒ se responde el recibo existente sin nuevo caso.
- Límites: 5/min y 20/día por cuenta; las categorías críticas (`underage`, `threats`, `safety_risk`) tienen un tope propio más alto (10/día) para no impedir comunicar un peligro.
- Señales (`abuse_signals`, nunca conclusiones): ráfaga, represalia (denuncia a quien le denunció o bloqueó hace poco), cuenta nueva, muchos denunciantes nuevos sobre la misma persona (coordinación). Se muestran al moderador; nunca bajan ni suben la prioridad solas ni sancionan a nadie.

### 12. Eliminación de cuenta

| Dato | Política |
|---|---|
| Bloqueos propios y recibidos | Se conservan (la fila de cuenta queda como lápida) para que una cuenta nueva no reabra contacto por la misma vía; sin datos personales |
| Denuncias hechas | Se desvincula al denunciante (`reporter_id = NULL`); la descripción se conserva para el caso abierto y se purga con él |
| Denuncias recibidas, casos, evidencias | Se conservan mientras el caso esté abierto y durante la retención; evento `subject_deleted`; la eliminación impide de inmediato toda interacción |
| Medidas y apelaciones | Se conservan como histórico mínimo (ids y códigos) durante la retención |
| Auditoría | Se conserva (sin datos personales) durante su retención |
| Notas internas | Se purgan con el caso |
| Eventos pendientes | `safety_events` y `connection_events` solo contienen ids |

Sustituir nombres por ids no es anonimización: estos datos siguen siendo personales y se tratan como tales. Bases y plazos pendientes de revisión jurídica.

## Consecuencias

- El propietario puede moderar solo desde el primer día y añadir moderadores con un comando.
- Deuda: MFA, procedimientos jurídicos (menores, contenido ilegal, requerimientos), transparencia formal (DSA) y plazos validados antes de usuarios externos.

## Adenda tras la revisión de seguridad (2026-12-20, hallazgos D-01 y D-02)

- **Conflicto de interés.** Nadie del equipo puede leer, anotar, asignarse, transicionar ni aplicar medidas en un caso del que es sujeto o en el que denunció. Tampoco puede abrir la ficha de su propia cuenta ni revocar medidas impuestas sobre sí. En todos estos casos la respuesta es el mismo 404 que para un caso inexistente, y la cola no muestra esos casos.
- **Apelaciones propias.** Una apelación contra una medida impuesta a uno mismo nunca se resuelve por uno mismo, aunque no haya otro supervisor: la API responde `reviewer_conflict`. Esas apelaciones tampoco aparecen en su lista. La excepción «mismo revisor si no hay otro» solo vale para quien **aplicó** la medida, y queda auditada como `same_reviewer`.
