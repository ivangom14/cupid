# Informe 6C — integración móvil (Fase 6)

Alcance: solo `apps/mobile/**` (no se ha editado ningún `*.generated.ts`). Sin commit ni push.

## Archivos

Nuevos: `src/features/cupid/evaluationQueue.ts` (+ `.test.ts`), `src/features/cupid/CupidActivityCard.tsx` (+ `.test.tsx`), `src/lib/uuid.ts`.

Modificados:
- `src/domain/assignments.ts`: tipos de dominio `EvaluationDecision`, `CupidCounts`, `CupidActivity(+Day)`, `EvaluationReceipt`, `EvaluationHistoryPage`; nuevos códigos (`evaluation_conflict`, `operation_id_reused`, `operation_not_found`, `daily_limit_reached`); se retiran `preview_navigation_disabled` y `AssignmentBatch.previewNavigation`.
- `src/data/repositories.ts`, `src/data/api/apiCupidRepository.ts`, `src/data/api/errors.ts`: `evaluate`, `getOperation`, `getActivity`, `listHistory`; `previewSkip` eliminado; `translateEvaluationError` (410 sin código ⇒ no disponible; 5xx/408 ⇒ `ConnectionError` recuperable).
- `src/features/cupid/useAssignmentDeck.ts`, `AssignmentScreen.tsx`, `hooks.ts` (`useCupidActivity`).
- `src/features/profile/ProfileScreen.tsx`: «Mi actividad como Cupido» usa `CupidActivityCard` en cuentas; la demo conserva lo local.
- `src/lib/index.ts`, `src/features/profile-photos/hooks.ts` (`newClientUploadId` delega en `newUuid`).
- Pruebas/soporte: `src/test/fakeApi.ts` (rutas de evaluación, actividad e historial; sin preview-skip), `AssignmentScreen.test.tsx`, `apiCupidRepository.test.ts`.

## Decisiones

- **operationId**: `expo-crypto` NO está instalado; se reutiliza la utilidad existente (`crypto.randomUUID` o respaldo UUID v4) extraída a `lib/uuid.ts`. Sin dependencias nuevas.
- **Cola** (`evaluationQueue.ts`): en memoria, una por repositorio (WeakMap) = por ámbito de cuenta; al cambiar de cuenta/cerrar sesión el repositorio se desecha (`dispose` ⇒ `ScopeDisposedError`) y su cola no puede emitir ni resolver nada. Máx. `maxOpen` operaciones sin resolver (pending/sending/failed). Estados `pending → sending → confirmed | rejected | failed`. Una operación por tarjeta (dedupe por `assignmentId`: doble pulsación/gesto+botón ⇒ una sola).
- **Reintentos**: solo `ConnectionError` (red, timeout, 5xx, 408): envío inicial + 3 reintentos (0,5 / 1,5 / 4 s), mismo `operationId`. Interpretación del contrato: «3 intentos con esperas 0,5/1,5/4 s» = 3 reintentos tras el primer envío. 409/410/404/403/429 no se reintentan solos. 429 `rate_limited` ⇒ `failed` con «Reintentar» manual (aviso «Vas muy rápido…»); 429 `daily_limit_reached` ⇒ pantalla de límite diario.
- **Fallo total**: banner «No se ha podido guardar tu evaluación» + «Reintentar» (mismo `operationId`); la tarjeta vuelve (no está oculta si la operación falló). Si tras fallar la persona decide lo contrario sobre la tarjeta devuelta, se usa un `operationId` nuevo (un voto ya guardado daría 409 «ya registrada»).
- **Contadores**: solo con recibo del servidor: `setQueryData` de `totals` en la query de actividad + `invalidateQueries` para traer hoy/7/30 días. Nunca incremento optimista; la pantalla Cupido de cuentas no muestra contador propio.
- **Avance optimista**: las tarjetas con operación pending/sending/confirmed (o rechazada por «ya registrada»/«no disponible») se ocultan de la baraja; la siguiente ya está precargada. Reposición (`POST /cupid/assignments`) con `want = min(maxOpen, 2 + en vuelo)`, y tras cada confirmación.
- **Clave de actividad** `['cupid','activity']` sin id de cuenta: la caché global se vacía al cambiar de ámbito (`ScopedProviders`), igual que `ASSIGNMENTS_KEY`. Desviación menor respecto a «clave por ámbito».
- **Pantalla**: reutiliza `PairCard voting`, `ActionBar`, `useSwipeCard`, `FlechazoMoment` y `haptic` de la demo (copiando la orquestación de `CupidScreen`, sin tocarlo); teclado → / ← en web como en la demo. Acciones en el `Screen footer`. «Guardando…» discreto en la cabecera. Avisos: «¡Flechazo enviado!» / «Evaluación guardada» (solo tras confirmar), «Esta pareja ya estaba evaluada» (409), «Esta pareja ya no está disponible» (410), vacío «Has evaluado todas las parejas disponibles por ahora» + «Vuelve más tarde para descubrir nuevas parejas», sin rol (texto de siempre), límite diario («Has llegado al límite de evaluaciones de hoy. Vuelve mañana.»). Retirados `NO_VOTES_NOTICE`, `PREVIEW_LABEL`, `previewSkip`.
- **Mi actividad (cuentas)**: totales (evaluadas, Flechazos, No encajan), hoy/7/30 días, barras de 14 días con tokens (`spacing`, `colors`, `radii`), carga y error con «Reintentar»; hueco «Cuando haya parejas que se conozcan gracias a la comunidad, lo verás aquí.» Sin matches/aciertos/rankings/reputación ni perfiles o fotos. `getOperation` y `listHistory` existen en el repositorio y se prueban, pero ninguna pantalla los usa aún (no hay pantalla de historial en el alcance).
- Hook de pruebas `setRetryDelaysForTests` en la cola (esperas cortas en Jest); con relojes simulados las pruebas de pantalla se contaminaban entre sí.

