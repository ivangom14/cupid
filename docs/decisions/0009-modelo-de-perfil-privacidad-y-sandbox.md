# ADR 0009 — Modelo de perfil, separación pública/privada y sandbox de desarrollo

> **Nota de estado (2026-12-08):** la activación del sandbox descrita abajo («por defecto en development/test») queda **sustituida** por [ADR 0010](0010-sandbox-con-doble-activacion-explicita.md): desactivado por defecto y doble activación explícita.

> **Nota (2026-12-08, Fase 2E):** las intenciones sentimentales (`intent`, `preferences.intents`) y las preferencias «imprescindibles» (`strict.*`) descritas abajo fueron **eliminadas**; edad y distancia son ahora límites estrictos. Ver [ADR 0011](0011-sin-intenciones-y-preferencias-como-limites.md). Las claves de AsyncStorage pasan a v2 (con migración desde v1); el encuadre de fotos se describe en [ADR 0012](0012-recorte-como-metadatos-y-parche-de-react-native-web.md).

**Contexto.** La Fase 2 crea perfiles, roles y preferencias antes de la autenticación (Fase 3) y de la persistencia en PostgreSQL (Fase 4). El perfil contiene datos personales y algunos sensibles (género + géneros buscados revelan orientación: art. 9 RGPD). Debe probarse en el iPhone y quedar listo para el futuro emparejamiento.

**Decisión.**
- **Roles independientes** `{ cupid, seeking }` (al menos uno). Solo Cupido no necesita perfil sentimental: le basta nombre de pila y fecha de nacimiento (edad **declarada** ≥ 18; la verificación es de la Fase 3).
- **Modelo por secciones:** `basics` (nombre, fecha, ciudad, género), `about` (bio, profesión, intereses, estilo de vida, rasgos), `intent`, `prompts`, `photos` (metadatos con orden, principal = posición 0, estado de procesamiento y de moderación), `preferences` (géneros, edad, distancia, intenciones y qué es imprescindible).
- **Vistas separadas:** `MyProfile` (propietario) frente a `PublicProfileView` / `PublicProfile` (resto de personas). La vista pública **nunca** incluye fecha exacta, género, preferencias, ubicación precisa ni completitud. Tabla de visibilidad en [ARCHITECTURE §7](../ARCHITECTURE.md).
- **Completitud y elegibilidad derivadas** (no almacenadas): `cupidReady`, `seekingReady`, requisitos que faltan y porcentaje. Candidato futuro = `seeking ∧ seekingReady` (Fase 4 añadirá cuenta activa, pausa y bloqueos).
- **Restricciones obligatorias** (géneros mutuos, mayoría de edad, rol activo, perfil completo) frente a **preferencias flexibles** marcables como imprescindibles (`strict.age` por defecto, `strict.distance` y `strict.intent` no).
- **Sandbox de desarrollo:** las rutas `/api/v1/me/*` solo se montan con `dev_sandbox_enabled` (por defecto en development/test; prohibido en staging/production por validación de configuración), identifican con la cabecera `X-Dev-User-Id` y guardan en memoria (máx. 100 usuarios). **No es autenticación**; la Fase 3 sustituye la dependencia `current_user_id`.
- **App en demo:** el perfil propio se guarda en AsyncStorage (`cupii.demo.my-profile.v1`, borrador `cupii.demo.profile-draft.v1`), aislado del catálogo sintético; se presenta como «Perfil de prueba · solo en este dispositivo». Los roles siguen en `SessionProvider` (`cupii.roles.v1`) hasta la Fase 4.
- **Fotos:** solo metadatos en la API; en la app, fotos ficticias de prueba o del dispositivo (`expo-image-picker`, sin EXIF, sin subir nada). Límites configurables en el catálogo (6 máx., 1 mín. para buscar pareja, JPEG/PNG/WebP/HEIC, 10 MB, lado corto ≥ 320 px).

**Consecuencias.**
- La Fase 4 implementa el puerto `ProfileStore` con SQLAlchemy y migraciones (esquema previsto en ARCHITECTURE §8) y un repositorio `api` en la app que traduce `saveProfile` a los endpoints por sección.
- Antes de usuarios reales: consentimiento explícito para género/preferencias, revisión jurídica (PRODUCT §6), exportación y eliminación de datos.
