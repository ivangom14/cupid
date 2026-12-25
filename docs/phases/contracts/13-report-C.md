# Fase 13 — Informe C: auditoría de la app móvil (`apps/mobile`)

Solo lectura: no se modificó código. Rutas relativas a `apps/mobile/` salvo indicación. Referencia: OWASP MASVS y reglas de `CLAUDE.md`.

## Resumen
- **Sin hallazgos críticos ni altos.** Tokens, ámbitos por cuenta, separación demo/cuenta, logs y caché cumplen las reglas.
- Los problemas reales son de **robustez**: cierre de sesión sin red en web, arranque sin red, fotos que se quedan en el retrato de respaldo, historial del chat sin virtualizar, imágenes a tamaño completo en avatares, valores por defecto de build «fail-open» y un texto de permiso de fotos que ya no es cierto.
- Pruebas: **107/107 suites, 1273/1273 tests**. Export web correcto.
- Los hallazgos salen de **lectura de código**; los escenarios «reproducibles con test» no se ejecutaron.

## Hallazgos

| ID | Sev. | Dónde | Descripción |
|---|---|---|---|
| C-01 | MEDIO | `src/data/auth/sessionManager.ts:194-207`, `src/data/auth/tokenStore.ts:44-50`, `src/session/AuthProvider.tsx:297-308` | Web: «Cerrar sesión» sin red o con la API caída no cierra la sesión |
| C-02 | MEDIO | `src/session/AuthProvider.tsx:133-150` | Arranque sin red: una sesión válida aparece como «sin sesión» y no se reintenta |
| C-03 | MEDIO | `src/components/ProfilePhoto.tsx:65,129,159` | Una foto que falla una vez se queda en el retrato ilustrado aunque llegue una URL nueva |
| C-04 | MEDIO | `src/features/chat/ConversationScreen.tsx:253-335`, `src/features/chat/hooks.ts:167-176` | Historial del chat en `ScrollView` + `map`, sin virtualización |
| C-05 | MEDIO | `src/config/env.ts:31-45`, `src/session/AuthProvider.tsx:50` | Sin variables de entorno el build es `development` + `mock` + `http://localhost:8000` con demo visible |
| C-06 | MEDIO | `app.config.ts:31` | El texto del permiso de fotos dice que se usan «en este dispositivo»; en cuentas se suben al servidor |
| C-07 | BAJO | `src/data/api/mappers.ts:251`; avatares en `features/chat/ConversationsScreen.tsx:53`, `features/connections/ConnectionsScreen.tsx:94`, `features/chat/ConversationScreen.tsx:365` | Los avatares de otras personas descargan la variante `full` (hasta 2048 px) en vez de `thumb` (512) |
| C-08 | BAJO | `src/data/auth/sessionManager.ts:166-191,229-249` | Web, dos pestañas con cuentas distintas: una escritura de la cuenta A puede reintentarse con el token de B |
| C-09 | BAJO | `src/push/registration.ts:101-125`, `src/session/AuthProvider.tsx:287-308` | Cierre de sesión sin red (nativo): el dispositivo sigue registrado; al eliminar la cuenta no se vacía la bandeja |
| C-10 | BAJO | `src/data/realtime/chatSocket.ts:174-182,271` | Un fallo de red al renovar el token deja el socket en `halted` sin reintento |
| C-11 | BAJO | `src/app/_layout.tsx` (ningún `ErrorBoundary` en `src/`) | No hay pantalla de error propia ni informe de fallos para la beta |
| C-12 | BAJO | `src/data/createRepositories.ts:4`, `src/data/localImport.ts:15` | El catálogo demo y sus fotos van dentro del build de producción |
| C-13 | BAJO | `src/components/SimulatedBadge.tsx:22`, `ProfileCard.tsx:31-72`, `Avatar.tsx:55-101`, `features/profile-photos/PhotoCropEditor.tsx:282` | Colores/tamaños literales y `Text` sin `AppText` |
| C-14 | INFO | `app.config.ts` | Sin `android.allowBackup: false`, sin protección de capturas/recientes; `public/index.html` sin CSP |

