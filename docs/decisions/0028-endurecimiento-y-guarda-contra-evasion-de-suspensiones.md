# ADR 0028 — Endurecimiento para la beta: entorno obligatorio, guarda contra la evasión de suspensiones, presupuesto de códigos por origen y guardas de PostgreSQL

- Estado: aceptada (Fase 13, 2026-12-25) · pendiente de validación del propietario · **plazo de conservación de B-01 PENDIENTE DE VALIDACIÓN JURÍDICA ANTES DE LA BETA**
- Relacionadas: [0013](0013-identidad-integrada-en-el-backend.md) (identidad, límites, códigos), [0021](0021-seguridad-transversal-y-bloqueos.md) (restricciones de cuenta), [0022](0022-moderacion-denuncias-medidas-y-administracion.md) (medidas, apelaciones, auditoría) · contrato [13](../phases/contracts/13-contract.md) · fase [13](../phases/13-hardening-beta-readiness.md)

## Contexto

La auditoría de la Fase 13 ([informe B](../phases/contracts/13-report-B.md)) encontró, entre otros:

- **B-01 (alto, reproducido):** una cuenta suspendida podía eliminarse (la suspensión conserva la eliminación por diseño) y volver a registrarse con el mismo correo; la cuenta nueva no tenía la suspensión y los bloqueos en ambos sentidos se habían borrado.
- **B-02 (medio):** con solo el correo de otra persona, 20 códigos erróneos hacían que el código **legítimo** del titular se rechazara durante 24 h (recuperación y verificación).
- **B-03 (medio):** `APP_ENV` valía `development` por defecto: un despliegue sin la variable arrancaba con el secreto público, el panel de administración y sin la puerta de MFA.
- **A-02 (medio):** PostgreSQL sin `statement_timeout`, `lock_timeout` ni `idle_in_transaction_session_timeout`.

## Decisión

### 1. Entorno obligatorio y sin respaldo inseguro (B-03, B-04)
- `APP_ENV` es obligatorio (`development|test|staging|production`); ausente o desconocido ⇒ la API no arranca (también `entrypoint.sh`, que además lo exige antes de migrar).
- El secreto público de desarrollo solo vale en `test`; `development` exige `AUTH_TOKEN_SECRET` explícito ≥ 32 bytes (`make env` lo genera).
- En `staging/production`: la puerta de MFA administrativa (`ADMIN_MFA_ENFORCED_ENVS`) debe incluir el entorno y `RATE_LIMIT_ENABLED` no puede desactivarse; en producción no se sirve el panel `/admin/` ni `/api/v1/openapi.json`.

