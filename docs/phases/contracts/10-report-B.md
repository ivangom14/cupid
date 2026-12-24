# Informe del subagente B (móvil) — Fase 10

Resumen del informe entregado al orquestador (2026-12-23). Contrato: [10](10-contract.md) §3.

## Archivos
- Nuevos: `src/domain/reputation.ts` (etiquetas de niveles, sello, mensajes, requisitos, `ReputationError`; tipos reexportados de `contracts`); `src/data/api/apiReputationRepository.ts` (+ test); `src/features/reputation/` (`ReputationScreen`, `BadgesScreen`, `RankingScreen`, `PublicCupidScreen`, `ReputationCard`, `RecommendationFeedback`, `HistoryChart`, `ReputationPage`, `parts.tsx`, `hooks.ts`, `index.ts`, `testKit.ts`, `reputation.test.tsx`); rutas `src/app/reputation/{index,badges,ranking}.tsx` y `cupid/[handle].tsx` con `AppGate`.
- Solo añadidos: `data/repositories.ts`, `data/api/index.ts`, `domain/index.ts`, `components/Icon.tsx`, `features/profile/ProfileScreen.tsx`, `features/connections/ConnectionDetailScreen.tsx`.

## Decisiones
- **Demo sin mock**: la tarjeta y el feedback se ocultan y las pantallas dicen «La reputación es de las cuentas» (un mock sería una reputación y una clasificación inventadas).
- 403 `cupid_role_required` oculta la tarjeta; las pantallas piden activar Cupido. El feedback se oculta si no carga o si al guardar llega 404/410.
- Clasificación: `FlatList` con *pull to refresh* y botón «Actualizar» (el gesto no existe en web); posición propia fija en el pie; con `invalid_cursor`, «Reintentar» recarga desde el principio.
- Las insignias destacadas (solo ids) se resuelven con `GET /cupid/badges`.
- Sello «Sello: Buena…»; sin porcentajes ni puntuaciones; el progreso se anuncia como «N de M requisitos cumplidos».

## Resultados declarados
- `npm run lint`, `npx tsc --noEmit`, `npx prettier --check .` limpios; `npx jest` 101 suites / 1167 pruebas (antes 99 / 1130).
- Sin navegador ni dispositivo: lo cubre la integración (Chromium emulado contra la API real).
