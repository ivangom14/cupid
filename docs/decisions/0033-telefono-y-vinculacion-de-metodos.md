# ADR 0033: Acceso con teléfono (SMS) y vinculación de métodos de acceso

- Estado: aceptada (Fase 14, bloque 14B, 2026-12-31), **pendiente de validación del propietario**.
- Relacionadas: [0013](0013-identidad-integrada-en-el-backend.md) (identidad propia), [0028](0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md) (guarda contra evasión, límites de códigos), [0032](0032-cuentas-de-prueba-controladas-y-retirada-de-la-demo.md) (cuentas de prueba, correo real). Fase: [14](../phases/14-real-auth-and-demo-removal.md).

## Contexto

cupii ofrecía correo + contraseña y Apple/Google (OIDC, inactivos sin credenciales). El propietario pide además **número de teléfono con código SMS** para registrarse e iniciar sesión, y que una misma cuenta pueda tener varios métodos (correo, teléfono, Apple, Google) gestionables desde la app, sin servicios de identidad externos, sin fusionar cuentas automáticamente y sin enviar SMS reales ni contratar nada durante el desarrollo.

## Decisión

### 1. Teléfono como método de acceso, dentro del módulo `identity`

- `accounts.phone` guarda el número **verificado** en E.164 (`CHECK` de formato, `phone_verified_at` coherente, único entre cuentas no eliminadas). Una cuenta eliminada no conserva número (el `CHECK` de datos personales lo incluye).
- Validación con `phonenumbers` (metadatos de libphonenumber, dependencia nueva): solo números **móviles** (o «fijo o móvil») de las regiones permitidas (`SMS_ALLOWED_REGIONS`, España primero). Fijos, tarificación especial, gratuitos y VoIP se rechazan (`phone_invalid`); otra región, `phone_not_supported`. Esto limita además el fraude por bombeo de SMS.
- **Un único flujo** para alta e inicio: `POST /auth/phone/code` (misma respuesta exista o no el número) y `POST /auth/phone/verify`. Si el número tiene cuenta, entra; si no, crea una cuenta **sin contraseña ni correo** tras aceptar los documentos (`documents_required` no gasta el código). La cuenta nueva no necesita verificar correo; sí declarar la edad (igual que el resto).
- Códigos (`phone_challenges`): 6 dígitos de `secrets`, guardados como HMAC-SHA-256 ligado a finalidad y número; el número solo como HMAC con clave (`phone_hash`). Un solo uso, 10 min, 5 intentos por código, un código vivo por número (y por cuenta al vincular), reenvío que invalida el anterior.

### 2. Antiabuso y coste

- Límites en memoria por IP, por número (HMAC) y por par IP+número (`rate_policy.py`).
- Límites **persistentes** en PostgreSQL (sobreviven a reinicios): enfriamiento de reenvío (`SMS_RESEND_SECONDS`, 60 s), tope diario por número (`SMS_PER_NUMBER_DAILY`, 10) y **tope global diario** (`SMS_DAILY_CAP`, 500) que detiene todo envío al alcanzarse.
- Presupuesto de fallos por número en 24 h (60) con rechazo silencioso; un código para otro número cuenta como fallo.
- Sin enumeración: pedir un código responde igual; solo quien demuestra el número sabe si tenía cuenta. Las respuestas 429 dependen solo de lo que hizo quien pide.

### 3. Proveedor SMS tras un puerto

- Puerto `SmsSender` (`application/ports.py`); los SMS se encolan y se envían **tras el commit** como los correos; un fallo del proveedor se registra (solo tipo y resultado) y el usuario puede reenviar.
- Adaptadores: `disabled` (por defecto: no hay método teléfono), `memory` (solo `test`), `file` (solo `development`: un fichero por SMS en `SMS_FILE_DIR`, nunca en los logs) y `twilio` (Messages API; probado solo con transporte simulado). Cambiar de proveedor es añadir un adaptador, sin tocar los casos de uso.
- Guardas de configuración: `memory`/`file` fuera de su entorno no arrancan; `twilio` exige SID, token y exactamente uno de remitente o Messaging Service. **No se envían SMS reales ni se activa ningún proveedor sin autorización expresa.**

