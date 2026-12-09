# ADR 0013 — Identidad y autenticación integradas en el backend (FastAPI + PostgreSQL)

- Estado: aceptada (Fase 3A, 2026-12-09)
- Relacionadas: [0002](0002-stack-backend-fastapi.md), [0004](0004-postgresql-fuente-de-verdad.md), [0010](0010-sandbox-con-doble-activacion-explicita.md)

## Contexto

La Fase 3 necesita cuentas reales, verificación de correo, recuperación, sesiones móviles y web, mayoría de edad declarada, consentimientos versionados y preparación para Apple y Google. El propietario prefiere conservar el control del backend y de PostgreSQL, sin servicios de pago y sin criptografía propia.

## Alternativas (resumen)

| Criterio | A. Integrada (FastAPI + librerías) | Supabase Auth | Firebase Auth | Auth0 | Keycloak (autohospedado) |
|---|---|---|---|---|---|
| Seguridad | Buena si se usan librerías mantenidas y se prueba; responsabilidad nuestra | Buena | Buena | Muy buena | Muy buena |
| Coste operativo | Ninguno extra | Gratis limitado / de pago | Gratis limitado; SMS de pago | De pago al crecer | Servidor JVM extra que operar |
| Dependencia del proveedor | Ninguna | Media (GoTrue + su esquema) | Alta | Alta | Baja |
| Datos en nuestro PostgreSQL | Sí, con nuestras restricciones | Esquema propio `auth.*` | No | No | Su propia BD |
| Expo / React Native | Fetch + `expo-secure-store` | SDK JS | Requiere build nativa | SDK, web view | OIDC con navegador |
| FastAPI | Nativo | Validación de JWT externos | Validación de JWT externos | Validación de JWT externos | Validación de JWT externos |
| Apple / Google | Validación de ID tokens OIDC (PyJWT + JWKS) | Integrado | Integrado | Integrado | Integrado |
| Pruebas locales | Total (pytest + PostgreSQL real + Mailpit) | Emulador local | Emulador | Solo nube | Contenedor pesado |

## Decisión

**Alternativa A.** Módulo `identity` en el monolito modular, persistido en PostgreSQL con SQLAlchemy/Alembic, usando solo primitivas y librerías consolidadas:

- **Contraseñas:** Argon2id con `argon2-cffi` (perfil RFC 9106 de baja memoria: t=3, m=64 MiB, p=4; parámetros configurables y rehash automático al iniciar sesión si cambian). Mínimo 10 caracteres, máximo 128, sin reglas de composición; lista local de contraseñas comunes y rechazo si contiene el correo; adaptador opcional de contraseñas filtradas por *k-anonimato* (desactivado por defecto, no envía la contraseña).
- **Sesiones:** token de acceso JWT corto (10 min, HS256 con `AUTH_TOKEN_SECRET`, `iss`/`aud`/`exp`/`sid` verificados con PyJWT) **más** comprobación en BD de que la sesión sigue viva (revocación inmediata). Token de renovación opaco de 256 bits, guardado solo como SHA-256, **rotado en cada uso**, con detección de reutilización (reutilizar uno ya rotado revoca la sesión entera) y ventana de gracia de 15 s para peticiones concurrentes (409 `refresh_conflict`, el cliente reintenta). Caducidad por inactividad 30 días y absoluta 90 días.
- **Móvil:** renovación en `expo-secure-store` (Keychain/Keystore); acceso solo en memoria. **Web:** renovación en cookie `HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth`, acceso en memoria; CSRF mitigado con SameSite, cabecera obligatoria `X-Cupii-Client: web` (fuerza *preflight*) y comprobación de `Origin` contra la lista CORS. Nada sensible en `localStorage`.
- **Códigos de correo** (verificación y recuperación): 6 dígitos, un solo uso, caducidad 15 min (verificación 30 min), máximo 5 intentos por código, guardados como HMAC-SHA-256 con secreto del servidor; nunca en logs. Tope de 20 fallos por cuenta y propósito en 24 h; al superarlo se responde el mismo 400 genérico `invalid_or_expired_code` que con un código erróneo (un 429 solo en cuentas reales permitiría enumerarlas; revisión E-01). Una recuperación por «olvidé mi contraseña» de una cuenta sin verificar anula el código de verificación pendiente y retira las aceptaciones registradas antes de demostrar la titularidad (E-06).
- **Apple y Google:** el cliente obtiene un ID token nativo; el servidor emite un *nonce* de un solo uso y valida firma (JWKS), `iss`, `aud`, `exp`, `iat` y `nonce` con PyJWT. Identidad = `(proveedor, sub)`. **Nunca** se vincula por coincidencia de correo: si el correo verificado coincide con una cuenta existente se responde `link_required` y la vinculación es explícita desde una sesión iniciada.
- **Correo:** puerto `EmailSender` con adaptadores SMTP (Mailpit en desarrollo), memoria (pruebas) y consola (solo desarrollo, explícito). En staging/producción el SMTP exige STARTTLS salvo un relé en *loopback*, con o sin credenciales (E-05); los fallos de envío solo registran la clase del error, nunca el destinatario (E-04).
- **Límites de frecuencia:** en memoria por instancia (IP y correo cifrado con HMAC). Antes de varias réplicas se moverán a PostgreSQL o, si se mide la necesidad, a Redis (ADR futuro).

## Consecuencias

- (+) Sin costes ni dependencia de proveedor; datos y restricciones en nuestro PostgreSQL; todo probable localmente.
- (−) Somos responsables de mantener el sistema: revisión de seguridad antes de la beta (Fase 12–13), actualización de dependencias y pruebas adversariales en CI.
- (−) El *rate limiting* por instancia no basta con varias réplicas (documentado).
- Nuevas dependencias: `argon2-cffi`, `pyjwt[crypto]`, `email-validator` (API); `expo-secure-store`, `expo-apple-authentication` (móvil). Google en la app requiere una *development build* y `@react-native-google-signin/google-signin` (recomendado por Expo); no se añade hasta tener credenciales.
- Migrar más adelante a un proveedor OIDC sigue siendo posible: la cuenta tiene un `id` estable independiente del correo y de los proveedores.