### 2. Guarda contra la evasión de suspensiones (B-01)
- **Dónde:** módulo `safety`, ligado a su modelo de restricciones (sin sistema paralelo). Tabla `evasion_guards` con `restriction_id` (FK `ON DELETE CASCADE` a `account_restrictions`, **nunca** a la cuenta), `identifier_kind` (`email`|`oidc`), `digest` (32 bytes), `key_version`, `status` (`active`|`released`), `created_at`, `expires_at`, `released_at`. No guarda el correo, ni el tipo de medida aparte (la restricción referenciada ya lo es) ni ningún otro dato personal.
- **Cuándo se crea:** al eliminar la cuenta, en la transacción de identidad y **antes** de que borre el correo, si y solo si hay una **suspensión en vigor**. Se crean identificadores para el correo normalizado (igual que en el registro: recorte, NFC, minúsculas) y para cada identidad externa (`proveedor:sujeto`, porque Apple/Google permitirían la misma evasión). Las cuentas sin suspensión no dejan nada; los bloqueos ordinarios se siguen borrando (no es una lista de vigilancia).
- **Identificador:** HMAC-SHA-256 con una clave propia (`EVASION_HMAC_KEYS`, versionada; independiente de `AUTH_TOKEN_SECRET` y `MEDIA_URL_SECRET`, ≥ 32 bytes, obligatoria en staging/producción, nunca en la BD ni en Git). En desarrollo/pruebas sin claves se deriva una de `AUTH_TOKEN_SECRET` con etiqueta propia.
- **Registro:** tras la búsqueda del correo con bloqueo de fila (una eliminación concurrente ya está confirmada y visible), se consulta si algún identificador coincide (con todas las versiones de clave configuradas) con una guarda cuya restricción esté **en vigor**. Si es así: correo y contraseña reciben exactamente la misma respuesta que un alta aceptada (202 sin cuerpo) y **no** se envía correo; se registra `register_refused` sin correo, identificador ni huella. En Apple/Google la respuesta es `403 account_disabled`, que solo ve quien tiene un token válido de esa identidad.
- **Estados:** suspensión temporal vigente ⇒ bloquea; expirada ⇒ no bloquea aunque la fila siga; revocada (también por apelación estimada) ⇒ la guarda se libera al momento (digest a `NULL`) y no bloquea; recurrida ⇒ sigue vigente hasta que se resuelva; permanente ⇒ sin fecha artificial (`expires_at = NULL`), bloquea mientras esté en vigor y se libera al revocarse; varias suspensiones ⇒ una guarda por suspensión y bloquea hasta que termina la última.
- **Conservación (PROVISIONAL):** temporal ⇒ `expires_at = ends_at + 180 días` (`EVASION_RETENTION_DAYS`); después la purga (bucle de `safety`) la borra. Durante esos 180 días **no bloquea nada** (la suspensión ya terminó): el plazo se implementó tal como se encargó y la revisión jurídica puede reducirlo, incluso a cero.
- **Rotación de claves:** se añade una versión nueva y se activa; las búsquedas prueban todas las versiones configuradas, las guardas nuevas usan la activa. No es posible volver a calcular las antiguas (no se conserva el correo), así que una versión se conserva mientras haya guardas suyas que **sigan bloqueando**. Al arrancar, `check_key_versions` impide iniciar la API si falta una versión que una guarda en vigor necesita o si una versión ya usada aparece con otro secreto (huella no secreta en `evasion_key_versions`). Nunca se pierde protección en silencio.
- **Fuera:** no existe cambio de correo ni eliminación administrativa de cuentas (la desactivación por CLI conserva la cuenta y el correo ocupado). Si se añade un cambio de correo, deberá crear guardas para los correos anteriores mientras haya una suspensión vigente.

### 3. Presupuesto de códigos por origen (B-02)
- Los fallos acumulados (24 h) se cuentan por **(cuenta, finalidad, origen)**, siendo el origen un HMAC truncado de la IP (la IP no se guarda): 20 por origen. Respaldo por cuenta y finalidad: 60 en total (acota la adivinación distribuida: ≤ 60 intentos/día sobre 10⁶).
- Emisión de códigos (`forgot`, `resend`): 10/h por correo (antes 5) y 4/h por (correo, IP): una sola fuente ya no agota el cupo del titular.
- Residual documentado: un atacante con ≥ 3 orígenes puede alcanzar el respaldo por cuenta (y con ≥ 3 IP el cupo de emisión). Para el lanzamiento público: atestación de dispositivo o CAPTCHA (fuera de alcance sin autorización) o códigos más largos.

### 4. Guardas de PostgreSQL y operación (A-01, A-02)
`statement_timeout` 30 s, `lock_timeout` 10 s e `idle_in_transaction_session_timeout` 60 s por conexión (configurables; los procesos que lo necesitan los elevan con `SET LOCAL`); bucle de retención para las purgas ya definidas; latidos de los bucles en `/health/ready` (detalle en la fase 13).

## Consecuencias
- Un despliegue mal configurado falla al arrancar en lugar de quedar inseguro. Las herramientas y pruebas deben fijar `APP_ENV` (hecho en CI, Makefile, Docker y E2E).
- Se conserva un identificador irreversible ligado a una medida vigente: tratamiento de datos que **requiere validación jurídica** (base jurídica, necesidad y proporcionalidad, plazo, información al usuario, compatibilidad con la supresión, suspensiones permanentes, medidas recurridas o revocadas). Inventario en la [fase 13](../phases/13-hardening-beta-readiness.md).
- Perder una clave de evasión todavía necesaria impide arrancar: hay que tratarla como un secreto de producción con copia segura.