### 4. Vinculación sin fusiones

- Una cuenta tiene cualquier combinación de: correo + contraseña, teléfono, Apple, Google. Todo método se añade **demostrando su titularidad** desde una sesión de esa cuenta: teléfono con código SMS (`/account/phone/code`, `PUT /account/phone`), correo con código por correo y contraseña si no tenía (`/account/email/code`, `PUT /account/email`), primera contraseña de una cuenta social con correo verificado tras inicio de sesión reciente (`/account/password/setup`), Apple/Google con token del proveedor (ya existía).
- Si el método pertenece a otra cuenta: `409 phone_in_use` / `email_in_use` / `identity_in_use` **después** de la prueba (antes revelaría el dato), el código se quema y **nada se mueve ni se fusiona**. Para el correo, el dueño recibe el aviso «ya tienes cuenta» y quien pide no recibe código (misma respuesta 202).
- Nunca se vincula por coincidencia de correo declarado por un proveedor. Una cuenta con correo sin verificar solo se considera desechable (y puede ser reemplazada o purgada) si **no tiene ningún otro método** (ni teléfono ni identidad); si lo tiene, OIDC responde `link_required` y la purga la conserva.
- **Nunca sin método**: cuentan como métodos el teléfono verificado, cada identidad y la contraseña solo si el correo está verificado. Quitar teléfono, identidad o contraseña (`/account/password/removal`, pide la actual) se rechaza con `409 last_sign_in_method` si no queda otro.
- Las cuentas de prueba (`*full@example.com`) no reciben SMS (la petición responde igual y no envía) ni pueden añadirse como correo.
- Guarda B-01: el número de una cuenta suspendida que se elimina se guarda como HMAC (`identifier_kind = 'phone'`) y bloquea la nueva alta mientras dure la suspensión.

## Consecuencias

- Migración `0018` (columnas y tabla nuevas, sin cambiar el significado de filas existentes; reversible).
- `AuthProviders` añade `phone` y `phoneRegions`; `Account.methods` añade `phone { hint, linkedAt }` (número enmascarado).
- Para producción hace falta contratar un proveedor (p. ej. Twilio con Messaging Service y registro de remitente), lo que tiene coste y requiere autorización. Hasta entonces el método aparece desactivado.
- Limitaciones: sin verificación de que el número no sea reciclado por el operador (un número reasignado da acceso a la cuenta anterior: se mitigará con avisos y caducidad cuando haya datos); sin límite por dispositivo (no hay identificador de dispositivo fiable sin atestación); sin CAPTCHA.

## Adenda (2026-12-31): solo correo y teléfono visibles al cerrar la Fase 14

Decisión del propietario: hasta nuevo aviso la app solo ofrece **correo** y **teléfono**. Apple y Google siguen implementados y probados (API y app), pero se ocultan con un único interruptor del cliente, `SOCIAL_SIGN_IN_VISIBLE = false` en `apps/mobile/src/config/authMethods.ts`:

- La portada solo muestra «Continuar con teléfono» y «Continuar con correo», ambos en el pie fijo, sin desplazamiento; la escena animada ocupa el hueco libre (de 176 a 300 px) y se omite si no cabe.
- «Métodos de acceso» no ofrece vincular Apple/Google; una identidad ya vinculada se sigue mostrando para poder desvincularla.
- La API no cambia: `/auth/providers` sigue informando `apple`/`google` según sus credenciales. Reactivarlos = poner el interruptor a `true` (y configurar credenciales); sus pruebas siguen ejecutándose con el interruptor encendido.
- Twilio en cuenta de prueba no sirve para cupii: solo admite plantillas fijas (error 572006, «Invalid template name»), no texto propio. Para SMS reales hace falta una cuenta de pago o el proveedor que se autorice.

