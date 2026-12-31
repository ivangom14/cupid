# Contrato 14B — Teléfono y vinculación de métodos de acceso (app móvil)

Fase: 14 · bloque **14B** ([documento de fase](../14-real-auth-and-demo-removal.md), [ADR 0033](../../decisions/0033-telefono-y-vinculacion-de-metodos.md)).
La API ya está hecha y el contrato generado (`apps/mobile/src/contracts/api.generated.ts`, **no editar a mano**).

## Reparto de archivos

| Subagente | Archivos exclusivos |
|---|---|
| Orquestador | `apps/api/**`, `contracts/**`, `docs/**`, `README.md`, `CLAUDE.md`, `CHANGELOG`, `.env.example` |
| Móvil (Sonnet) | `apps/mobile/**` salvo `src/contracts/*.generated.ts` y `tsconfig.json` |

## API disponible (todas JSON camelCase; errores `application/problem+json` con `code`)

Públicas (`/api/v1/auth`):
- `GET /providers` → `AuthProviders { emailPassword, apple, google, phone, phoneRegions: string[] }`.
- `POST /phone/code` `{ phone, region? }` → 202 `PhoneCodeSent { status: 'sent', resendAfterSeconds, expiresInSeconds }`. **Misma respuesta exista o no el número.** Errores: 422 `phone_invalid` | `phone_not_supported`; 429 `rate_limited` (cabecera `Retry-After`); 404 `provider_disabled`.
- `POST /phone/verify` `{ phone, region?, code, acceptedDocuments? }` → 200 `AuthResult` (inicia sesión si el número tiene cuenta; si no, crea la cuenta). Cuenta nueva sin documentos ⇒ 422 `documents_required` **sin gastar el código** (pedir aceptación y reintentar con el mismo código). Otros: 400 `invalid_or_expired_code`, 403 `account_disabled`, 409 `invalid_request` (carrera: reintentar).
- `phone` es el texto tecleado (nacional o con `+prefijo`); `region` es el país elegido (ISO alfa-2, p. ej. `ES`). El servidor normaliza a E.164; el cliente solo valida por UX (dígitos, longitud razonable).

Autenticadas (`/api/v1/account`, token de acceso):
- `POST /phone/code` `{ phone, region? }` → 202 `PhoneCodeSent` (vincular o cambiar número).
- `PUT /phone` `{ phone, region?, code }` → 200 `Account`. 409 `phone_in_use` (el número es de otra cuenta: nunca se fusiona), 400 `invalid_or_expired_code`.
- `DELETE /phone` → 200 `Account`; 409 `last_sign_in_method`.
- `POST /email/code` `{ email }` → 202 `Accepted` (si la dirección ya es de otra cuenta, la respuesta es igual y no llega código: decir «Si la dirección está disponible, te llegará un código»). 409 `email_already_set`, 422 `email_reserved`/`email_invalid`.
- `PUT /email` `{ email, code, password? }` → 200 `Account`. `password` obligatoria si `methods.password === false` (422 `password_required`, o errores de política de contraseña: no gastan el código). 409 `email_in_use`, 400 `invalid_or_expired_code`.
- `POST /password/removal` `{ currentPassword }` → 200 `Account`. 401 `invalid_credentials`, 409 `last_sign_in_method`, 409 `no_password_credential`.
- Ya existían: `POST/DELETE /identities/{apple|google}` (409 `identity_in_use`, `last_sign_in_method`), `PUT /password`, sesiones, eliminación.
- `Account.methods = { password: boolean, identities: LinkedIdentity[], phone: { hint: string, linkedAt } | null }`. `hint` ya viene enmascarado (`+34 ••• ••• 678`): mostrarlo tal cual.
- Una cuenta solo con teléfono tiene `email: null` y no necesita verificar correo (requisitos: solo edad/documentos).

## Experiencia

1. **Portada (`/auth`)**: conservar identidad (fondo crema/lila, `LandingHero`, tipografía, botones redondeados). Sin saturar:
   - `LandingHero` + eslogan.
   - Botones: «Continuar con Apple», «Continuar con Google», «Continuar con teléfono», separador «o», «Continuar con correo» (lleva a `/auth/register`), y enlace «Ya tengo cuenta: iniciar sesión».
   - Un método no operativo (`providers.x === false`) se muestra **desactivado** (nunca simula funcionar); el aviso «Muy pronto podrás entrar con …» enumera solo los métodos desactivados y desaparece cuando todos están activos. Quitar el texto «De momento, usa tu correo» solo si el correo no es el único activo (adaptar la frase: «De momento, usa tu correo o tu teléfono» cuando el teléfono esté activo).
   - Acciones principales visibles a 320×568 (si no caben, que el desplazamiento sea natural y el botón principal quede en `footer`).
