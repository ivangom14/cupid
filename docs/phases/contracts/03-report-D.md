# Informe D — Revisión de seguridad y pruebas adversariales (Fase 3)

Alcance: `apps/api/src/cupid_api/modules/identity/**`, `core/{config,errors}.py`, `main.py` y, en la app, `data/http`, `data/auth`, `session/AuthProvider.tsx`, `data/storageScope.ts` (lectura de código; sin editar producción).
Pruebas nuevas: `apps/api/tests/security/` (6 ficheros, PostgreSQL real `cupid_test`). Resultado real: **175 passed, 2 skipped, 4 xfailed** en `tests/security`; `make check-api` completo: **688 passed, 2 skipped, 4 xfailed** (ruff, format y mypy limpios). No se ejecutó nada en dispositivo; la parte móvil es revisión de código (las pruebas Jest existentes de C no se han reejecutado aquí).

## Estado tras las correcciones (orquestador, 2026-12-09)

Corregidos y con prueba en verde (sin `xfail`): **F-01** (login sin sesión hasta verificar → 403 `email_not_verified`; verificación exige código **y** contraseña vigente; revoca sesiones previas), **F-03** (límite por correo+IP y tope global por correo), **F-05** (tope acumulado de 20 códigos fallidos por cuenta y propósito en 24 h), **F-06** (`null` en CORS rechazado siempre, `*` en staging/producción, STARTTLS obligatorio con credenciales SMTP), **F-09** (la app cierra la sesión local ante un 401 de sesión revocada tras un único intento de renovación). Pendientes informativos: F-07 (tope de cuerpo en el proxy), F-08 (límite por proceso y `trusted_proxy_hops`).

## Hallazgos (texto original de la revisión)

### F-01 (Medio-alto) Pre-secuestro de cuenta: la sesión abierta antes de verificar sobrevive a la verificación
- Dónde: `service.py:408` (`login` emite sesión con el correo sin verificar, por contrato) y `service.py:373` (`verify_email` no revoca sesiones ni invalida la contraseña previa).
- Ataque: el atacante registra el correo de la víctima con su contraseña, inicia sesión (200 con `requirements: [verify_email]`). Si el titular introduce después el código que le llegó (o lo reenvía), la cuenta queda verificada **con la contraseña y la sesión del atacante vivas**. (Si la víctima se registra ella misma, `register` sí revoca y sustituye: probado, sin fallo.)
- Evidencia: `test_tokens_and_csrf.py::test_pre_hijack_session_and_password_do_not_survive_owner_verification` (xfail strict). Control en verde: `test_owner_registering_after_pre_registration_takes_over`.
- Corrección: (a) `login` no emite sesión mientras `email_verified_at is None` en cuentas de contraseña (devolver 403 `verify_email_required` + reenviar código) o, mínimo, (b) en `verify_email`, si `email_verified_at` era NULL, `revoke_sessions(account.id, "email_verified")` antes de abrir la sesión y marcar la contraseña como no confiable (p. ej. guardar el hash en el reto y promoverlo a `password_credentials` solo al verificar). Requiere decidir si se cambia el contrato (login con requisitos pendientes).

### F-03 (Medio) Bloqueo dirigido de la víctima (DoS) por límite solo por correo
- Dónde: `rate_policy.py:17` (`login` 10/15 min por correo HMAC) + `service.py:107-120`; igual en `verify`, `reset`.
- Ataque: 10 intentos fallidos desde cualquier IP bloquean 15 min el inicio de sesión de ese correo, incluso con la contraseña correcta y desde la IP del titular; repetible indefinidamente.
- Evidencia: `test_enumeration_and_bruteforce.py::test_attacker_cannot_lock_victim_out_of_login` (xfail strict).
- Corrección: contar por (correo, IP) con umbral bajo y mantener un tope global por correo mucho mayor (p. ej. 100/h), o retardo progresivo en lugar de rechazo; no contar los intentos con éxito.

### F-05 (Bajo) Presupuesto de adivinación de códigos de 6 dígitos
- Los reenvíos reinician `attempts`; con los límites por defecto el techo medido es **40 intentos/hora por buzón** (`test_guess_budget_per_hour_under_default_limits_is_bounded`), ≈ 0,7 % de acierto tras una semana ininterrumpida contra un correo concreto (registro/reset). Los 5 intentos por código, el bloqueo concurrente y el uso único están verificados.
- Corrección: contador acumulado de fallos por cuenta y propósito (p. ej. 20 por 24 h, tras lo cual se exige esperar o cambiar de canal) o códigos de 8 dígitos.