### Detalle

**C-01 — Cierre de sesión en web sin red.** `logout()` traga el error de `POST /auth/logout` y llama a `clear()`, que con `CookieTokenStore` no hace nada (la cookie es `HttpOnly`). La interfaz muestra «sin sesión», pero al recargar, `restore()` llama a `/auth/refresh` con la cookie y vuelve a entrar.
*Escenario:* ordenador compartido, la API responde 503 al cerrar sesión; la siguiente persona recarga y está dentro.
*Reproducir:* test con `createCookieTokenStore()`, `http.request` que rechaza `/auth/logout` y acepta `/auth/refresh`: `logout()` y luego `restore()` devuelve la cuenta.
*Arreglo:* si el logout falla en web, avisar y no declarar la sesión cerrada, o guardar una marca «cierre pendiente» (sin secretos) que reintente el logout antes de cualquier `restore()`.

**C-02 — Arranque sin red.** `restore()` lanza `network`/`timeout`, el `catch` lo ignora y se fija `signedOut` (o `demo`). No hay reintento al recuperar la red ni al volver a primer plano.
*Escenario:* abrir la app en el metro: aparece la portada; la persona cree que perdió la sesión e intenta entrar de nuevo. El token sigue guardado hasta reiniciar la app.
*Reproducir:* modo avión con sesión iniciada y reabrir (o test de `AuthProvider` con `fetch` que rechaza).
*Arreglo:* distinguir fallo transitorio de «no hay sesión» (estado «sin conexión» con «Reintentar» y reintento en `AppState active`).

**C-03 — Respaldo permanente de fotos.** `failedId` guarda `photo.id` y nunca se limpia. Los ids son estables entre recargas (`<asignación|conexión>:<posición>`, `mappers.ts:249`; `meta.id` en las propias), así que una URL renovada no se intenta.
*Escenario:* detalle de conexión en caché (TTL de medios 600 s) y galería avanzada tras caducar, o un corte de red puntual: queda el retrato ilustrado hasta desmontar.
*Reproducir:* test de `ProfilePhoto`: `onError`, `rerender` con la misma `id` y otra `uri` → sigue el retrato.
*Arreglo:* recordar la URI fallida (no el id) y, si procede, invalidar la consulta propietaria.

**C-04 — Chat sin virtualizar.** Todas las burbujas se montan. «Ver mensajes anteriores» y la recuperación (`recover`, hasta 50 páginas × 100 = 5000 mensajes) hacen crecer la lista sin límite, y cada mensaje nuevo re-renderiza todas las filas (`MessageBubble` sin `memo`).
*Escenario:* conversación de miles de mensajes en un Android de gama baja: tirones y memoria alta. No medido en dispositivo.
*Arreglo:* `FlatList` invertida con `maintainVisibleContentPosition` y fila memorizada. Es la pieza con más riesgo de regresión (scroll y lectura); probar bien.
Las demás listas (conexiones, conversaciones, bloqueos, denuncias) usan `map` dentro de `ScrollView` con paginación manual; aceptable para una beta.

**C-05 — Build fail-open.** Las guardas (https, sin mock) solo actúan si `EXPO_PUBLIC_APP_ENV=production`. No hay `eas.json` ni nada en el repo que lo fije. El export de auditoría, sin variables, contiene `localhost:8000`.
*Escenario:* se genera el build de beta olvidando las variables: apunta a localhost y ofrece la demo ficticia.
*Arreglo:* exigir `APP_ENV` y `API_URL` en builds no `__DEV__` (o en `app.config.ts`/perfil de build) y demo desactivada salvo opción explícita. Las cuentas nunca usan mock (correcto).