2. **Teléfono (`/auth/phone`, nuevo)**: un solo flujo para registro e inicio.
   - Paso 1: selector de prefijo (por defecto España +34; lista corta y legible de `providers.phoneRegions` con bandera emoji, nombre en español y prefijo; si la lista es larga, buscador) + campo numérico (`keyboardType="phone-pad"`, `autoComplete="tel"`, `textContentType="telephoneNumber"`). Botón «Enviarme un código».
   - Paso 2: código de 6 dígitos (`textContentType="oneTimeCode"`, `autoComplete="sms-otp"`, teclado numérico), número enmascarado visible con «Cambiar número», «Reenviar código» con cuenta atrás (`resendAfterSeconds`; respetar `Retry-After` en 429), botón «Continuar».
   - Si el servidor responde `documents_required`: mostrar `DocumentChecks` (como en la portada con Apple/Google) y reintentar con el mismo código.
   - Errores en español, sin datos sensibles: número no válido; país no admitido; código incorrecto o caducado (ofrecer reenviar); demasiados intentos (esperar N s); servicio no disponible.
   - Recuperación de acceso: el propio flujo de teléfono es la recuperación para cuentas con teléfono; en `/auth/login` añadir un enlace «Entrar con tu teléfono» cuando `providers.phone`.
3. **Cuenta y seguridad (`/account`)**: sección «Métodos de acceso» con una fila por método: Correo y contraseña, Teléfono, Apple, Google. Cada fila: estado (vinculado + pista, o no vinculado) y acción:
   - Teléfono: «Añadir número» / «Cambiar número» / «Quitar» → pantalla `/account/phone` (mismos pasos del flujo de teléfono con `/account/phone/code` + `PUT /account/phone`).
   - Correo: si no hay correo verificado, «Añadir correo» → `/account/email` (paso 1 correo → código; paso 2 código + contraseña si `methods.password === false`). Si hay contraseña y otro método: «Quitar contraseña» (pide la actual).
   - Apple/Google: como ya está (vincular/desvincular), desactivado si el proveedor no está operativo.
   - Quitar: confirmar con diálogo; si queda un solo método, el botón «Quitar» no aparece y se explica «Es tu único método de acceso. Añade otro antes de quitarlo.» (el servidor igualmente responde 409 `last_sign_in_method`).
   - Conflictos: `phone_in_use` → «Ese número ya está asociado a otra cuenta de cupii. Inicia sesión con él para gestionarlo; no unimos cuentas automáticamente.» `email_in_use` / `identity_in_use` análogos.
4. **Reglas** (CLAUDE.md): textos en español; `@/design` y `@/components`; `AppText`; foco solo con teclado; `aria-*`; campos web ≥ 16 px; acciones principales en `Screen footer`; tokens y códigos nunca en logs, URLs, AsyncStorage ni `localStorage` (el número tampoco se guarda en almacenamiento local: solo en memoria durante el flujo). Ningún código de la app importa `data/mock`.

## Implementación

- `src/data/auth/authApi.ts`: métodos nuevos para todos los endpoints de arriba.
- `src/session/authContext.ts` / `AuthProvider.tsx`: `requestPhoneCode`, `verifyPhone` (inicia sesión como los demás métodos y vacía la caché al cambiar de cuenta), `requestLinkPhoneCode`, `linkPhone`, `unlinkPhone`, `requestAddEmailCode`, `addEmail`, `removePassword`; `providers` con `phone` y `phoneRegions`.
- `src/domain/auth`: tipos de dominio derivados del contrato generado (sin duplicar tipos de la API), países (nombre ES, bandera, prefijo) en un catálogo pequeño (`src/domain/auth/countries.ts`) usado para mostrar; la validación la hace el servidor.
- Rutas finas nuevas: `src/app/auth/phone.tsx`, `src/app/account/phone.tsx`, `src/app/account/email.tsx` → pantallas en `src/features/auth/PhoneScreen.tsx`, `src/features/account/PhoneMethodScreen.tsx`, `AddEmailScreen.tsx`; componentes compartidos (`PhoneNumberField`, `CountryPicker`, `CodeField`) en `src/features/auth/phone/`.
- Pruebas Jest/RNTL: portada (botones, desactivados, aviso que cambia), flujo de teléfono (envío, error de número, código erróneo, reenvío con cuenta atrás y 429, documentos requeridos con reintento, éxito), métodos de acceso (vincular, conflicto, quitar con y sin otro método, añadir correo con contraseña), tamaños 320×568 y 390×844 donde el patrón ya exista. Sin llamadas reales.
- Al terminar: `make check-mobile` (ESLint, Prettier, tsc, Jest) en verde. Informe breve: archivos tocados, decisiones, resultados reales de pruebas.
