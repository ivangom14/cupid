# Fase 12 — Informe del subagente B (móvil)

## Archivos (`apps/mobile/`)
**Nuevos:** `src/domain/notifications.ts` (+ test), `src/data/api/apiNotificationsRepository.ts` (+ test), `src/push/{native,registration,useDevicePush,PushBridge,index}.ts(x)` (+ `registration.test.ts`, `signOut.test.tsx`), `src/features/notifications/{hooks,NotificationBell,NotificationsPage,NotificationRow,NotificationsScreen,SettingsScreen,DevicePushSection,PushPrompt,testKit,index}` (+ `notifications.test.tsx`), `src/app/notifications/{index,settings}.tsx`.

**Modificados:** `src/data/repositories.ts`, `src/data/api/index.ts`, `src/domain/index.ts`, `src/components/{ScreenHeader,Icon}.tsx`, `src/features/profile/ProfileScreen.tsx`, `src/session/AuthProvider.tsx`, `src/app/_layout.tsx`, `app.config.ts`, `jest.setup.ts`, `.env.example`, `package.json`, `package-lock.json` (solo `expo-notifications ~58.1.12`, con `npx expo install`).

`createRepositories.ts` no necesitó cambios: el repositorio se crea en `createApiRepositories`.

## Decisiones y desviaciones
1. **Fuera de la lista de archivos exclusivos** (cambios de 1–3 líneas): campana en `features/cupid/AssignmentScreen.tsx` y `features/reputation/ReputationPage.tsx` (esas pestañas no usan `ScreenHeader`), y `PushPrompt` en `features/chat/ConversationsScreen.tsx` (con al menos una conversación). La tarjeta contextual no se ha puesto en el detalle de la conexión.
2. «Marcar todas» envía como `upTo` el `updatedAt` más reciente de la primera página (hora del servidor), no el reloj del dispositivo, para evitar desfases.
3. El contador se actualiza al montar, al volver a primer plano, cada 60 s con la app visible, al recibir un push y al cambiar de pantalla (`usePathname` en `PushBridge`, si está obsoleto > 10 s).
4. «Notificaciones» en el Perfil abre las preferencias.
5. Si la sesión deja de estar activa sin «Cerrar sesión» (caducada), se olvida el registro en memoria para volver a registrar el dispositivo con la sesión nueva.
6. Expo Go en iOS se trata como compatible si hay `projectId` (no confirmado para SDK 58). Expo Go Android, web y sin `projectId`: sin push.
7. APIs de `expo-notifications`: los datos verificados del encargo y los tipos instalados; no se consultó la documentación en línea.

## Resultados (ejecutados en `apps/mobile`)
- `npm run lint`, `npm run format:check`, `npm run typecheck`: correctos.
- `npm test`: **107 suites, 1273 pruebas, todas en verde** (antes de añadir las pruebas nuevas: 102 suites, 1199). Jest avisa de «A worker process has failed to exit gracefully»; el aviso ya salía antes de añadir las pruebas nuevas y no aparece al ejecutar solo las de notificaciones; no se ha investigado.
- `npx expo export --platform web`: compila (salida en el scratchpad de la sesión).

## Pendiente
- Nada probado contra el backend real (solo API simulada según el contrato) ni en dispositivo, simulador, Expo Go o navegador.
- 320×568 y foco de teclado: solo verificado por estructura (pie fuera de la lista, `useFocusVisible`); falta revisión visual.
- Push real: necesita `EXPO_PUBLIC_EAS_PROJECT_ID`, *development build* y credenciales APNs/FCM.
- Validar en dispositivo: permiso, primer plano, segundo plano, app cerrada (que la redirección de arranque no pise el destino) y baja al cerrar sesión.
- `npm install` informó de 29 vulnerabilidades en `npm audit` (no se ha comprobado cuáles son previas).
