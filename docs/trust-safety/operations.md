# Operación de seguridad y moderación (Fase 8)

Guía práctica para operar cupii desde el servidor Ubuntu. Las decisiones están en [ADR 0021](../decisions/0021-seguridad-transversal-y-bloqueos.md), [ADR 0022](../decisions/0022-moderacion-denuncias-medidas-y-administracion.md) y [ADR 0023](../decisions/0023-publicacion-y-moderacion-de-fotos-y-perfiles.md). La normativa está en [regulatory.md](regulatory.md), la verificación de edad en [age-verification.md](age-verification.md) y lo pendiente para publicar en [RELEASE_CHECKLIST](../RELEASE_CHECKLIST.md).

> Textos de normas, consejos y avisos: **borrador provisional**, pendiente de revisión jurídica. cupii **no** es un servicio de emergencias ni de protección física y no tiene atención permanente. Ante peligro inmediato: **112**.

## 1. Primer administrador (solo desde el servidor)

No hay usuarios administradores predeterminados, contraseñas en Git ni endpoint para conceder permisos.

```bash
# 1) Crea una cuenta normal en la app (correo + verificación en Mailpit) y localiza su id:
docker compose exec db psql -U cupid cupid -c "SELECT id, created_at FROM accounts WHERE email = 'tu@correo.example';"
# 2) Concede roles (puedes tener varios; queda en la auditoría como actor 'cli'):
make admin-grant ID=<uuid> ROLE=supervisor NOTE="propietario"
make admin-grant ID=<uuid> ROLE=admin
make admin-list
# Revocar (efecto en la siguiente petición del panel):
make admin-revoke ID=<uuid> ROLE=moderator
```

Roles: `moderator` (casos no restringidos, medidas de impacto limitado), `supervisor` (escalados, menores, apelaciones, medidas de alto impacto, reaperturas, revocaciones), `admin` (técnico: estadísticas, auditoría y estado; no ve casos). El rol Cupido, la actividad o la reputación **nunca** dan permisos.

## 2. Panel de moderación

- Requiere `ADMIN_PANEL_ENABLED=true` en `apps/api/.env` (por defecto solo en desarrollo) y `https://<TS_HOST>:8443` en `CORS_ORIGINS` (lo añade `make env TS_HOST=…`; si tu `.env` es anterior, añádelo a mano).
- URL: **`https://<TS_HOST>:8443/admin/`** (solo dentro de tu tailnet; `make admin-panel` la imprime). Nunca `tailscale funnel`.
- Inicio de sesión con la misma cuenta de cupii. En cada petición la API comprueba en la base de datos el rol vigente, la cuenta activa y que no esté suspendida.
- Las medidas de alto impacto (suspensión > 7 días, indefinida, deshabilitación definitiva) exigen haber iniciado sesión en los últimos 15 minutos.
- Las fotos denunciadas no se cargan solas: se muestran al pulsar «Mostrar» y nunca se guardan en caché.
- Sin exportaciones. No se navega libremente por perfiles: a una cuenta se llega desde un caso, una apelación o un id concreto, y cada consulta queda en la auditoría.

### Autenticación reforzada (MFA) — Fase 15, [ADR 0034](../decisions/0034-mfa-administrativa-totp.md)

- **Estado:** TOTP implementado. En `staging` y `production` (`ADMIN_MFA_ENFORCED_ENVS`, no desactivable) toda la API administrativa exige una sesión elevada con un segundo factor; en desarrollo, solo si la cuenta tiene un factor activo.
- **Alta (solo desde el servidor):** `make admin-mfa-enroll ID=<uuid>` (la cuenta debe tener un rol). Muestra **una sola vez** la URI `otpauth://` (para una app de autenticación), el secreto y 10 códigos de recuperación: guárdalos fuera del servidor. El primer código correcto en el panel activa el factor.
- **Uso:** tras iniciar sesión, el panel pide el código de 6 dígitos (o uno de recuperación). La elevación dura 12 h (`ADMIN_MFA_SESSION_HOURS`); las medidas de alto impacto piden además haber iniciado sesión hace menos de 15 min. 5 fallos seguidos bloquean el factor 15 min; cada nuevo bloqueo en 24 h dobla la duración (hasta 24 h). Si un miembro del equipo queda bloqueado repetidamente, tratarlo como posible ataque: `make admin-mfa-reset` solo tras verificar su identidad por otro canal.
- **Baja o pérdida del dispositivo:** `make admin-mfa-reset ID=<uuid> CONFIRM=yes` y nueva alta. Estado: `make admin-mfa-status`.
- **Clave:** `ADMIN_MFA_ENCRYPTION_KEYS` (32 bytes en base64url por versión) y `ADMIN_MFA_ACTIVE_KEY_VERSION`, obligatorias en staging/producción. Perderla obliga a reinscribir al equipo.
- Tailscale reduce la exposición, pero **no** sustituye a la autenticación. En producción `/admin/` sigue sin servirse: falta decidir dónde se aloja el panel.
- **Procedimientos por tipo de incidente:** [procedures.md](procedures.md).

## 3. Flujo de trabajo de un caso

1. La cola (Resumen → Casos) se ordena por prioridad: 0 crítica (amenazas, riesgo, sospecha de menor), 1 alta, 2 normal, 3 baja; y después por antigüedad.
2. **Asignarse** el caso → `in_review`. Revisar la evidencia mínima: instantánea de los textos denunciados, referencia de la foto con retención y referencia de la interacción. Las señales de abuso de las denuncias son indicios, no conclusiones.
3. Decidir:
   - `resolved_no_violation`;
   - o aplicar una medida (con motivo y confirmación) → `resolved_actioned`;
   - `awaiting_info` si falta información;
   - `escalated` para un supervisor.
