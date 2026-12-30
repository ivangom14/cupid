# Proveedores de acceso y correo: qué hay, qué falta y cómo activarlo (Fase 14)

Estado real a 2026-12-30. Decisiones: [ADR 0013](decisions/0013-identidad-integrada-en-el-backend.md) y [ADR 0032](decisions/0032-cuentas-de-prueba-controladas-y-retirada-de-la-demo.md). **No se ha contratado ningún servicio ni se ha probado ningún proveedor real**: cada sección dice qué cuenta o credencial externa hace falta.

## Resumen

| Método | Código | Probado | Qué falta para usarlo de verdad |
|---|---|---|---|
| Correo + contraseña | ✅ API + app (iOS, Android, web) | ✅ automático (pytest con PostgreSQL real, Jest) | Un relé SMTP real para los códigos (abajo). En local: Mailpit. |
| Verificación por código | ✅ 6 dígitos, HMAC en BD, caduca a los 30 min, 5 intentos | ✅ automático | Relé SMTP. |
| Recuperación de contraseña | ✅ código de 15 min, cierra todas las sesiones | ✅ automático | Relé SMTP. |
| Google (OIDC) | ✅ API (`id_token` + JWKS + `nonce`) y app (`expo-auth-session`) | ✅ automático con tokens de prueba firmados localmente | Proyecto de Google Cloud con pantalla de consentimiento y 3 *client ids*; *development build* para iOS/Android. |
| Apple (OIDC) | ✅ API y app **solo iOS nativo** (`expo-apple-authentication`) | ✅ automático con tokens de prueba | Cuenta Apple Developer (de pago), capacidad *Sign in with Apple*, build nativa. Web/Android pendientes. |
| Passkeys / teléfono | ❌ no implementados | — | Ver «Extensibilidad». |

Las cuentas `*full@example.com` no usan nada de esto para recibir correo: ver [TEST_ACCOUNTS.md](TEST_ACCOUNTS.md).

## Correo transaccional (SMTP)

La API envía solo correos de identidad: código de verificación, código de recuperación, «ya tienes cuenta» (anti-enumeración), contraseña cambiada y cuenta eliminada. Plantillas en `identity/infrastructure/email_templates.py` (texto + HTML con la marca, sin imágenes remotas ni píxeles de seguimiento). Se envían **después** del commit en segundo plano; un fallo de entrega nunca bloquea la respuesta ni revela si la cuenta existe.

**Proveedor**: cualquiera con SMTP autenticado y TLS (p. ej. Amazon SES, Postmark, Brevo, Mailgun, el relé de Google Workspace…). Elegirlo y contratarlo es decisión del propietario.

Pasos:

1. Dar de alta el proveedor y **verificar el dominio de envío** (p. ej. `mail.cupii.app`): registros **SPF** (`v=spf1 include:<proveedor> -all`), **DKIM** (las claves que entrega el proveedor) y **DMARC** (`v=DMARC1; p=quarantine; rua=mailto:dmarc@<dominio>`; subir a `p=reject` tras comprobar los informes).
2. Crear credenciales SMTP **solo para la API** y guardarlas en el gestor de secretos del entorno (nunca en Git).
3. Variables de la API:

| Variable | Valor |
|---|---|
| `EMAIL_BACKEND` | `smtp` (obligatorio en staging/producción; `console` solo desarrollo, `memory` solo pruebas) |
| `SMTP_HOST` / `SMTP_PORT` | Los del proveedor (587 con STARTTLS o 465 con TLS implícito) |
| `SMTP_STARTTLS=true` **o** `SMTP_SSL=true` | Exclusivos. Un relé no local sin uno de ellos impide arrancar. |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | Credenciales del proveedor |
| `EMAIL_FROM` | `cupii <no-reply@mail.cupii.app>` (staging/producción rechazan `.local`, `localhost` y `example.com`) |
| `EMAIL_REPLY_TO` | Opcional: buzón de soporte atendido |
| `SMTP_TIMEOUT_SECONDS` | 10 por defecto |
| `EMAIL_MAX_ATTEMPTS` / `EMAIL_RETRY_BASE_SECONDS` | 3 intentos, espera 2 s, 4 s… solo en fallos transitorios (desconexión, 4xx, tiempo agotado); un 5xx permanente no se reintenta. Todos los intentos usan el mismo `Message-ID`. |