**C-06 — Permiso de fotos.** `photosPermission: 'cupii usa tus fotos solo para tu perfil de prueba en este dispositivo.'` Desde la Fase 4 las fotos se suben y se muestran a otras personas. Es información de privacidad falsa y motivo habitual de rechazo en tiendas. Corregir el texto (y revisar el de cámara).

**C-07 — Avatares a tamaño completo.** El mapper de miembros solo usa `urls.full`; `thumb` solo se usa en las fotos propias. Una lista de 20 conversaciones puede descargar 20 imágenes de hasta 2048 px; además la firma cambia cada TTL/2 (300 s en conexiones) y la caché por URL se invalida. Arreglo: `source` = `thumb` cuando `crop="head"`. Verificar que el encuadre usa proporciones (las dimensiones declaradas son las de `full`).

**C-08 — Reintento tras cambio de cuenta en otra pestaña.** La cookie es común: si B entra en otra pestaña, el `refresh` de la pestaña A devuelve tokens de B y `withAccess` repite la petición de A con ellos antes de que React cambie de ámbito. Los recursos con id ajeno darán 404, pero `PUT /me/profile` o `/me/preferences` no llevan id y podrían aplicarse a B si coincide `expectedVersion`. Arreglo: comparar `result.account.id` con la cuenta de la sesión y, si cambia, no reintentar.

**C-09 — Push tras cerrar sesión.** Sin red, `deleteDevice` y `/auth/logout` fallan y la sesión del servidor sigue viva, así que el servidor puede seguir enviando push (con nombre de pila en modo «detallado») a ese teléfono. `deleteAccount` no llama a `clearDelivered()`: quedan avisos de la cuenta borrada en la bandeja. Arreglo: reintentar la baja pendiente y vaciar la bandeja también al eliminar o expirar. Hoy el push está desactivado (`PUSH_PROVIDER=disabled`).

**C-10 — Socket detenido.** `open()` trata cualquier error de `getToken` como `unauthenticated` → `halt`. Si el acceso caducó estando sin red, no vuelve a conectar hasta pasar a segundo plano (`reconnectNow` no lo llama ninguna pantalla). El sondeo HTTP cada 15 s mitiga. Arreglo: si el error no es 401/403, `scheduleRetry()`.

**C-11** — Un error de render no capturado deja la pantalla por defecto del router o en blanco (comportamiento en release no verificado) y no hay telemetría. Exportar `ErrorBoundary` en `_layout.tsx`.

**C-12** — `createRepositories` importa `./mock` de forma estática; el bundle web contiene el catálogo ficticio y el export incluye sus imágenes. No hay datos reales, pero pesa y amplía superficie.

**C-13** — Incumplimientos menores de la regla de tokens/`AppText`, casi todos en componentes. `ProfileCard` y `SimulatedBadge` no se usan en ninguna pantalla (se pueden retirar).

## Sondeos periódicos (todos)
| Dónde | Intervalo | Condición |
|---|---|---|
| `features/chat/hooks.ts:147` | 60 s | socket caído (resumen) |
| `features/chat/hooks.ts:161,197` | 15 s | socket caído (conversación, mensajes) |
| `features/notifications/hooks.ts:54` | 60 s | pantalla/campana activa |
| `features/recommendations/hooks.ts:56` | 60 s | feed vacío y elegible |
| `features/rewards/hooks.ts:60` | 30 s | solo tras error |
| `features/profile-editor/hooks.ts:38` | ≥ 30 s, según caducidad de URL (TTL 6 h) | perfil propio |
| `features/cupid/useAssignmentDeck.ts:218` | 60 s (`setInterval`) | sin parejas, pestaña y app visibles |
| `features/notifications/SettingsScreen.tsx:183` | 60 s | reloj local, sin red |

`focusManager` está conectado a `AppState` (`ScopedProviders.tsx:35-41`), así que en segundo plano no se sondea. No se ha visto ningún bucle. Cada mensaje entrante invalida lista y resumen (`chat/cache.ts:7-10`), lo que recarga todas las páginas cargadas: asumible en beta. No hay `onlineManager`/NetInfo en nativo (informativo).

