# Informe subagente C (móvil) — Fase 5

## Archivos
Nuevos: `src/data/api/apiCupidRepository.ts` (+ `.test.ts`), `src/domain/assignments.ts` (`AssignmentError`, `AssignedPair`, `AssignmentBatch`), `src/features/cupid/{useAssignmentDeck.ts,AssignmentScreen.tsx,AssignmentScreen.test.tsx}`.
Modificados: `data/repositories.ts` (`CupidAssignmentsRepository`, `Repositories.cupidAssignments?`), `data/api/{index,errors,mappers}.ts`, `domain/{types,affinity,index}.ts`, `features/cupid/{CupidScreen,PairCard}.tsx`, `components/ProfileDetailSheet.tsx`, `test/fakeApi.ts`, `data/mock/fixtures.test.ts` (1 línea: `distanceBetweenKm ?? Infinity`).

## Decisiones
- Repositorio: `listAssignments/requestAssignments(want)/getAssignment/confirmView/previewSkip`; errores por `code` → `AssignmentError` (+`retryAfterSeconds`); 429 sin código también; red/timeout → `ConnectionError`. `dispose()` (AbortController, mismo patrón que `me`): antes y después de cada petición lanza `ScopeDisposedError`; `createApiRepositories.dispose` lo incluye. Sin respaldo al mock.
- Mapeo con lista blanca (`toAssignedPair`): ids opacos `${asignación}:first|second`, etiquetas del catálogo (intereses, estilo, rasgos, pregunta), fotos con `transport.absoluteUrl` + `crop`, retratos de respaldo deterministas (hash FNV), `isSynthetic:false`, `viewed`. Test de privacidad: campos extra del servidor (correo, fecha, género, puntuación, distancia) no llegan al dominio y las claves del dominio son exactamente las previstas.
- Dominio ampliado sin romper la demo: `CandidatePair.distanceBetweenKm?`, `assignmentId?`, `sparks?`; `PublicProfile.traits?`; `SparkKind` + `'trait'`. `sparksForPair` devuelve las chispas del servidor si existen. `ProfileDetailSheet`: sección «Personalidad» (si hay rasgos) y el rótulo «Perfil ficticio para la demo» solo si `isSynthetic` (antes salía siempre; los tests de demo siguen pasando).
- `CupidScreen` = selector: cuentas (`useIsServerSource`) ⇒ `AssignmentScreen`; demo ⇒ la pantalla anterior (renombrada `DemoCupidScreen`, sin cambios de lógica).
- `useAssignmentDeck(active)`: clave `['cupid','assignments']`; GET al montar; si hay menos de 2 abiertas (min con `maxOpen`) y no `exhausted` ⇒ POST `{want:2}` (reserva/precarga; respuesta vacía ⇒ se marca agotado local para no pedir en bucle). `Image.prefetch` de la foto principal de ambos miembros de la actual y la siguiente (≤ `maxOpen`). `view` una vez por asignación y solo con `active`; si ya venció localmente se descarta sin llamar; 410 `assignment_expired`/404 ⇒ retira y repone sin ruido; 410 `assignment_unavailable` ⇒ aviso «Esta pareja ya no está disponible» y siguiente; fallo transitorio de `view` ⇒ se reintenta al volver a mostrarse. 403 ⇒ «Cupido no está activado en tu cuenta» (sin Reintentar); otros errores ⇒ `ErrorState` + Reintentar; 429 ⇒ mensaje de espera.
- Sin votos en cuentas: no hay `ActionBar`, ni `GestureDetector`, ni contadores. Pie (`Screen footer`): «Las valoraciones llegarán pronto: todavía no cuentan.» y, solo con `previewNavigation`, botón «Ver otra pareja · prueba, no cuenta» (`previewSkip` + avance + reposición). `PairCard` gana `voting` (false: la ayuda accesible no promete el gesto) y, con asignación y sin chispas, el texto «Dos formas diferentes de ver la vida. ¿Crees que podrían encajar?».
- UI: solo tokens `@/design`, `AppText`, `Button`, `Screen`; sin colores/tamaños literales; foco/aria vienen de los componentes existentes.

## Desviaciones
- La reposición a 2 abiertas también ocurre con 1 abierta (el contrato dice «si no hay abiertas»): necesaria para tener la siguiente precargada.
- No se pintan «sellos» ni el segundo naipe subyacente de la demo (la siguiente solo se precarga en datos/imagen).
- Pendiente de comprobar con la API real de B: nombre exacto de rutas con `/api/v1` lo pone el transporte (el repositorio usa `/cupid/assignments…`); `previewSkip` espera 204 (transporte devuelve `undefined`).
- 320×568 no se ha medido en dispositivo/navegador; solo estructura (pie con una línea de texto + un botón).

## Pruebas (ejecutadas)
`cd apps/mobile && npm run lint && npm run format:check && npm run typecheck && npm test -- --ci`: lint, format:check y typecheck sin errores; Jest: 78 suites, 868 tests, todos OK (incluye los 31 nuevos). Solo automatizado: sin emulador ni dispositivo.
- `apiCupidRepository.test.ts` (14): mapeo, privacidad, rutas, errores por código, 429, red/timeout, dispose.
- `AssignmentScreen.test.tsx` (17): carga y POST want 2, precarga limitada, view una vez/solo activa, sin votos, preview-skip, sin preview, vacía, error+reintento, 403, 410 vencida/no disponible, vencida local, sin chispas, cambio de cuenta sin restos, dispose sin pintar tarde, demo intacta.
