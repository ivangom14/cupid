# ADR 0015 — Persistencia de perfiles, retirada del sandbox, consentimiento y sincronización

- Estado: aceptada (Fase 4A, 2026-12-10)
- Relacionadas: [0004](0004-postgresql-fuente-de-verdad.md), [0009](0009-modelo-de-perfil-privacidad-y-sandbox.md), [0010](0010-sandbox-con-doble-activacion-explicita.md) (sustituida en lo relativo al sandbox), [0011](0011-sin-intenciones-y-preferencias-como-limites.md), [0013](0013-identidad-integrada-en-el-backend.md), [0014](0014-almacenamiento-de-fotos.md)

## Contexto

Los perfiles, roles, preferencias y borradores vivían en el dispositivo (por cuenta) y la API solo tenía un sandbox en memoria (`X-Dev-User-Id`). La Fase 4 hace de PostgreSQL la fuente de verdad, con varios dispositivos por cuenta, y debe dejar preparado el modelo para el emparejamiento (Fase 5) sin implementarlo.

## Decisión

1. **Modelo relacional** en el módulo `profiles` (migración `0003_profiles`), clave `accounts.id` (no hay segunda identidad): `profiles` (roles incluidos), `profile_interests` / `profile_lifestyle` / `profile_traits` / `profile_prompts` normalizadas (consultas e índices por id para afinidades), `search_preferences` con `genders text[]` + GIN (pocas opciones fijas, consulta recíproca `= ANY`), `onboarding_drafts` en `jsonb` acotado (texto tal como se escribe: nunca se consulta ni se publica). Ids del catálogo validados en la aplicación; CHECK solo para enumerados pequeños y estables.
2. **Fecha de nacimiento: única fuente `accounts.birth_date`** (bloqueada tras declararse, Fase 3). El perfil no la guarda ni la acepta; la edad se calcula al leer.
3. **Ubicación:** catálogo local de municipios (`localities`, 8.132 municipios de GeoNames ES con código INE, CC BY 4.0, CSV versionado y reproducible) con `geography(Point)` aproximado + GiST. El perfil guarda `locality_id`. Sin GPS ni llamadas externas al cambiar de ciudad. Las distancias serán **entre municipios**, aproximadas y redondeadas, nunca presentadas como exactas.
4. **Estados derivados, no almacenados:** completitud, `profileStatus` y elegibilidad (rol solicitado, perfil completo, consentimiento, cuenta activa, edad declarada ⇒ elegible; solicitado ∧ elegible ⇒ visible) se calculan en el servidor en cada lectura. Almacenarlos crearía deriva (la edad cambia, el consentimiento vive en `identity`, las fotos en `photos`). La Fase 5 aplicará las mismas reglas en SQL con los índices preparados.
5. **Sandbox retirado:** `/api/v1/me/*` pasa a ser real (`require_ready_account`, identidad solo del token). El sandbox no aporta ya nada que no cubran las pruebas con PostgreSQL real y compartía rutas con la API real; se eliminan rutas, almacén en memoria, `DEV_SANDBOX_ENABLED`, `make api-sandbox` y la cabecera `X-Dev-User-Id` del CORS. Las pruebas comprueban que la cabecera no concede nada.
6. **Ciclo de vida entre módulos:** `identity` publica oyentes (`AccountLifecycleListener`) que `profiles` y `photos` registran al arrancar; se ejecutan dentro de la transacción de identidad (eliminación de cuenta, cambio de consentimiento) y, tras el commit, una limpieza física opcional. `identity` no importa a nadie; los demás leen la cuenta con `account_facts`.
7. **Consentimiento `sensitive_profile_data`** (explícito, versionado, revocable; Fase 3) **obligatorio para «Busco pareja»**: activar el rol, guardar el género o las preferencias. Exclusivamente Cupido no lo necesita ni se le pide. Retirarlo desactiva «Busco pareja» y borra género y preferencias (política provisional: requiere revisión jurídica de base legal, conservación y EIPD antes de usuarios reales).
8. **Sincronización y conflictos:** escrituras por sección (perfil, preferencias, roles, cada foto) en lugar del perfil completo; control optimista con `expectedVersion` en perfil y preferencias (409 `version_conflict`: la app avisa, recarga y conserva lo escrito para que la persona decida); roles y operaciones de fotos son acciones explícitas e idempotentes (última escritura gana, sin formularios obsoletos). Actualización por recarga e invalidación (TanStack Query, foco y primer plano); sin WebSockets.
9. **Borrador en el servidor** para continuar el asistente en otro dispositivo; *debounce* y guardado al cambiar de paso; nunca publica nada. **Datos locales anteriores:** perfiles limpios en el servidor con **importación explícita** de lo guardado en el dispositivo (precarga del asistente, sin fotos, sin envío automático); se borran del dispositivo solo tras guardar con éxito.
10. **App:** la fuente de datos la decide el ámbito: demo ⇒ mock local; cuenta ⇒ API, sin recurrir nunca al mock si falla; Cupido y «Para ti» muestran estados vacíos reales en cuentas.

## Consecuencias

- Las pruebas de perfiles usan PostgreSQL real; desaparecen las del sandbox.
- La Fase 5 consultará candidatos con: `profiles.is_seeking`, género y preferencias recíprocas (`search_preferences`), edad desde `accounts.birth_date` (cuenta activa), consentimiento vigente (`identity.account_facts` o una vista de lectura que `identity` exponga), fotos listas (`photos.count_ready_photos`), distancia entre `localities.location`; siempre acotado e indexado, nunca todos contra todos.
- Exportación de datos (RGPD) y textos legales definitivos quedan pendientes antes de la beta.

## Anexo (2026-12-10, revisión de seguridad D de la Fase 4)

- **Consentimiento bajo bloqueo:** las escrituras de género, `seeking` y preferencias vuelven a leer el consentimiento **después** de bloquear la fila del perfil; la retirada bloquea esa misma fila antes de limpiar, así que una retirada concurrente o se ve (403) o limpia lo escrito al terminar (F-02).
- **Borrador:** sin consentimiento vigente, `PUT /me/onboarding-draft` descarta las claves `gender` y `preferences` (200, sin error), comprobado bajo el bloqueo de la fila del borrador (F-01). Su contenido se valida en profundidad (≤ 8 niveles, ≤ 2.000 nodos, números finitos, sin caracteres de control); si la forma `jsonb` supera el CHECK de 32 KiB ⇒ 422, nunca 500 (F-03).
- **Robustez y registros:** caracteres de control en textos ⇒ 422 (y se eliminan de la búsqueda de municipios); cuerpos JSON > 256 KiB ⇒ 413 antes de analizarlos (F-04, F-05); el motor SQL oculta parámetros y los errores de BD no controlados solo registran tipo, SQLSTATE y pila (F-06).
- **Cliente:** tras `dispose()` (cierre de sesión o cambio de cuenta) ningún paso posterior de una operación en vuelo sale a la red (F-09).
