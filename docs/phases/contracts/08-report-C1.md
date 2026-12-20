# Fase 8 — Informe C1 (app móvil)

## Archivos
- Nuevos: `domain/safety.ts`, `data/api/apiSafetyRepository.ts`, `data/mock/mockSafetyRepository.ts`, `features/safety/*` (SafetyMenu, SafetySheet, hooks, mensajes, Centro de seguridad, bloqueados, guía, denuncias, medidas/apelación, SuspendedScreen/SuspensionGuard), rutas `app/safety/*`, `test/fakeSafety.ts`, pruebas `features/safety/*.test.tsx`.
- Modificados: repositorios (`safety` en `Repositories`, api y mock), `data/api/{errors,transport,index}.ts` (errores de seguridad, señales 403 `account_suspended`/`capability_restricted`), `http/client.ts` (`field` del 422), `domain/{connections,assignments}`, `AppGate` (suspensión), `ScopedProviders`, Cupido (cuentas y demo), «Para ti», detalle de conexión, `ProfileDetailSheet` (`headerAction`), `PhotoManager` (aviso de fotos no visibles), `ProfileScreen` (acceso al Centro), `profile-editor/messages.ts`.

## Decisiones
- Menú «⋯» en la cabecera (no en la tarjeta): Cupido (elige A/B por nombre), «Para ti» (cabecera y detalle), conexión (+ «Finalizar conexión»). Efectos en pantallas al CERRAR el flujo (no desmontan la confirmación); `operationId` por acción, reutilizado en reintentos.
- Suspensión: el transporte emite señales; `SuspensionGuard` en `AppGate`; `/safety/*` y `/account/*` accesibles sin guarda de suspensión.
- Demo: repositorio local en memoria, hoja marcada «Demo», sin API; Cupido demo sale de la pareja sin voto.
- Sin dependencias nuevas.

## Pendiente / no hecho
- Denunciar una foto concreta desde la galería: el flujo y los tipos lo admiten (`photoTarget`), pero no hay punto de entrada por foto (complicaba `PhotoGallery`). Documentado.
- No probado en dispositivo ni emulador; la web no se ha abierto en navegador.

## Resultados reales (apps/mobile)
- `npm run lint`: 0 errores/avisos. `prettier --check .`: OK. `tsc --noEmit`: OK.
- `npx jest` completo: 89 suites, 1033 tests, todos pasan (35 nuevos en `features/safety`: bloquear/denunciar desde Cupido, Para ti y conexiones, cancelar, bloqueados, centro, guía, denuncias, medidas y apelaciones, suspensión, errores, cambio de cuenta, demo).
