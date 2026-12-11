# Fase 4 — Informe del subagente C (integración móvil)

## Resultado de comprobaciones (reales, `apps/mobile`)
- `npx tsc --noEmit`: **2 errores** (ver «Pendiente del orquestador»); resto limpio.
- `npx eslint . --max-warnings 0`: limpio.
- `npx prettier --check .`: limpio.
- `npx jest`: **75 suites, 822 tests, todo verde**.
- Solo automatizado (Jest). Sin emulador ni dispositivo físico.

## Pendiente del orquestador (bloqueante para tsc)
- `src/domain/profile/types.ts:22` importa `SearchPreferences`, que `api.generated.ts` no exporta (solo `StoredSearchPreferences` / `SearchPreferencesInput`). Cascada: `steps/PreferencesStep.tsx:55` TS7006. Solución: exportar `SearchPreferences` en los contratos o alias `Omit<StoredSearchPreferences,'version'>`. No toqué ese fichero (prohibido).

## Archivos nuevos (`apps/mobile/src/`)
- `domain/profile/apiErrors.ts`
- `data/api/{transport,errors,mappers,apiMyProfileRepository,index}.ts`
- `data/localImport.ts`, `data/mock/localities.ts`
- `components/form/CityField.tsx`
- `features/profile-editor/{sync,autosave,consent,localImport,saveErrors}`
- `features/profile-photos/hooks.ts`
- `test/fakeApi.ts`
- Tests: api repo (25), http upload, DataSourceProvider, mock phase4, localImport, sync, SessionProvider.server, CityField, PhotoManager.api, createRepositories.

## Archivos modificados (resumen)
- `data/http/client.ts` (PATCH, upload XHR con progreso/abort, loadBlob), `data/auth/sessionManager.ts` (`authorizedUpload`), `data/createRepositories.ts`, `data/DataSourceProvider.tsx`, `data/mock/myProfileRepository.ts`.
- `session/{authContext,AuthProvider,SessionProvider}`, `app/index.tsx`, `features/auth/ScopedProviders.tsx`.
- `domain/profile/{defaults,validation,completeness}.ts`, `domain/auth/types.ts`.
- Editor: `ProfileSetupWizard`, `ProfileSectionEditor`, `BasicsStep`, `StepContent`, `hooks`, `formModel`, `messages`.
- Fotos: `PhotoManager`, `photoSources`, `photoProfile`.
- Pantallas: `ProfileScreen`, `CupidScreen`, `RecommendationsScreen`, `PrivacyScreen`, `DeleteAccountScreen`.

## Decisiones
- Cuenta ⇒ repositorios API; `demo` ⇒ mock; nunca se cae al mock si la API falla. Cuenta sin transporte ⇒ repos inertes.
- `dispose()` aborta peticiones en vuelo; respuestas tardías rechazadas (`ScopeDisposedError`).
- Roles del servidor (`me.roles`); `ready` espera a los roles; error con reintento.
- Fotos en cuenta: fuente de verdad del servidor (`['me','photos']`); borradores sin fotos ni fecha de nacimiento (fecha desde `account.birthDate`, solo lectura «Declarada en tu cuenta»).
- Subida: reserva idempotente por `clientUploadId`, fases reservando/subiendo/procesando, cancelar borra la reserva, 413 con mensaje (D-5), HEIC en iOS en modo Compatible.
- Sincronía: `staleTime` 30 s, refetch por foco/AppState, refresco de URLs firmadas (caducidad − 5 min, mín. 30 s), `cancelQueries`+`clear` al cambiar de ámbito.
- Consentimiento `sensitive_profile_data` (tarjeta) y aviso antes de retirarlo en Privacidad, con invalidación del perfil.
- Eliminar cuenta con `storageCleanupPending`: pantalla «Cuenta eliminada».
- Importación de datos locales antiguos (`demo.my-profile.v2` / `demo.profile-draft.v2`) con oferta usar/empezar de cero; se borran solo tras guardar.

## Desviaciones / notas
- `AuthContext` gana `transport?`; `deleteAccount` devuelve `{storageCleanupPending}`.
- Validadores de dominio adaptados a `validation-cases.json` (cityId, `birthDate` opcional, `photoCount`); el fichero estaba en cambio por A.
- Borradores sin `expectedRevision` (gana la última escritura).
- Reservas de foto descartadas tras error no-cancelación quedan hasta el TTL del servidor.
- El formulario del asistente no recoge cambios de fotos de otro dispositivo hasta reabrirlo.
- `/me/profile/preview` no se usa (vista previa local).
- Tests de aislamiento/ScopedProviders adaptados: las cuentas ya no usan mock.
- Texto de elegibilidad: «Visible para buscar pareja» / «Te falta: …».

## Tests no escritos (pendiente)
- UI con fake API del asistente en servidor (fecha solo lectura, tarjeta de consentimiento, conflicto de versión, oferta de importación, indicador de autosave), elegibilidad en `ProfileScreen`, vacíos de Cupido/Recs, Privacidad (aviso de retirada) y Eliminar con limpieza pendiente. Cubiertos solo indirectamente (repositorio, hooks, PhotoManager, SessionProvider, CityField).

## Pruebas manuales sugeridas
- Subir foto en iOS/Android/web (incl. HEIC, archivo >límite, cancelar y reintentar).
- Autosave sin conexión y recuperación.
- Conflicto de versión editando en dos dispositivos.
- Retirar consentimiento sensible y comprobar perfil.
- Eliminar cuenta con limpieza pendiente.
- Cerrar sesión durante una subida.