### F-06 (Bajo) Configuración de producción permisiva
- `config.py` acepta en producción `smtp_username/password` con `smtp_starttls=False` (login SMTP en claro; `email_senders.py` no soporta SMTPS) y `cors_origins=["null"]` (el CSRF de `cookies.py:45` compara con `cors_origins`, así que `Origin: null` pasaría). Evidencia: `test_production_rejects_cleartext_smtp_auth_and_null_origin` (2 xfail strict).
- Corrección: en staging/producción exigir `smtp_starttls=True` si hay credenciales y rechazar `null`/`*` en `cors_origins`.

### Informativos
- F-07 No hay tope de tamaño de cuerpo en la app (5 MB de JSON se parsean y se rechazan con 422): delegar en el proxy (`test_multi_megabyte_body_is_handled_without_server_error`).
- F-08 `*` en CORS solo se rechaza en producción (en staging la comprobación CSRF fallaría cerrada); con `trusted_proxy_hops=0` detrás de un proxy todos los clientes comparten el límite por IP (40 logins/15 min): documentar/avisar en despliegue. El limitador es por proceso (ADR 0013) y su barrido solo purga claves caducadas (`rate_limiter.py:8`).
- F-09 App: un 401 `session_revoked` en una petición autenticada (`sessionManager.ts` `authorized`) no cierra la sesión local hasta la siguiente renovación (<=10 min); el servidor ya deniega, solo es UX. `signOut` conserva datos locales por ámbito en AsyncStorage sin cifrar (decisión documentada; relevante en dispositivos compartidos).
- Starlette emite `Access-Control-Allow-Credentials` en respuestas de orígenes no permitidos, sin `Allow-Origin` (inocuo).

## Verificado sin hallazgos (con prueba)
- Enumeración: register (nuevo/verificado/sin verificar), resend, forgot, verify, reset y login devuelven estado, cuerpo y cabeceras idénticos; una verificación Argon2 en todos los caminos de login/registro; 422 de contraseña independiente de la existencia; correo normalizado sin duplicados; OIDC nunca vincula por correo y un correo de proveedor no verificado no reclama la dirección.
- Fuerza bruta: 5 intentos por código también en concurrencia (30 simultáneos), código de uso único y caducidad, verificación concurrente del mismo código abre una sola sesión; límites por IP/correo con `Retry-After`; `X-Forwarded-For` ignorado con 0 saltos y solo la entrada derecha con proxy de confianza; tope de correo masivo por buzón con IP rotatoria.
- Refresh: rotación, 409 en gracia sin efectos, reutilización tras la gracia revoca solo esa sesión, 6 refresh simultáneos -> 1 ganador, tokens/códigos solo como hash; refresh y acceso muertos tras logout, reset, cambio de contraseña (solo las otras), eliminación (reuso del correo = cuenta nueva sin alias), deshabilitación, caducidad inactiva y absoluta.
- JWT: alg none, HS512, confusión RS256, secreto ajeno/dev, aud/iss/sid/sub incorrectos o ausentes, caducado, `sid` de otra cuenta, token solo por cabecera Bearer.
- CSRF/CORS: cookie sin cabecera, sin Origin, Origin ajeno/`null`/con barra/https/subdominio falso, cliente nativo; rechazos sin consumir el token; CORS sin `Allow-Origin` para orígenes ajenos; cookie Strict/HttpOnly/Secure/path; `no-store` en respuestas.
- OIDC (15 variantes de token falso, nonce de un solo uso/expirado/inexistente/de otro proveedor, confusión de proveedor, carrera con un nonce, identidad ya en uso, desvinculación y último método, cuenta deshabilitada, sustitución de cuenta sin verificar).
- BOLA (sesiones, revoke-others, `/account` con cabeceras/ids ajenos), campos expuestos de `Account`/sesiones, ausencia de PII/secretos en logs, `security_events` y errores 422/500; 80 casos de entrada hostil (NUL, sustitutos sueltos, SQLi, plantillas, Unicode, 5 000 caracteres) sin ningún 5xx.
- Configuración (staging/producción: secreto, longitud, cookie, console/memory, sandbox, Argon2, repr sin secretos, docs ocultas) y aislamiento del sandbox `/me` (la cabecera dev no autentica `/account`, el Bearer no autentica `/me`, ausente sin doble activación).
- App (código): refresh solo en SecureStore (`AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY`) o cookie, acceso solo en memoria, sin `console`, sin `X-Dev-User-Id`, single-flight y un único reintento (sin bucles), borrado de tokens ante 401, `credentials: 'include'` solo en `/auth/*`, https obligatorio en producción, claves por ámbito.