4. Notas internas: solo para moderadores; nunca se muestran a los usuarios.
5. Cerrar (`closed`). Reabrir solo puede hacerlo un supervisor, y el histórico se conserva.

**Sospecha de menor (`underage`):** caso restringido (solo supervisores). Si el riesgo es serio, aplicar la medida preventiva (`restrict_contact`, como máximo 72 h): saca a la cuenta del motor, de las recomendaciones y de los contactos mientras se revisa. Una denuncia no prueba la edad. No se piden documentos por formularios improvisados, ni se usa reconocimiento facial o estimación de edad.

**Contenido potencialmente ilegal** (sobre todo explotación infantil, categoría `child_sexual_exploitation` desde `mod-2`): **no** descargar, copiar, reenviar ni capturar el contenido; el panel no lo muestra en esos casos. Retirarlo (`content_removal`) y suspender la cuenta. El procedimiento de comunicación a las autoridades y de conservación está **pendiente de asesoramiento jurídico** (ver [regulatory.md](regulatory.md) §4). Hasta tenerlo, la app sigue limitada a cuentas de prueba.

**Amenaza a la vida o a la seguridad:** el art. 18 del DSA obliga a informar a las autoridades cuando haya sospecha de un delito que amenace la vida o la seguridad. El procedimiento concreto está pendiente de asesoramiento jurídico.

## 4. Medidas y apelaciones

| Medida | Efecto | Quién |
|---|---|---|
| Advertencia, solicitud de corrección | Aviso en «Mis medidas» | Moderador |
| Retirada de contenido | Foto `removed` o campo vaciado con aviso; se recalcula la completitud | Moderador |
| `restrict_publish / evaluate / discover / contact` | Capacidad retirada (ADR 0021 §3); hasta 30 días | Moderador (indefinida: supervisor) |
| Suspensión temporal | Solo cuenta, centro de seguridad, medidas y apelación; sesiones revocadas | ≤ 7 días moderador; más, supervisor |
| Suspensión indefinida / deshabilitación definitiva | Igual, sin fecha de fin | Supervisor (con inicio de sesión reciente) |

- Las medidas caducan solas a su hora: se comprueba al leer, sin esperar a ninguna tarea. `make moderation-reconcile` deja al día los registros y reincorpora al motor a quien recupera capacidades.
- **Apelaciones:** una por medida. Las revisa un supervisor distinto del que aplicó la medida; si solo hay uno, queda anotado en la auditoría como `same_reviewer`. Estimar una apelación revoca la medida, pero no restaura contenido retirado ni matches terminados.

## 5. Mantenimiento

```bash
make moderation-stats          # agregados (denuncias ≠ infracciones confirmadas ≠ medidas); sin datos personales
make safety-stats              # bloqueos y restricciones
make moderation-reconcile      # medidas vencidas y efectos (la API también lo hace cada minuto)
make moderation-purge          # retención: evidencias, notas, descripciones y auditoría vencidas
make moderation-audit-verify   # recalcula la cadena SHA-256 de la auditoría (sale con 1 si está rota)
```

La auditoría solo admite inserciones (un trigger rechaza UPDATE y DELETE salvo la purga de retención). Esto protege frente a la aplicación y frente a quien opera el panel; **no** frente a un superusuario de PostgreSQL. Retenciones propuestas, pendientes de revisión jurídica: evidencias 180 días tras el cierre del caso; auditoría 2 años.

## 6. Datos sintéticos (solo desarrollo)

```bash
SYNTHETIC_PASSWORD=<clave inventada> make connections-scenario PRE_ACCEPT=Lucía   # base de las Fases 5-7
make moderation-scenario                 # denuncias A-E sobre el escenario (por los servicios reales)
make moderation-seed DRY_RUN=1           # simulacro
make moderation-clean                    # simulacro; CONFIRM=yes borra SOLO filas synthetic
make moderation-bench-db && make moderation-bench   # rendimiento en cupid_bench8
```

Las herramientas se niegan a ejecutarse en staging o producción y contra bases que no sean locales `cupid*`. Nunca usan contenido sensible real: las fotos son las ficticias de la demo.

## 7. Contrato de seguridad para el chat (Fase 9)

El módulo de conversaciones **no** creará reglas propias. Usará:

- `connections.application.authorization.authorize_match(session, account_id, match_id, now)`: el match existe, pertenece a la persona y su accesibilidad se revalida en vivo;
- `safety.application.policy.authorize_pair(session, a, b, InteractionContext.CHAT, now)`: ambas cuentas activas, sin bloqueo en ningún sentido, ambas con `contact` y sin suspensión;
- `safety.application.locks.lock_interaction(session, a, b)` (compartido) **antes** de insertar un mensaje, de modo que un bloqueo o una medida concurrentes se serialicen;
- el outbox `safety_events` (`user_blocked`, `restriction_applied`…) y `connection_events` (`match_ended`) como señal fiable para cortar el envío y el acceso. El consumidor debe ser idempotente.

Además:

- **Denuncias y bloqueo desde una conversación:** los objetivos `message` y `conversation` ya existen en el vocabulario; la Fase 9 solo registra su `TargetResolver`. Un mensaje denunciado se conserva como evidencia, referenciado y con retención, igual que las fotos.
- **Medidas:** `restrict_contact` ya impide escribir. La retirada de un mensaje será una nueva variante de `content_removal`.
- **Acceso histórico tras el fin del match:** pendiente de decidir en la Fase 9, por defecto solo lectura limitada o ninguno.