4. Comprobar en staging con una dirección propia (no automatizado: **no se envían correos reales sin autorización**): registro → llega el código; «olvidé mi contraseña» → llega el código; cabeceras SPF/DKIM `pass` en el correo recibido.

**Control de abuso ya activo**: límites por IP y por cuenta en registro, reenvío y recuperación; presupuesto de fallos de códigos por (cuenta, finalidad, origen); respuestas idénticas para cuentas existentes e inexistentes; registro de entrega sin destinatario, asunto ni cuerpo (`email sent` / `email delivery failed` con tipo, intentos y clase de error).

Pendiente: los rebotes y quejas del proveedor (webhooks) no se procesan todavía; una dirección que rebota sigue recibiendo intentos. Hace falta elegir proveedor para implementarlo.

## Google

**API** (`GOOGLE_CLIENT_IDS`): lista JSON con **todos** los *client ids* cuyo `aud` se acepta (web, iOS y Android). Vacía = Google desactivado (la app no muestra el botón).

**App** (variables públicas, no son secretos): `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID`, `EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID`, `EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID`. `app.config.ts` registra el esquema invertido de los ids de iOS/Android para el retorno.

Pasos en Google Cloud Console:

1. Crear el proyecto y la **pantalla de consentimiento OAuth** (tipo «Externo», nombre cupii, dominio, política de privacidad; ámbitos `openid email profile`). En modo «Prueba» solo entran los usuarios de prueba añadidos; publicarla exige la verificación de Google.
2. Crear tres credenciales «ID de cliente OAuth»:
   - **Web**: orígenes JavaScript autorizados = el origen de la app web (p. ej. `https://app.cupii.app`; en local por Tailscale, `https://<host>.ts.net`). URI de redirección autorizada = `<origen>/auth`.
   - **iOS**: *bundle id* `app.cupii.mobile`.
   - **Android**: paquete `app.cupii.mobile` y la huella SHA-1 del certificado de firma (EAS: `eas credentials`).
3. Poner los tres ids en `GOOGLE_CLIENT_IDS` (API) y en las variables `EXPO_PUBLIC_GOOGLE_*` (app) de cada entorno: desarrollo, staging y producción deben tener **proyectos o credenciales separados**.
4. iOS/Android: Google no funciona en Expo Go (el esquema de retorno no existe allí); hace falta un *development build* (`eas build --profile development`), que requiere cuenta de Expo/EAS.

Flujo: la API emite un `nonce` (`POST /auth/oidc/nonce`), la app lo pasa a Google (web: `id_token` implícito; nativo: código + PKCE y canje en el dispositivo), y envía el `id_token` a la API, que comprueba firma (JWKS), emisor, audiencia, caducidad, `nonce` de un solo uso y `email_verified`. Cuenta nueva ⇒ se piden los documentos legales; correo ya registrado con contraseña ⇒ 409 `link_required` (nunca se vincula por correo; se vincula desde «Cuenta y seguridad» con la sesión iniciada).

## Apple

**API** (`APPLE_CLIENT_IDS`): el *bundle id* (`app.cupii.mobile`) y, para web, el *Services ID*.

**App**: `EXPO_PUBLIC_APPLE_SIGN_IN=true` muestra el botón en iOS; con esa variable, `app.config.ts` declara `usesAppleSignIn` en la build de iOS.

Pasos:

1. Cuenta **Apple Developer Program** (de pago: no contratada).
2. Activar la capacidad *Sign in with Apple* en el App ID `app.cupii.mobile` y generar la build nativa (EAS).
3. **Relé privado de correo**: si la persona oculta su correo, Apple da una dirección `@privaterelay.appleid.com`. Para que reciba nuestros correos hay que registrar el dominio de envío y `EMAIL_FROM` en *Certificates, Identifiers & Profiles → Services → Sign in with Apple for Email Communication* (con SPF/DKIM correctos). Sin eso, esas personas no reciben códigos (su cuenta ya llega verificada por Apple, así que pueden entrar; solo no reciben avisos de seguridad por correo).
4. **Pendiente**: Apple exige revocar el token al eliminar la cuenta (`/auth/revoke`), lo que requiere una clave privada de *Sign in with Apple* (`.p8`), el *Key ID* y el *Team ID*. No implementado hasta tener esa clave; necesario antes de publicar en la App Store.
5. **Pendiente**: Apple en web y Android (Services ID, dominio verificado y URL de retorno). La API ya acepta el `aud` del Services ID; falta el flujo de la app.

Datos que se guardan: solo `proveedor:sujeto` (identificador estable de Apple), el correo si llega verificado y nunca el nombre si no se envía. El correo de relé se trata como cualquier otro: nunca se usa para vincular cuentas.

## Sesiones y seguridad (sin cambios en la Fase 14, revisado)

- Contraseñas con Argon2id (RFC 9106, rehash al iniciar sesión si cambian los parámetros); comprobación opcional de contraseñas filtradas por k-anonimato (desactivada).
- Acceso: JWT HS256 de 10 min comprobado contra la sesión en BD en cada petición. Refresco: token opaco rotatorio con detección de reutilización (revoca la familia), inactividad 30 días, máximo 90.
- Web: refresco solo en cookie `HttpOnly; Secure; SameSite=Strict` + cabecera `X-Cupii-Client` y comprobación de `Origin` (CSRF). Nativo: `expo-secure-store`. El token de acceso solo en memoria.
- «Cuenta y seguridad»: cambiar contraseña (cierra las demás sesiones), ver dispositivos/sesiones, cerrar una o todas las demás, vincular/desvincular Google/Apple (sin dejar la cuenta sin método de acceso), eliminar la cuenta.
- Límites de tasa en memoria por proceso (una instancia); varias instancias exigirían moverlos a PostgreSQL.

## Entornos

| Entorno | Correo | Google/Apple | Cuentas de prueba |
|---|---|---|---|
| development | Mailpit (`make mail-up`) o `console` | Opcional con credenciales de desarrollo | Permitidas (`123456ivan`) |
| test | `memory` (nunca sale nada) | Tokens firmados por la prueba | Permitidas |
| staging | SMTP real obligatorio, dominio real | Credenciales propias de staging | Solo con `TEST_ACCOUNTS_ENABLED=true` + `TEST_ACCOUNT_PASSWORD` propia |
| production | SMTP real obligatorio, dominio real | Credenciales propias de producción | **Nunca** (la API no arranca si se activan) |

La API no arranca en staging/producción sin `AUTH_TOKEN_SECRET`, `EVASION_HMAC_KEYS`, cookie `Secure`, SMTP con TLS y remitente real, ni con las cuentas de prueba activadas en producción.

## Extensibilidad (analizada, no implementada)

- **Passkeys (WebAuthn)**: encaja como un método más de `methods` junto a `password` e `identities`. Requiere una biblioteca auditada en la API (p. ej. `webauthn` de Duo Labs), dominio asociado (`apple-app-site-association`, `assetlinks.json`) y un módulo nativo; ninguna criptografía propia.
- **Teléfono (SMS/OTP)**: requiere un proveedor de SMS de pago y controles de fraude de tarifas; reutilizaría el modelo de códigos de un solo uso. No se añade sin aprobación.
