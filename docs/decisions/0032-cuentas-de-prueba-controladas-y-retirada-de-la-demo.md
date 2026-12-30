# ADR 0032: Autenticación real, retirada del modo demo y cuentas de prueba controladas

- Estado: aceptada (Fase 14, 2026-12-30), **pendiente de validación del propietario**.
- Relacionadas: [0013](0013-identidad-integrada-en-el-backend.md) (identidad), [0015](0015-persistencia-de-perfiles-y-sincronizacion.md) (la app usa solo los repositorios `api` en cuentas), [0016](0016-motor-de-emparejamiento-hibrido-acotado.md) (emparejamiento), [0021](0021-seguridad-transversal-y-bloqueos.md) (autorización entre personas), [0025](0025-reputacion-niveles-insignias-y-ranking.md) (ranking), [0028](0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md) (guardas de configuración). Fase: [14](../phases/14-real-auth-and-demo-removal.md).

## Contexto

La app arrancaba con una opción «Probar la demo sin cuenta»: un ámbito local `demo` con repositorios simulados (`data/mock`), parejas, recomendaciones y fotos ficticias, y botones para reiniciarla. Para usuarios reales esto es confuso y peligroso: datos ficticios que parecen personas, una vía de entrada sin cuenta y código de fixtures empaquetado en la app.

El propietario necesita a la vez **cuentas suyas de prueba** (`*full@example.com`) para recorrer la app completa con actividad real (votos, recomendaciones, matches, chats, insignias, ranking), sin recibir correos y sin añadir cada cuenta a mano al código.

## Decisión

### 1. La app no tiene modo demo

- Se retiran `enterDemo`/`leaveDemo`/`demoAvailable`, el ámbito `{ kind: 'demo' }`, el estado `demo`, la baraja local de Cupido, las fotos de prueba, la importación de datos locales anteriores, el registro local de votos, «Reiniciar demo» y todas las marcas «Demo».
- `createRepositories(transport)` construye **siempre** los repositorios `api`. `EXPO_PUBLIC_DATA_SOURCE` distinto de `api` hace fallar la configuración («retired in phase 14»).
- `data/mock` se conserva **solo** como material de pruebas automatizadas: ESLint (`no-restricted-imports` en todo `src/` salvo pruebas) y `src/test/noDemoInRuntime.test.ts` impiden que el código de la app lo importe o muestre textos de demo.
- Las claves locales antiguas (`cupii.auth.demo.v1`, `cupii.scope.demo.*`, `activity.v1`) se borran al arrancar.
- Las herramientas de desarrollo de la API (`devtools/*`, cuentas sintéticas marcadas en `dev_synthetic_accounts`) se mantienen: solo desarrollo, se niegan en staging/producción y no son una vía de acceso.

### 2. Cuentas de prueba controladas

- **Patrón único** (`identity/domain/test_accounts.py`): tras normalizar, `^[a-z0-9._-]*full@example\.com$`. Cualquier dirección nueva que lo cumpla entra sin cambiar código; no entran subdominios, dominios parecidos, `full` en otra posición, etiquetas `+x` ni caracteres Unicode parecidos.
- **Marca persistida** `accounts.is_test_account` con `CHECK` en PostgreSQL ligado al patrón (no se puede marcar otra dirección) e índice parcial. La migración `0017` marca las cuentas existentes del patrón **sin verificarlas ni tocar datos**.
- **El patrón no concede nada**: el alta pública de esas direcciones se rechaza en todos los entornos (`422 email_reserved`, también por Google/Apple con correo verificado). Solo la CLI de operación (`make test-account`, `make test-account-password`, `make test-accounts`) o la carga `make cuentas-prueba` las crean o adoptan, y solo si `Settings.test_accounts_allowed`.
- **Entornos**: desarrollo/test permitidas por defecto con contraseña común `123456ivan`; staging solo con `TEST_ACCOUNTS_ENABLED=true` y una `TEST_ACCOUNT_PASSWORD` propia distinta; producción **nunca** (`TEST_ACCOUNTS_ENABLED=true` impide arrancar; una fila marcada no puede iniciar sesión ni refrescar: 403/401).
- **Sin correos**: supresión central en dos capas (`drain_outbox` descarta antes de enviar y `SuppressingEmailSender` envuelve cualquier remitente). Reenvío y recuperación no emiten códigos; las cuentas se crean verificadas.
- **Cohorte cerrada**: dos cuentas solo pueden relacionarse si están en la misma cohorte (`safety.application.policy.authorize_pairs`/`authorize_cupid_members`, `same_cohort` en el predicado SQL de búsqueda y en la selección de asignaciones; ranking y «Descubrir Cupidos» por cohorte). Así sus votos, matches y chats nunca alcanzan a usuarios reales y su actividad sigue sirviendo para probar ranking y recompensas.
- **Estadísticas de negocio** de emparejamiento, evaluaciones y conexiones las excluyen (`testAccountsExcluded`).