## Comprobado y correcto
- Refresh en `expo-secure-store` con `AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY` (`tokenStore.ts:28-30`); en web nada persistente; acceso solo en memoria.
- Sin `localStorage`, `sessionStorage` ni `console.*` fuera de tests. `AsyncStorage` solo guarda indicadores, id de dispositivo y datos de demo, con ámbito; en cuentas el registro de veredictos queda vacío (lo escribe solo la demo, `useEvaluationDeck.ts:92`).
- Contraseña pendiente de verificación solo en memoria (`pendingEmail.ts`).
- Caché de TanStack Query cancelada y vaciada durante el render al cambiar de ámbito (`ScopedProviders.tsx:25-32`); repositorios `dispose`, colas de chat/voto/decisión ligadas al repositorio; token push solo en memoria.
- Ninguna pantalla importa `data/mock`; una cuenta nunca usa mock (`createRepositories.ts:18-28`).
- Sin rutas de desarrollo, sandbox ni `X-Dev-User-Id`. Las rutas sin `AppGate` son las pestañas (protegidas por su `_layout`) y `auth/legal` (pública a propósito).
- Timeouts 15 s / 120 s; refresh single-flight con un solo reintento y control de generación; credenciales de subida solo al origen de la API.
- WebSocket: token solo en el primer frame, backoff exponencial con jitter (1–30 s, 12 intentos), ping/inactividad, pausa en segundo plano.
- Push: destino de lista cerrada con validación de UUID (`domain/notifications.ts:74-109,156-172`).
- Sin `accessibilityState`; viewport sin `user-scalable=no` ni `maximum-scale`; campos web ≥ 16 px.
- Pantallas principales con estados de carga/error (revisión por presencia de código, no visual).
- Rutas de API: los ids que llegan por URL al detalle de conexión, dispositivos, bloqueos y medidas se codifican.

## Falsos positivos descartados
- WebSocket nativo rechazado por `Origin`: ya contemplado (`apps/api/src/cupid_api/modules/chat/realtime/endpoint.py:60-67`). Requisito de despliegue: el origen público de la API debe estar en `CORS_ORIGINS`.
- `DataSourceProvider` con repositorio inerte `source: 'mock'`: todas sus operaciones rechazan; no sirve datos.
- `data/localImport.ts` importa el mock solo para leer datos locales antiguos de la propia cuenta.
- `IconButton size="sm"/"xs"`: completan 44 px con `hitSlop` en nativo (ver limitación web abajo).
- Sondeo del feed y de asignaciones: acotados y solo en primer plano.

## Pruebas y build
- `npx jest --silent`: **Test Suites 107 passed/107; Tests 1273 passed/1273**; 71,6 s. Aviso: un worker no terminó limpiamente (posible temporizador sin desmontar).
- `npx expo export --platform web`: **correcto**, salida en `/tmp/claude-0/s/531492688474/scratchpad/web-export`. Total 15 MB (12 MB `assets`, 3,6 MB `_expo`). JS principal: `__common` 2,32 MB (576 KB gzip) + `entry` 1,14 MB (300 KB gzip).
- `git status` posterior: sin cambios en código.

## No verificado
- Dispositivos físicos, simuladores iOS/Android y builds nativos (`dist`/APK/IPA): Keychain/Keystore, permisos, push, teclado, rendimiento real, VoiceOver/TalkBack.
- Navegador real: foco por teclado, vista 320×568, pie de acciones visible, contraste, y si `hitSlop` amplía el área táctil en react-native-web (el botón `xs` de `PhotoManager.tsx:332-343` mide 32 px).
- Comprobación contra una API en marcha (E2E).
- `npm audit`, ESLint, `tsc` y Prettier (fuera de este encargo).
