# Informe subagente C — Fase 7D (app móvil)

## Archivos (todo en `apps/mobile/src`)
- **Dominio:** `domain/connections.ts` (nuevo: `ConnectionsError`, `RecommendationList`, `ConnectionReceipt`, `ConnectionSummary/Detail`, `CupidImpact`…); `domain/types.ts` (`Recommendation` gana `origin?: 'community'` y `controls?` — así se distingue lo real de la demo); `domain/index.ts`; `domain/auth/types.ts` y `data/http/client.ts` (el fallo de API lleva `matchId` del 409 `already_matched`).
- **Datos:** `data/api/apiConnectionsRepository.ts` (+test), `data/api/mappers.ts` (`memberToProfile` extraído de `toAssignedProfile`; `toRecommendation`, `toConnectionSummary/Detail`), `data/api/errors.ts` (`translateConnectionsError`), `data/api/index.ts` (cableado + `dispose`), `data/repositories.ts` (`ConnectionsRepository`, `Repositories.connections?` solo en cuentas).
- **Conexiones:** `features/connections/{decisionQueue,hooks,useCelebration,MatchMoment,ConnectionsScreen,ConnectionDetailScreen,ImpactCard,ConnectionsSummary,index}` (+ pruebas `decisionQueue`, `MatchMoment`, `ConnectionsScreen`, `scope`).
- **Para ti:** `features/recommendations/{hooks,RecommendationsScreen,RecommendationCard,ReviewedRow}` modificados (+ `RecommendationsScreen.api.test.tsx`); `app/(tabs)/recommendations.tsx` pasa `active={useIsFocused()}`.
- **Rutas:** `app/connections/index.tsx`, `app/connections/[id].tsx` (`AppGate`).
- **Perfil:** `features/profile/ProfileScreen.tsx` (cuentas: `ImpactCard` bajo la actividad; «Mis conexiones» = `ConnectionsSummary`; la demo no cambia).
- **Soporte de pruebas:** `test/fakeApi.ts` (gancho `extra` + `UNHANDLED`), `test/fakeConnections.ts` (servidor falso de la Fase 7 conforme al contrato), `components/index.ts` (exporta `prefetchPhoto`).

## Decisiones de UX
- Una sola pantalla «Para ti» para demo y cuentas: `useRecommendationsView` elige fuente. Cuentas: feed del servidor (orden del servidor, sin reordenar por apoyo), demo: intacta (`recommendations` local).
- Tarjeta real: «Los Cupidos creen que podríais encajar» + `FlechazoMark`, sin números ni distancia; explicación propia («no es una probabilidad ni un match…»).
- «Me interesa» avanza con animación, pero el aviso «Te interesa X · Le avisaremos si también le interesas» solo sale con el recibo; sin recibo con `matchId` no hay celebración. Los fallos devuelven la tarjeta con aviso (red, caducada, conflicto, límite) y recargan el feed cuando procede.
- «Deshacer» solo si `controls.canUndo`; Revisadas: «Retirar interés» (`canWithdraw`) y «Recuperar» (`canUndo`/`canRecover`; usa `undo` o `recover` según el servidor). Una descartada real no ofrece «Me interesa» directo (el servidor da `decision_conflict`: hay que recuperarla antes).
- Estados naturales: vacío («Los Cupidos están descubriendo nuevas conexiones para ti» + «Comprobar de nuevo», refresco cada 60 s solo si vacío y en primer plano), `not_seeking`, `profile_incomplete`, `consent_required` (cada uno con acción a `/profile`).
- `MatchMoment` (Modal a pantalla completa): dos fotos + `FlechazoMark`, «¡Habéis conectado!», «La comunidad os vio encajar.», «Ver conexión» / «Seguir descubriendo»; sin mensajes; con `useReducedMotion` entra ya colocado. `POST /celebrated` una vez al abrirse; en sesión se recuerdan los ya mostrados. Origen: recibo con `matchId`, `already_matched` o `celebrate:true` de `/matches` (al abrir o volver a «Para ti»).
- Mis conexiones: lista (nombre, edad, ciudad, fecha) y detalle (galería, bio, retos, «Chispas en común», «El chat llegará pronto.», sin botón falso); «Finalizar conexión» con confirmación en línea («No le diremos quién la ha finalizado»).
- Mi impacto: «Has contribuido a N conexiones» + parejas respaldadas y recomendaciones; sin rankings ni porcentajes.

## Desviaciones / notas
- No se hizo la propuesta de demo opcional con `MatchMoment` (el contrato la marca opcional).
- El botón de reintento del impacto se llama «Volver a cargar» (un test previo exige un único «Reintentar» en la sección de actividad).
- `Easing.out` no existe en el mock de reanimated: se usa `Easing.linear` (≈0,4 s).
- `ConnectionsError` va aparte de `AssignmentError` (códigos distintos); `recommendations.list` de cuentas sigue vacío (compatibilidad con Perfil).
- La clave de caché del feed real es `['connections','feed']`; la demo conserva `['recommendations']`.
- Sin dependencias nuevas. No se tocó `apps/api` ni `*.generated.ts`.

## Pruebas reales (en `apps/mobile`)
- `npm run lint` → sin errores. `npx prettier --check .` → «All matched files use Prettier code style!». `npx tsc --noEmit` → sin errores.
- `npm test -- --ci` → **87 suites, 998/998 pasan** (base 926; +72 nuevas: repositorio 19, cola 9, Para ti real 18, MatchMoment 7, conexiones/detalle/impacto 16, ámbito 3).
- Aviso de Jest «worker process has failed to exit gracefully» (temporizadores abiertos; aparece también en el subconjunto previo a mis pruebas).
- Solo automatizado (Jest/RNTL con API falsa): nada probado en Safari, Expo Go ni contra el backend real.

## Pendientes
- Integración contra el backend real (rutas, formas de error, `already_matched.matchId`) cuando A/B estén listos; probar la forma real del 204 de `celebrated`.
- Comprobar a 320×568 y en Safari/Expo Go: footer de «Para ti», `MatchMoment`, confirmación de finalizar.
- Opcional: demo de `MatchMoment` etiquetada «Demo».

## Capturas convenientes
Para ti (tarjeta real, vacío natural, `not_seeking`, Revisadas con Retirar/Recuperar), aviso tras «Me interesa», pantalla de match (normal y con movimiento reducido), Mis conexiones (lista y vacío), detalle y confirmación de finalizar, Perfil con «Mi impacto» y «Mis conexiones». Todo a 320×568 y en un móvil estándar.