## Desviaciones / notas

- `previewNavigation` ya no existe en `api.generated.ts` (A regeneró); el cast `as CupidAssignmentBatch` en `fakeApi.ts` es inocuo y puede quitarse.
- Tras `daily_limit_reached` el estado se mantiene mientras viva la cola (la sesión de la app); no hay desbloqueo automático al día siguiente sin reiniciar la app o cambiar de cuenta. Mejorable (p. ej. con `remainingToday` de la actividad).
- La verificación `getOperation` tras corte de red no se usa: «Reintentar» reenvía el POST con el mismo `operationId` (el servidor responde 200 `replayed`), equivalente y más simple.
- Jest muestra «A worker process has failed to exit gracefully» al final de la suite completa (no falla); no he comprobado si ya existía antes de esta fase. En ejecuciones de un solo fichero hay que usar `--forceExit` para que el proceso termine.

## Comandos y resultados REALES (apps/mobile)

- `npm run lint`: limpio. `npm run format:check`: limpio. `npm run typecheck`: limpio.
- `npx jest` (suite completa): **80 suites, 919 tests, todo verde** (869 previos + 50 nuevos: repositorio 9, cola 17, pantalla 15 nuevos más adaptados, actividad 7).
- Solo automatizado (Jest + transportes simulados). NO probado contra la API real ni en emulador/dispositivo físico (A en paralelo): pendiente la prueba E2E real y manual en el iPhone (gesto, animación, háptica, reintentos con red cortada).

## Pruebas manuales sugeridas

1. Cuenta con rol Cupido: ¡Flechazo! y No encajan por botón y por gesto; la siguiente pareja aparece al instante y «Guardando…» desaparece al confirmar; el contador en Perfil sube solo tras confirmar.
2. Modo avión tras votar: tras ~6 s aparece «No se ha podido guardar tu evaluación»; con red de nuevo, «Reintentar» guarda sin duplicar.
3. Doble toque rápido: un solo voto. Cerrar sesión durante el envío: no sale ninguna petición de la cuenta anterior.
4. Demo: baraja y contadores locales intactos, sin peticiones.

## Pendiente

Prueba contra la API real (cuando A termine), revisión visual a 320×568, desbloqueo del límite diario, posible pantalla de historial (`listHistory`).
