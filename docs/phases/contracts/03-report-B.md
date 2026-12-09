# Informe subagente B — Fase 3 (pantallas de acceso, cuenta y navegación)

## Rutas (src/app)
- `/auth` Acceso · `/auth/register` · `/auth/verify` · `/auth/login` · `/auth/forgot` · `/auth/requirements` · `/auth/expired` · `/auth/disabled` · `/auth/legal` (pública).
- `/account` Cuenta y seguridad · `/account/password` · `/account/sessions` · `/account/privacy` · `/account/delete`.
- Guardas (`features/auth/gates.tsx`): `AuthGate allow=[rutas lógicas]` en `/auth/*`; `AccountGate` (status `signedIn`) en `/account/*`; `AppGate` (solo `app`) en tabs, welcome, onboarding, profile/setup, preview y edit/[section]. Redirigen a `/`.
- `index.tsx`: `resolveAuthRoute` → `/auth`, `/auth/expired`, `/auth/disabled`, `/auth/verify`, `/auth/requirements`; con `app` sigue la lógica anterior.
- `_layout.tsx`: `AuthProvider` > `ScopedProviders` (pasa `scope` a DataSource/Session y hace `queryClient.clear()` al cambiar de ámbito).

## Archivos
- `src/domain/auth/`: resolveAuthRoute, validation (10–128, código 6 dígitos), messages (código/fallo → español, 429 con espera), index.
- `src/components/form/PasswordField.tsx` (+export).
- `src/features/auth/`: Landing, Register, VerifyEmail, Login, ForgotPassword, Requirements, SessionExpired, AccountDisabled, LegalDocuments, gates, ScopedProviders, AuthScreen, CheckRow, DocumentChecks, documents.ts, pendingEmail.ts (correo del registro solo en memoria), useSubmit (anti doble envío), useAsync, useCountdown, testSupport.
- `src/features/account/`: AccountScreen, ChangePassword, Sessions, Privacy, DeleteAccount, AccountPage.
- Modificados: ProfileScreen (Cuenta y seguridad, Cerrar sesión, «Reiniciar demo» solo en demo; en cuenta real «Borrar datos de prueba de este dispositivo» vía resetDemo), ProfileSetupWizard (precarga `account.birthDate`, editable).

## Decisiones
- Social en Acceso: si el servidor responde `documents_required` se muestran las casillas y se reintenta con ellas. `link_required` guía a vincular desde Cuenta.
- Requisitos: una pantalla; documentos pendientes (excluye `adult_declaration`, que se registra con la edad) y edad; la edad es declarada/no verificada y bloqueada tras declararse.
- ProfileScreen y wizard leen `AuthContext` de forma opcional (sin proveedor = demo) para no romper pruebas aisladas.
- Verificación sin sesión usa `pendingEmail` (memoria); con sesión usa `account.email` y `requestVerificationEmail`.

## Pendientes / notas
- `ScreenHeader` (no es mío) muestra siempre la insignia «Demo», también en cuenta real; revisar.
- Sin icono `eye-off` en `IconName`: mostrar/ocultar usa texto.
- Textos legales: los del servidor (`summary`) + aviso «Borrador — pendiente de revisión jurídica».
- Sin prueba manual en dispositivo/web; solo automatizado (Jest/RNTL).
