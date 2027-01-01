# ADR 0034: Autenticación reforzada (TOTP) para el equipo de moderación y administración

- Estado: aceptada (Fase 15, 2026-12-31), **pendiente de validación del propietario**.
- Relacionadas: [0022](0022-moderacion-denuncias-medidas-y-administracion.md) (roles, panel, auditoría), [0028](0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md) (B-04: la puerta de MFA no se desactiva en entornos desplegados). Fase: [15](../phases/15-production-readiness.md).

## Contexto
Desde la Fase 8 la API administrativa responde `503 admin_mfa_required` en staging y producción porque no existía un segundo factor. Consecuencia: **no se podía moderar fuera de desarrollo**, lo que bloquea cualquier beta con personas reales (Apple 1.2 y Google UGC exigen atender denuncias). El encargo pide «autenticación reforzada para administradores» sin servicios externos ni criptografía propia.

## Decisión
1. **TOTP (RFC 6238)** con la implementación de `cryptography` (`hazmat.primitives.twofactor.totp`, ya instalada como dependencia de `pyjwt[crypto]`): SHA-1, 6 dígitos, 30 s, tolerancia ±1 paso. Sin dependencias nuevas. Passkeys (WebAuthn) quedan como mejora futura.
2. **Secreto cifrado en reposo** con AES-256-GCM (`AESGCM` de `cryptography`), clave `ADMIN_MFA_ENCRYPTION_KEYS[<versión>]` fuera de la BD, independiente de los demás secretos y **obligatoria en staging/producción** (la API no arranca sin ella). Datos asociados = id de cuenta + versión (un cifrado no se puede trasladar a otra cuenta). Rotación por versiones, como las claves de evasión.
3. **Alta solo por CLI** (`make admin-mfa-enroll ID=…`): la cuenta debe tener un rol vigente; la CLI muestra una sola vez la URI `otpauth://` (sin correo en la etiqueta), el secreto y 10 códigos de recuperación (80 bits aleatorios, guardados solo como SHA-256, de un solo uso). El factor queda `pending` hasta el primer código correcto. Baja: `make admin-mfa-reset ID=… CONFIRM=yes`. No hay endpoints de alta.
4. **Sesión elevada**: `POST /admin/mfa/verify` (o `/recovery`) eleva la sesión de inicio de sesión actual (`admin_mfa_sessions`, borrada en cascada con la sesión) durante `ADMIN_MFA_SESSION_HOURS` (12 h). Anti-repetición por paso (`last_used_step`), bloqueo tras 5 fallos de 15 min que se dobla con cada nuevo bloqueo en 24 h (hasta 24 h; revisión final de la Fase 15), límites de tasa y auditoría de cada intento.
5. **`require_admin`**: en `ADMIN_MFA_ENFORCED_ENVS` (staging y producción, no desactivable) **o** si la cuenta tiene un factor activo, exige sesión elevada (403 `admin_mfa_required` / `admin_mfa_not_enrolled`). Desaparece el 503. Las medidas de alto impacto siguen exigiendo además el inicio de sesión reciente (15 min). Retirar un rol borra las elevaciones de esa cuenta.

## Consecuencias
- El panel puede operar en staging con MFA real; en producción sigue **sin servirse** `/admin/` (decisión de la Fase 13): hará falta decidir dónde se aloja el panel (p. ej. dominio interno) antes de producción.
- Riesgo operativo: perder la clave de cifrado obliga a reinscribir a todo el equipo (no se pierde ningún dato de usuarios). La clave debe estar en el gestor de secretos del despliegue (pendiente de contratar).
- No protege frente a un superusuario de la BD ni frente a un equipo comprometido con la sesión abierta.
