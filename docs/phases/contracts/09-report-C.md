# Informe del subagente C — app móvil (Fase 9)

## Archivos
**Nuevos:** `src/domain/chat.ts`; `src/data/api/{apiChatRepository,chatContract}.ts` (+test); `src/data/realtime/{frames,chatSocket,chatRealtime}.ts` (+`chatSocket.test.ts`); `src/features/chat/**` (ConversationsScreen, ConversationScreen, MessageBubble, Composer, hooks, cache, keys, outbox, time, useKeyboardInset, testKit + pruebas); `src/app/(tabs)/messages.tsx`; `src/app/chat/[id].tsx`; `src/test/fakeChat.ts` (API y WebSocket falsos); `src/data/auth/sessionManager.freshToken.test.ts`.
**Modificados (acotados):** `(tabs)/_layout.tsx`, `components/{TabBar,tabMeta,Icon}`, `domain/{roles,safety,index}`, `data/{repositories,api/index,api/errors,api/mappers,api/transport,auth/sessionManager}`, `features/connections/ConnectionDetailScreen.tsx`, `features/safety/{SafetyMenu,hooks}`, `test/fakeConnections.ts` y pruebas afectadas (`roles.test`, `components.test`, `ConnectionsScreen.test`).
**Fuera de la lista del contrato §7 (justificado):** `components/Icon.tsx` (icono `chatbubble-ellipses`), `data/api/mappers.ts` (solo `export` de `cardToProfile`), `data/api/errors.ts` (`translateChatError`), `data/api/transport.ts` (`freshAccessToken?`), `test/fakeConnections.ts` (campo opcional `chat`).

## Decisiones
- Tipos de la API: `chatContract.ts` solo reexporta los GENERADOS (ya existían en `api.generated.ts`). Los frames WS siguen locales en `data/realtime/frames.ts` (no hay `ChatServerFrame` generado aún); el orquestador debe cambiarlos.
- Socket: `ChatSocket` (token solo en el 1.er frame, ping 25 s, backoff 1→30 s con jitter y tope de 12 intentos, 4401 ⇒ renueva (`freshAccessToken({force})`) una vez y si repite para, 4403 ⇒ para y refresca `safety/status`, 4409 ⇒ para hasta primer plano, 4408/4400/4429/1009/1001 ⇒ backoff, pausa en segundo plano). `ChatRealtime` cuenta usos; el repositorio lo cierra en `dispose` (cambio de cuenta/logout).
- `useChatRealtime()` se monta en las pestañas (solo cuentas con «Mensajes») y en la conversación (también por enlace directo); un único suscriptor y socket por repositorio. Tras cada `ready`: invalida mensajes (recuperación `after=<último seq>`, nunca sustituye lo visto), detalle, lista y summary. Con el socket caído: refresco suave cada 15 s de la conversación abierta y 60 s del summary.
- Envío siempre por HTTP idempotente (`clientMessageId` fijo por mensaje); cola en memoria por repositorio (WeakMap), en orden por conversación; reintentar/descartar manual.
- Lectura: `POST /read` con el mayor `seq` solo con pantalla enfocada + app en primer plano + final visible, y solo si sube.
- Seguridad: `SafetyMenu` admite `menuRef`/`hideTrigger`/`reportLabel`; `SafetyTarget.blockAs` (un mensaje se bloquea por su conversación). Objetivos: `{conversation,id}` y `{message,id}`. `applySafetyEffects` purga el chat al bloquear (match/conversation).
- Un 404/410 «fija» la pantalla en «no disponible» (latch) y vacía cachés: evita un bucle de consultas 410 que encontré en las pruebas.
- «Mensajes» visible con «Para ti» (rol `candidate`); en demo: estado vacío con `DemoBadge`, sin llamadas ni repositorio de chat.
- `ConnectionDetailScreen`: «Enviar mensaje» si `chatAvailable`; se retira la nota «El chat llegará pronto».

## Pruebas reales (apps/mobile)
`npm run lint` OK · `npm run format:check` OK · `npm run typecheck` OK · `npm test -- --ci`: **96 suites, 1120 tests, todos OK** (antes de la fase: 89/1034). Nuevas: socket (20), repositorio (6), lista (10), conversación (35), cuentas/logout/privacidad (7), pestañas+contadores (4), `freshAccessToken` (4), +1 en conexiones. Cubren: lista vacía/varias/orden/9+, envío optimista→confirmado, fallo→reintento sin duplicar, tiempo real deduplicado, reconexión con backoff + `after=seq`, reinicio con caché nueva, A→B sin mensajes de A, `dispose` cierra el socket, 410/404, denuncia de conversación y de mensaje (objetivos exactos), bloqueo, accesibilidad (roles/etiquetas/acciones), demo sin llamadas, texto plano.

## Verificación visual (Chromium, `expo export` web, 320×568 y 390×844)
- DEMO REAL (sin API): pestañas Cupido/Para ti/Mensajes/Perfil caben a 320 (4×76 px, sin scroll horizontal); estado vacío de Mensajes con `DemoBadge`. Capturas `docs/phases/screenshots/09-demo-mensajes-{320,390}.png`.
- Lista y conversación con **datos de ejemplo en memoria** (ruta temporal ya borrada, NO es la API real): `09-preview-{list,conv,conv-typing,conv-menu}-{320,390}.png`; campo a 16 px, sin desbordes, compositor y «Enviar» visibles con texto multilínea.

## Pendiente / no probado
- Teclado en Safari iPhone real y `KeyboardAvoidingView` en iOS nativo (la lógica web usa `visualViewport`, solo con pruebas unitarias del montaje): validar en dispositivo.
- Nada contra la API/WebSocket reales (solo fakes). Frames WS aún no generados. Historial sin virtualización (ScrollView; deuda si hay miles de mensajes). Denunciar mensaje por teclado en web solo vía pulsación larga (no hay atajo de teclado).
- Insignia del `TabBar` y composición en dispositivo sin comprobar. `make contracts` ya había regenerado `api.generated.ts` (A); no lo toqué.
