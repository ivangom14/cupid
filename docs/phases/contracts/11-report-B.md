# Fase 11 — informe del subagente B (móvil)

## Archivos (bajo `apps/mobile/src`)

- Nuevos: `domain/rewards.ts`; `data/api/apiRewardsRepository.ts`; `features/rewards/` (`hooks`, `parts`, `shared`, `RewardCard`, `RewardCelebration`, `SpotlightToggle`, `DiscoverCupids`, `RewardsScreen`, `RewardDetailScreen`, `RewardHistoryScreen`, `index`, `testKit`, `rewards.test.tsx`); `app/rewards/{index,[rewardId],history}.tsx`.
- Modificados: `data/repositories.ts` (`RewardsRepository`), `data/api/index.ts`, `components/Icon.tsx` (`star`), `features/reputation/{ReputationScreen,ReputationCard,PublicCupidScreen,hooks,reputation.test}`, `app/(tabs)/reputation.tsx`.

## Decisiones

- Errores: se reutiliza `ReputationError` (el contrato generado ya incluye `reward_not_found`).
- El perfil público usa `rewards.getPublicCupid` (`/cupid/public/{handle}`); `ReputationRepository.getCupid` queda sin uso (no se tocó `apiReputationRepository.ts`).
- Celebración solo con la pantalla enfocada; las cerradas se recuerdan en memoria por repositorio (por cuenta), aunque falle `PUT /seen`.
- En «Ranking», «Descubrir Cupidos» va entre el enlace «Recompensas» y «Clasificación»; si falla se oculta y reintenta cada 30 s. Al volver a la pestaña se piden de nuevo recompensas y «Descubrir».
- El interruptor «Aparecer en Descubrir Cupidos» está en el centro de recompensas.
- Las secciones `expired` y `paused` van en «Obtenidas»; `revoked` en una sección «Retiradas».

## Desviaciones

- `app/(tabs)/reputation.tsx` no estaba en la lista: cambio mínimo para pasar `active={useIsFocused()}`.
- `createRepositories.ts` y `app/_layout.tsx` no necesitaron cambios.
- Título del 404 público: «Este Cupido ya no aparece» (antes «… en la clasificación»).

## Resultados (ejecutados)

- `npm run lint`, `npx tsc --noEmit`, `npx prettier --check .`: sin errores.
- `npx jest`: 102 suites y 1198 pruebas en verde (28 nuevas de recompensas).
- Jest avisa de «worker process failed to exit gracefully»; también aparece al excluir `features/rewards` y `features/reputation`. Queda un aviso `act(...)` en `reputation.test.tsx`.

## Pendiente / no verificado

- Sin prueba contra la API real ni en navegador o dispositivo. 320×568 solo se cubre como «acciones en el pie, fuera del scroll», no con medición visual.
