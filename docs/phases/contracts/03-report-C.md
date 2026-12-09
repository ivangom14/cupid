# Informe subagente C (Fase 3 — infraestructura de sesión móvil)

## Archivos
Nuevos: `src/data/http/{client,index}.ts`, `src/data/auth/{authApi,sessionManager,tokenStore,index}.ts` (+ tests), `src/data/storageScope.ts`, `src/data/storageIsolation.test.tsx`, `src/session/AuthProvider.tsx` (+ test), `src/features/auth/social/{types,appleAdapter,googleAdapter,index}.ts` (+ test), `src/test/fakeHttp.ts`.
Modificados: `SessionProvider.tsx`, `DataSourceProvider.tsx`, `data/mock/{mockRepositories,myProfileRepository}.ts`, `config/env.ts` (+test), `app.config.ts`, `.env.example`, `src/test/utils.tsx`, y pruebas que leían claves antiguas (CupidScreen, ProfileScreen, WelcomeScreen, SwipeTutorial, SessionProvider, mock/*).

## API pública
- `AuthProvider({ children, services? })`, `createAuthServices()`, `combineProviders()`, `DEMO_FLAG_KEY` (`session/AuthProvider.tsx`).
- `DataSourceProvider` y `SessionProvider` requieren prop `scope: StorageScope | null` (de `useAuth().scope`).
- `storageScope.ts`: `scopedKey`, `scopeId`, `DEMO_SCOPE`, `demoKey`, `clearScope`, `purgeLegacyUnscopedKeys`.
- Pruebas: `renderWithProviders(ui, { auth?: Partial<AuthContextValue>, ... })` y `fakeAuth(overrides)` en `src/test/utils.tsx`.
- `createMockRepositories({ scope })`, `createMockMyProfileRepository({ scope })` (por defecto demo).

## Decisiones
- Claves base sin prefijo (`roles.v1`, `activity.v1`, `onboarding.v1`, `demo.my-profile.v2`, `demo.profile-draft.v2`, `demo.recommendations.v1`); se guardan como `cupii.scope.<id|demo>.<clave>`. Las claves antiguas se borran al arrancar (`AuthProvider`).
- SessionProvider: estado oculto (`ready=false`, vacío) hasta leer el ámbito nuevo; escrituras bloqueadas sin ámbito/antes de cargar. DataSourceProvider sin ámbito entrega repositorios inertes (rechazan).
- `signInWithProvider`/`linkProvider`: si la persona cancela la hoja de Apple, la promesa resuelve sin cambiar estado (no hay código de cancelación en `AuthFailure`).
- Web: restaurar siempre intenta `/auth/refresh` (cookie); un 401 sin cookie deja `signedOut` (no `expired`). En nativo, token guardado rechazado → `expired`; sin token → `signedOut` sin red.
- `resetDemo()` borra todo el ámbito actual (también en cuenta real: sirve para «Borrar datos de prueba de este dispositivo»).
- Si el arranque no alcanza la API: `signedOut` (o `demo` si estaba en demo) y los proveedores por defecto son solo correo; se reintenta al quedar sin sesión.
- Sin dependencias nuevas.

## Resultados reales (ejecutados)
`npm run lint` OK · `format:check` OK · `typecheck` OK · `npx jest`: 53 suites, 674 tests OK (incluye integración de B en `_layout`). Nada probado en dispositivo/emulador (SecureStore y Apple solo con mocks).

## Pendientes / avisos para B y el orquestador
- La caché de TanStack Query es global: B debe limpiarla (`queryClient.clear()`) o incluir el scope en las claves al cambiar de ámbito, o se vería lo de otra cuenta.
- `useAuth().scope` es `null` en `expired`/`disabled`/`signedOut`: las rutas protegidas deben redirigir.
- Apple/SecureStore reales requieren development build; Google queda sin adaptador (`provider_disabled`).