### 3. Correo real

- `SmtpEmailSender` con STARTTLS o TLS implícito (exclusivos), tiempo de espera, reintentos con espera exponencial solo en fallos transitorios y un único `Message-ID` por mensaje (sin duplicados), cabeceras `Auto-Submitted`, `Reply-To` opcional y versión HTML con la marca (sin imágenes remotas ni seguimiento). Registro de entrega con tipo, intentos y clase de error, **nunca** destinatario, asunto ni cuerpo.
- Staging/producción exigen `EMAIL_BACKEND=smtp` y un remitente de dominio real (no `.local`, `localhost` ni `example.com`).
- No se contrata ningún proveedor: la configuración y los pasos (SPF, DKIM, DMARC) quedan documentados en [AUTH_PROVIDERS.md](../AUTH_PROVIDERS.md).

### 4. Google y Apple

- Google en la app con `expo-auth-session` (web: `id_token` implícito con `nonce` del servidor; nativo: código + PKCE con el *client id* de la plataforma y el esquema invertido), validación del `id_token` en la API como hasta ahora (`GOOGLE_CLIENT_IDS`). Nativo requiere *development build* (no Expo Go).
- Apple sigue siendo nativo en iOS (`expo-apple-authentication`). Apple en web/Android queda pendiente (Services ID, dominio y URL de retorno) y documentado.
- Nunca se vinculan cuentas por coincidencia de correo (409 `link_required`); la vinculación se hace desde una sesión iniciada.

## Consecuencias

- La primera pantalla es siempre el acceso real (bienvenida, crear cuenta, iniciar sesión, Google/Apple si están configurados).
- Las pruebas automatizadas usan el ámbito `FIXTURE_SCOPE` (una cuenta ficticia) y los dobles de `data/mock`; cientos de pruebas de la demo se han retirado o reescrito contra la API simulada.
- Las 10 cuentas del propietario y las futuras del patrón viven aisladas de los usuarios reales; si se quisieran mezclar con usuarios reales en una beta, habría que revisar esta decisión.
- Pendiente (no se hace sin aprobación): estadísticas de reputación/recompensas/moderación sin filtrar por cohorte (en producción no hay cuentas de prueba), revocación del token de Apple al eliminar la cuenta (exige clave de Apple), registro del dominio de envío para el relé privado de Apple, passkeys y teléfono.

## Alternativas descartadas

- **Lista fija de correos en el código**: obliga a cambiar código por cada cuenta (lo descartó el propietario).
- **Reconocer el patrón solo por el correo, sin marca**: cualquiera podría registrarse con una dirección del patrón y obtener el trato especial; la marca + `CHECK` + alta pública rechazada lo impide.
- **Mantener la demo solo en desarrollo**: seguiría empaquetando fixtures y dos caminos de datos; las cuentas de prueba reales cubren el mismo uso con el código de producción.
