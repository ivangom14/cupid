# Roadmap de cupii

> Regla: **no se avanza de fase sin validación explícita del propietario**. Cada fase termina con una app ejecutable.
> Estado: ✅ completada · 🧪 implementada, pendiente de validación · ⏳ pendiente.
> IDs de tarea: `F<fase>-<área>-<n>` (áreas: MOB móvil, API backend, INF infra, QA calidad, DOC documentación, SEC seguridad).

| Fase | Nombre | Estado |
|---|---|---|
| 1 | Fundamentos técnicos y primera interfaz | ✅ (validada por el propietario) |
| 1B | Rediseño UX/UI e interacciones locales | ✅ (validada por el propietario en Safari de iPhone) |
| 1C | Refinamiento visual y funcional; perfiles sintéticos | ✅ (aceptada como base el 2026-12-08) |
| 2 | Perfiles, roles y preferencias (UI + dominio, aún local; incluye 2E) | ✅ (validada por el propietario el 2026-12-09 al autorizar la Fase 3) |
| 3 | Identidad, autenticación y seguridad de acceso | ✅ (aceptada de forma general por el propietario al autorizar la Fase 4, 2026-12-10) |
| 4 | Persistencia e integración de perfiles con el backend | ✅ (validada de forma suficiente por el propietario al autorizar la Fase 5, 2026-12-11) |
| 5 | Motor de emparejamiento y asignación a Cupidos | ✅ (validada de forma suficiente por el propietario al autorizar la Fase 6, 2026-12-12) |
| 6 | Evaluaciones comunitarias, votaciones y respaldo de parejas | 🧪 |
| 7 | Recomendaciones comunitarias, aceptación mutua y matches reales | ✅ (validada suficientemente al autorizar la Fase 8, 2026-12-19) |
| 8 | Seguridad entre usuarios: bloqueo, denuncia y moderación | ✅ (validada suficientemente al autorizar la Fase 9, 2026-12-20) |
| 9 | Chat privado entre matches | ✅ 🧪 (pendiente de tu validación) |
| 10 | Reputación, impacto y rankings de Cupidos | ⏳ |
| 11 | Recompensas y visibilidad | ✅ 🧪 (pendiente de validación del propietario) |
| 12 | Notificaciones y comunicaciones | ✅ 🧪 (pendiente de validación del propietario; push real sin probar) |
| 13 | Moderación avanzada, robustez y pruebas de carga | ⏳ |
| 14 | Preparación de beta privada y publicación | ⏳ |

**Numeración confirmada** por el propietario en el enunciado de la Fase 7 (2026-12-19): 8 seguridad/moderación, 9 chat, 10 reputación y rankings, 11 recompensas y visibilidad, 12 notificaciones.

Ajuste respecto a la propuesta inicial: **bloqueo y denuncia** se hacen en la Fase 8 (antes del chat de la Fase 9) y la **verificación de edad declarada** a la Fase 3, para no depender de la Fase 12 en medidas imprescindibles.

---

## Fases completadas

El detalle (alcance, tareas, criterios, pruebas y limitaciones) está en el histórico: [Fase 1](phases/01-foundation.md) · [Fase 1B](phases/01B-design-and-ux.md) · [Fase 1C](phases/01C-realistic-demo.md).

---

## Fase 2 — Perfiles, roles y preferencias 🧪

**Objetivo:** creación, edición y configuración del perfil (roles, fotos, preferencias) probable en el iPhone antes de la autenticación, con contratos de API y modelo preparado para el emparejamiento. Detalle: [phases/02](phases/02-profiles-and-preferences.md) · contrato [02](phases/contracts/02-contract.md).
**Dependencias:** Fases 1–1C.

| ID | Tarea | Estado |
|---|---|---|
| F2-API-1 | Módulo `profiles` (dominio, servicio, almacén en memoria), catálogo y sandbox `/me` desactivado por defecto con doble activación explícita (ADR 0010) | 🧪 |
| F2-API-2 | Contratos: OpenAPI y catálogo exportados, tipos TS generados, casos de validación compartidos (ADR 0008) | 🧪 |
| F2-SEC-1 | Clasificación de datos y vista pública sin datos privados (ADR 0009, ARCHITECTURE §7) | 🧪 |
| F2-MOB-1 | Asistente con borrador y recuperación; solo Cupido = paso 1 (7 pasos; **6 desde la 2E**) | 🧪 |
| F2-MOB-2 | Preferencias privadas (géneros, edad, distancia; las intenciones e «imprescindibles» se retiraron en la 2E) | 🧪 |
| F2-MOB-3 | Roles independientes; activar Busco pareja exige completar el perfil para ser candidato | 🧪 |
| F2-MOB-4 | Gestor de fotos (muestras ficticias / dispositivo; principal, orden, sustituir, eliminar) | 🧪 |
| F2-MOB-5 | Pestaña Perfil: cabecera propia, completitud, «Ver como me ven», edición por secciones | 🧪 |
| F2-QA-1 | Pruebas de dominio, contratos, pantallas y Playwright; regresión de Cupido y Para ti | 🧪 |
| F2-REV-1 | Revisión técnica final: D-3 corregido, aviso de fotos en web, generador de contratos revisado (ADR 0008, anexo) | 🧪 ☁️ |

**Criterios de aceptación**
- Validaciones equivalentes en cliente y servidor (casos compartidos en verde en pytest y Jest).
- Solo Cupido no necesita perfil sentimental, no ve preferencias ni completitud y no es candidato.
- Fecha exacta, género y preferencias nunca aparecen en la vista pública ni en la vista previa.
- El borrador sobrevive a recargar; cancelar una edición no guarda; reiniciar la demo borra perfil y borrador.
- `/api/v1/me/*` no existe en staging/producción. Cupido y «Para ti» siguen funcionando igual.
- **Validación:** el propietario probó la Fase 2 en Safari; sus hallazgos se resolvieron en la Fase 2E (abajo), cuya batería sustituye a P1–P20.

### Fase 2E — Refinamiento de la experiencia ✅ (pendiente de validación del propietario)
**Objetivo:** corregir lo hallado en la validación en Safari antes de la Fase 3. Detalle: [phases/02E](phases/02E-ux-refinement.md) · contrato [02E](phases/contracts/02E-contract.md) · ADR [0011](decisions/0011-sin-intenciones-y-preferencias-como-limites.md), [0012](decisions/0012-recorte-como-metadatos-y-parche-de-react-native-web.md).

| ID | Tarea | Estado |
|---|---|---|
| F2E-WEB-1 | Sin zoom accidental (viewport, `touch-action`, 16 px), sin desplazamiento lateral, pie visible con teclado | 🧪 (emulado) |
| F2E-WEB-2 | Error «Cannot find single active touch» corregido (parche RNW) y gestos cancelados sin voto | 🧪 (emulado) |
| F2E-WEB-3 | Foco visible solo con teclado; estados `aria-*` | 🧪 |
| F2E-MOB-1 | Asistente de 6 pasos; fecha con selectores Día/Mes/Año; «Siguiente» desactivado con ayuda | 🧪 |
| F2E-MOB-2 | Sin intenciones; preferencias simplificadas (géneros + «cualquier género», edad 18–99, distancia 5–300 km) | 🧪 |
| F2E-MOB-3 | Selector directo de fotos, menú «⋯» y editor de encuadre 4:5 con metadatos `crop` | 🧪 (emulado) |
| F2E-API-1 | API sin intenciones, `PATCH /me/photos/{id}`, 132 casos de validación compartidos | 🧪 |

**Criterios de aceptación**
- `make check` en verde; Playwright emulado a 4 tamaños; ningún límite de preferencias se amplía en silencio al migrar.
- **Validación:** el propietario ejecuta la batería 2E del README en Safari (iPhone) y Expo Go. Hasta entonces los arreglos de Safari no se dan por resueltos (WebKit no probado). **No empezar la Fase 3 antes.**

## Fase 3 — Identidad, autenticación y seguridad de acceso 🧪

**Objetivo:** cuentas reales en PostgreSQL, registro, verificación, acceso, sesiones, recuperación, edad declarada, consentimientos, cuenta y preparación de Apple/Google. Detalle: [phases/03](phases/03-identity-and-authentication.md) · contrato [03](phases/contracts/03-contract.md) · [ADR 0013](decisions/0013-identidad-integrada-en-el-backend.md).
**Dependencias:** Fase 2/2E (contratos, validación de fecha, sandbox aislado).

| ID | Tarea | Estado |
|---|---|---|
| F3-A | ADR 0013, contrato HTTP en Python + tipos TS generados, contrato móvil (`authContext`) | ✅ |
| F3-B | Módulo `identity`, migración `0002_identity`, Argon2id, sesiones con refresh rotatorio, correo (Mailpit), OIDC con JWKS, límites de frecuencia | 🧪 |
| F3-C | Pantallas de acceso, registro, verificación, inicio de sesión y recuperación; sesión segura (SecureStore / cookie HttpOnly) con renovación *single-flight* | 🧪 (Chromium emulado) |
| F3-D | Requisitos (edad declarada, documentos), consentimientos, cuenta y seguridad (sesiones, contraseña, eliminación), aislamiento local por cuenta, modo demo | 🧪 (Chromium emulado) |
| F3-E | Integración E2E con API real, revisión de seguridad (D) y revisión final independiente (E), documentación | 🧪 |
| F3-F | Entorno del servidor: Compose (PostgreSQL + Mailpit en 127.0.0.1), `make env/services/api/app/tailnet/status/stop`, HTTPS privado con `tailscale serve` | 🧪 (Docker real en el contenedor; Tailscale e iPhone sin probar) |

**Criterios de aceptación**
- `make check` verde; migraciones reproducibles; recorrido E2E real (web) de registro → verificación → requisitos → onboarding → cuenta → cierre de sesión → recuperación → eliminación.
- Sin tokens en AsyncStorage/localStorage; sin enumeración; BOLA probado; demo separado de cuentas reales.
- **Validación:** el propietario ejecuta la batería Fase 3 del README en Safari (HTTPS por Tailscale) y Expo Go. **No empezar la Fase 4 antes.**

## Fase 4 — Persistencia e integración de perfiles 🧪
**Objetivo:** perfil, roles, preferencias, intereses, preguntas, borrador y fotos con su encuadre en el servidor (PostgreSQL + ficheros), recuperables desde cualquier dispositivo, persistentes tras reinicios y eliminados con la cuenta; demo separada. Detalle: [phases/04](phases/04-profile-persistence-and-storage.md) · contrato [04](phases/contracts/04-contract.md) · [ADR 0014](decisions/0014-almacenamiento-de-fotos.md) · [ADR 0015](decisions/0015-persistencia-de-perfiles-y-sincronizacion.md).
**Dependencias:** Fase 3.

| ID | Tarea | Estado |
|---|---|---|
| F4-A | ADR 0014/0015, contratos Python → TS, interfaz de repositorios móvil, oyentes de ciclo de vida de la cuenta, retirada del sandbox | ✅ |
| F4-B | Perfiles en PostgreSQL (`0003_profiles`): municipios (GeoNames ES), `/me/*` reales, `expectedVersion`, borrador, consentimiento, elegibilidad calculada, proyecciones | 🧪 |
| F4-C | Fotos (`0004_photos`): reserva idempotente + subida, Pillow → WebP sin metadatos, límite 6 concurrente, URL firmadas + BD, mantenimiento, copia/restauración | 🧪 |
| F4-D | App: repositorios `api` por ámbito, roles del servidor, subida con progreso, `CityField`, consentimiento, autoguardado, conflictos, importación local, estados vacíos | 🧪 (Chromium emulado) |
| F4-E | Revisión de seguridad D (10 hallazgos corregidos), E2E real API + navegador con dos contextos, imagen Docker, documentación | 🧪 |

**Criterios de aceptación**
- `make check` verde; migraciones reproducibles (base ↔ head); E2E real: dos cuentas, reinicio de API y PostgreSQL, eliminación sin restos.
- Sin mock en cuentas; BOLA en perfiles y fotos; fotos sin EXIF; límite de 6 con concurrencia; URL firmadas revocadas al borrar.
- **Validación:** el propietario ejecuta la batería Fase 4 del README en Safari (HTTPS por Tailscale) y Expo Go. **No empezar la Fase 5 antes.**
- Fuera de alcance (pendiente antes de la beta): exportación de datos (RGPD), moderación de fotos, S3 real, límites de frecuencia compartidos entre réplicas.

## Fase 5 — Motor de emparejamiento y asignación a Cupidos ✅
Detalle: [phases/05](phases/05-matchmaking-engine.md) · [ADR 0016](decisions/0016-motor-de-emparejamiento-hibrido-acotado.md).

| ID | Tarea | Estado |
|---|---|---|
| F5-A | Diseño: ADR 0016 (híbrido acotado), contrato, esquemas y rutas → OpenAPI → TS, dominio puro (compatibilidad recíproca, afinidad `aff-1`, cubos, exposición, chispas) | ✅ |
| F5-B | Generación: `0005_matchmaking`, índice de candidatos sincronizado en la transacción, búsqueda acotada PostGIS con cursor, invalidación dirigida, concurrencia | 🧪 |
| F5-C | Asignación: reservas temporales, topes por Cupido/pareja/persona, exposición, revalidación en vivo, API `/cupid/*`, fotos ligadas a la asignación | 🧪 |
| F5-D | App: repositorio real, `AssignmentScreen`, precarga, estados, sin votos en cuentas, navegación de prueba | 🧪 |
| F5-E | Simulaciones A/B/C, generador sintético, escenario de aceptación, benchmark, revisión de seguridad, documentación | 🧪 |

**Criterios de aceptación**
- Ninguna pareja incumple la compatibilidad recíproca (pruebas de dominio, equivalencia SQL ≡ dominio y simulación); sin duplicados ni autoemparejamientos.
- Un Cupido nunca recibe una pareja de la que forma parte ni la misma dos veces; los cambios de perfil invalidan solo las parejas afectadas.
- Sin votos reales en cuentas; demo intacta; `make check` verde; benchmark medido (sin afirmar capacidad no medida).
- **Validación:** escenario de aceptación en el iPhone (README). **No empezar la Fase 6 antes.**

## Fase 6 — Evaluaciones comunitarias, votaciones y respaldo de parejas 🧪
Detalle: [phases/06](phases/06-community-evaluations.md) · [ADR 0017](decisions/0017-evaluaciones-comunitarias-y-respaldo.md) · [ADR 0018](decisions/0018-ciclos-de-evaluacion.md).

| ID | Tarea | Estado |
|---|---|---|
| F6-A | Diseño: ADR 0017/0018, contrato, tipos de dominio, esquemas y rutas → OpenAPI → TS | ✅ |
| F6-B | `0006_evaluations`, voto idempotente y transaccional sobre una asignación autorizada, agregados, actividad, ciclos, reconciliación, invalidación auditada, CLI | 🧪 |
| F6-C | Respaldo híbrido (mínimos + Wilson), estados, política versionada y auditable, simulaciones | 🧪 |
| F6-D | App: gesto y botones reales, cola de envío con reintentos idempotentes, contadores confirmados, «Mi actividad» real | 🧪 |
| F6-E | Revisión de seguridad, E2E real, benchmark, datos sintéticos y escenario | 🧪 |

**Criterios de aceptación**
- Un voto por Cupido, pareja y ciclo garantizado por PostgreSQL; idempotencia por `operationId`; sin deshacer encubierto; autoevaluación imposible también por SQL.
- Agregados reconstruibles (`make evaluations-reconcile` sin diferencias); la pareja respaldada deja de pedir evaluaciones.
- Contadores solo tras la confirmación del servidor; demo intacta; `make check` verde; E2E real.
- **Validación:** escenario de aceptación en el iPhone (README). **No empezar la Fase 7 antes.**

## Fase 7 — Recomendaciones comunitarias, aceptación mutua y matches reales ✅ (validada suficientemente al autorizar la Fase 8)
Detalle: [phases/07](phases/07-recommendations-and-matches.md) · [ADR 0019](decisions/0019-oportunidades-de-conexion-y-recomendaciones.md) · [ADR 0020](decisions/0020-decisiones-matches-y-conexiones.md).

| ID | Tarea | Estado |
|---|---|---|
| F7-A | Diseño: ADR 0019/0020, contrato, `0007_connections`, reglas puras, esquemas y rutas → OpenAPI → TS, revalidación y puertas entre módulos | ✅ |
| F7-B | Motor: oportunidades compartidas desde parejas `supported` (bucle + generación perezosa), topes, orden, caducidad, reconciliación, simulaciones | ✅ |
| F7-C | Decisiones privadas, deshacer controlado, match atómico y único, conexiones, atribución a Cupidos, eliminación de cuenta, fotos autorizadas | ✅ |
| F7-D | App: «Para ti» real, pantalla de match, Mis conexiones, Mi impacto | ✅ |
| F7-E | Seguridad adversarial, concurrencia, E2E, rendimiento, documentación | ✅ (99 pruebas adversarias, E2E 83/83, emulado 25/25; falta el iPhone) |

**Criterios de aceptación**
- Solo se crea un match con dos aceptaciones vigentes sobre una recomendación válida y revalidada; único por pareja garantizado por PostgreSQL (A–B ≡ B–A); reintentos y aceptaciones simultáneas ⇒ un match.
- Ninguna persona conoce la decisión de la otra antes del match (respuestas, orden, contadores ni errores).
- Recomendaciones solo desde respaldo comunitario real; sin duplicados; recuperables tras reinicio (`make connections-reconcile` limpio).
- Demo intacta; `make check` verde; E2E real del ciclo completo.
- **Validación:** escenario de aceptación en el iPhone (README). **No empezar la Fase 8 antes.**

> **Numeración desde la Fase 7** (confirmada por el propietario en el enunciado de la Fase 7): 8 seguridad y moderación, 9 chat, 10 reputación y rankings, 11 recompensas y visibilidad, 12 notificaciones.

## Fase 8 — Seguridad entre usuarios: bloqueo, denuncia y moderación ✅ (validada suficientemente al autorizar la Fase 9)
Detalle: [phases/08](phases/08-trust-safety-and-moderation.md) · [ADR 0021](decisions/0021-seguridad-transversal-y-bloqueos.md) · [ADR 0022](decisions/0022-moderacion-denuncias-medidas-y-administracion.md) · [ADR 0023](decisions/0023-publicacion-y-moderacion-de-fotos-y-perfiles.md) · [operación](trust-safety/operations.md).

| ID | Tarea | Estado |
|---|---|---|
| F8-A | Arquitectura: módulo `safety`, política central, bloqueos, restricciones, contratos, roles administrativos, `0008_trust_safety` | ✅ |
| F8-B | Denuncias, evidencias, casos, prioridades, medidas, apelaciones, auditoría encadenada, API administrativa, CLI | ✅ |
| F8-C | Integración en identidad, perfiles, fotos, motor, evaluaciones, recomendaciones, matches y consentimientos | ✅ |
| F8-D | App (bloquear, denunciar, centro de seguridad, apelaciones, cuenta suspendida) y panel de moderación `apps/admin` | ✅ |
| F8-E | Revisión independiente, adversarial, concurrencia, privacidad, rendimiento, normativa y documentación | ✅ (ver phases/08) |

**Criterios de aceptación**
- Bloqueos, restricciones y suspensiones aplicados en el backend en todos los módulos, incluidas peticiones directas, pantallas antiguas y URL de fotos ya firmadas.
- Un bloqueo termina el match para siempre y nunca se restaura; ningún match nuevo tras un bloqueo, ni siquiera en carrera.
- Denuncias sin voto ni sanción automática; denunciante protegido; casos sin duplicados; estados validados en servidor; medidas apelables y auditadas.
- Roles solo por CLI; revocación inmediata; sin escalada de privilegios; auditoría inalterable desde la aplicación.
- `make check` verde; E2E de los escenarios A–G; demo intacta.
- **Validación:** batería S1–S24 ([anexo de phases/08](phases/08-trust-safety-and-moderation.md)) en el iPhone y el panel; validada suficientemente al autorizar la Fase 9.

**Requisitos antes de una beta con usuarios externos** (no se cumplen todavía): MFA administrativa, verificación real de edad, procedimientos jurídicos (menores, contenido ilegal, requerimientos, art. 18 DSA), revisión de textos y plazos, publicación de fotos `pre_review` con capacidad real de revisión ([RELEASE_CHECKLIST](RELEASE_CHECKLIST.md)).

## Fase 9 — Chat privado entre matches ✅ 🧪 (pendiente de validación)
Detalle: [phases/09](phases/09-private-chat.md) · [ADR 0024](decisions/0024-chat-privado-y-tiempo-real.md) · [contrato](phases/contracts/09-contract.md).

| ID | Tarea | Estado |
|---|---|---|
| F9-A | Módulo `chat`, `0009_chat`, API HTTP, idempotencia, lectura y contadores, integración con conexiones, seguridad y moderación | ✅ |
| F9-B | WebSocket autenticado, hub en memoria, revalidación (sesión, bloqueo, medidas, outbox), señales de identidad, E2E real | ✅ |
| F9-C | App: pestaña Mensajes, conversación, socket con reconexión, cola de envío, denunciar y bloquear desde el chat | ✅ |
| F9-D | Revisión independiente y adversarial; correcciones (D-01…D-07) | ✅ |

**Criterios de aceptación**
- Solo las dos personas de un match vigente acceden; tercero ⇒ 404 idéntico; sin acceso ⇒ 410 sin motivo; identidad solo del token.
- Un mensaje se guarda una vez (reintentos y reconexiones sin duplicados), en orden, y se notifica solo tras el commit; recuperación desde PostgreSQL tras desconexiones o reinicios.
- Bloqueo, restricción, suspensión, cierre de sesión y eliminación cortan el chat y el socket al momento.
- Denunciar un mensaje guarda solo ese mensaje; nada de contenido en logs, eventos ni métricas.
- `make check` verde; `make chat-e2e` y E2E de navegador verdes; demo intacta.
- **Validación:** batería M1–M17 del README en el iPhone (Safari por HTTPS y Expo Go). **No empezar la Fase 10 antes.**

**Pendiente antes de usuarios reales:** plazo de conservación (revisión jurídica), prueba de carga de sockets, `wss://` en staging, `LISTEN/NOTIFY` si hay más de una instancia.

## Fase 10 — Reputación, niveles, insignias y ranking de Cupidos ✅ 🧪 (pendiente de tu validación)
Detalle: [phases/10](phases/10-ranking-levels-badges.md) · [ADR 0025](decisions/0025-reputacion-niveles-insignias-y-ranking.md).

**Implementado:**
- Reputación interna calculada en el servidor (`rep-1`) desde la atribución `attr-1`: aceptación mutua, conversación recíproca (booleano) y feedback voluntario; puntuación Beta conservadora; sin puntos por acción ni decaimiento.
- Seis niveles con histéresis, 11 insignias (`badges-1`) históricas y revocables de forma trazable.
- Ranking general **voluntario** (opt-in), con elegibilidad, bandas, posiciones compartidas y mínimo de 5 participantes; perfil público con handle aleatorio y sin fotos.
- Antiabuso (neutralización, revisión humana, congelación con medidas), ledger solo inserción, CLI de operación.
- App: tarjeta en Perfil, «Mi reputación», insignias, clasificación, perfil público y feedback en el detalle de la conexión.

**Criterios de aceptación pendientes:** batería manual del README (iPhone: Safari por HTTPS y Expo Go). La Fase 11 se empezó por encargo del propietario con la 10 aún sin validar.

**Pendiente antes de usuarios reales:** revisión jurídica (información sobre la reputación, ranking y feedback), recalibrar `rep-1` con datos reales, benchmark del recálculo y del ranking a volumen, señales de dispositivo para multicuentas.

## Fase 11 — Recompensas y visibilidad ✅ 🧪 (pendiente de validación)
Detalle: [phases/11](phases/11-rewards-and-visibility.md) · [ADR 0026](decisions/0026-recompensas-y-visibilidad-de-cupidos.md) · [contrato](phases/contracts/11-contract.md).

| ID | Tarea | Estado |
|---|---|---|
| F11-A | Diseño, catálogo `rewards-1`, política `rwd-1` y selección (dominio puro), esquemas y rutas | ✅ |
| F11-B | `0011_rewards`, concesión en el recálculo, caducidad, revocación y enfriamiento, «Descubrir Cupidos», CLI | ✅ |
| F11-C | App: centro, detalle, historial, celebración, interruptor, «Descubrir», marcas en la tarjeta pública | ✅ |
| F11-D | Revisión independiente (9 hallazgos, ninguno alto), E2E emulado 38/38, documentación | ✅ |

**Criterios de aceptación**
- Recompensas solo por nivel e insignias verificados; concesión idempotente y única en PostgreSQL; revocadas nunca reconcedidas; temporales en UTC con caducidad sin abrir la app.
- Visibilidad solo en «Descubrir Cupidos», voluntaria, con rotación y topes, filtro en vivo de bloqueos, restricciones y eliminación; sin tocar compatibilidad, recomendaciones, preferencias ni el ranking.
- Sin economía, compras ni transferencias; sin fotos ni cifras en lo público; operaciones solo por CLI.
- `make check` verde; E2E emulado verde; demo intacta.
- **Validación:** batería W1–W14 del README (iPhone). **No empezar la Fase 12 antes.**

Aplazado: «Flechas»/moneda (ADR 0026 §7), panel de recompensas, benchmark de volumen (Fase 13).

## Fase 12 — Notificaciones y comunicaciones ✅ 🧪 (pendiente de validación)
Detalle: [phases/12](phases/12-notifications.md) · [ADR 0027](decisions/0027-notificaciones-y-comunicaciones.md) · [contrato](phases/contracts/12-contract.md).

| ID | Tarea | Estado |
|---|---|---|
| F12-A | Auditoría, catálogo `ntf-cat-1`, política `ntf-1`, textos, preferencias y dispositivos (dominio puro), esquemas y rutas | ✅ |
| F12-B | `0012_notifications`, fachadas, captura de los outbox, procesamiento, envío (Expo/simulado), recibos, mantenimiento, CLI | ✅ |
| F12-C | App: campana, centro, preferencias, permiso contextual, registro del dispositivo, navegación desde push | ✅ |
| F12-D | Revisión independiente (12 hallazgos, 1 alto corregido), E2E emulado 48/48, documentación | ✅ |
| F12-E | Push real en un teléfono (proyecto EAS, APNs/FCM, *development build*) | ⏳ requiere autorización del propietario |

**Criterios de aceptación**
- Solo hechos reales, sin duplicados (idempotencia en PostgreSQL), revalidados en vivo; nada revela decisiones privadas, bloqueos ni denuncias; recomendaciones sin nombres; nunca el texto de un mensaje en push.
- Centro persistente con no leídas, «Marcar todas», paginación y destinos seguros; preferencias sincronizadas, horario de silencio y pausa; «Seguridad y cuenta» siempre en el centro.
- Dispositivos ligados a la sesión, sin tokens en respuestas ni logs; push desactivado sin credenciales; ningún push real en pruebas.
- `make check` verde; E2E emulado verde; demo intacta.
- **Validación:** batería N1–N19 del README (iPhone); N20–N22 cuando se autoricen las credenciales de push. **No empezar la Fase 13 antes.**

Fuera de esta fase: «amigos» (citado en la propuesta inicial; no pedido en el encargo), correos de actividad, campañas y marketing.

## Fase 13 — Hardening, auditoría integral, rendimiento y preparación para beta cerrada 🛠 (implementada; pendiente de validación)
Detalle, matriz de preparación y plan de beta: [phases/13](phases/13-hardening-beta-readiness.md) · [ADR 0028](decisions/0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md).
- **Hecho:** auditoría A–D; B-01 (guarda contra la evasión de suspensiones, plazo **pendiente de validación jurídica**), B-02, B-03/B-04, B-05, B-07, B-08; timeouts de PostgreSQL, latidos de bucles en `/health/ready`, retención automática; app C-01…C-07, C-09, C-10; E2E corregidos, recorrido completo, guarda de BD de pruebas, job `e2e` en CI; prueba de carga medida (un proceso); guía de despliegue y simulacro de copia/restauración.
- **Criterio de salida:** validación del propietario (checklist de la fase 13) y revisión jurídica; los bloqueantes de la matriz (MFA admin, moderación operativa, textos legales, infraestructura, SMTP y copias automáticas) pasan a la Fase 14 o a contratación.
- **No hecho / fuera de alcance:** CAPTCHA, S3, MFA real, push real, `LISTEN/NOTIFY` (una sola instancia), varios workers, navegador E2E 8–12 sin ejecutar, C-08, C-11…C-14.

## R3 — Pestaña «Logros» ✅ 🧪 (pendiente de tu validación)

Encargo transversal de diseño ([phases/R3](phases/R3-ranking-rewards-redesign-proposal.md), [ADR 0031](decisions/0031-pestana-logros-y-catalogo-rewards-2.md)). Criterios cumplidos:
- cuatro bloques (nivel y meta, Tu camino, Insignias, Clasificación);
- el medallón es el protagonista;
- se ve qué falta y qué se gana;
- las insignias no saturan la pantalla;
- la clasificación es secundaria y voluntaria con las reglas actuales;
- «Descubrir» es una pestaña propia;
- hay una única celebración;
- las microanimaciones respetan «reducir movimiento»;
- `rewards-2` solo renombra.

Pendiente: tu validación (L1–L14). La **fase 2** («recomendaciones en juego» y resumen mensual) queda **aplazada** hasta tu autorización.

## S1 — Perfil simplificado y frases de Cupido ✅ 🧪 (pendiente de tu validación)

Encargo transversal fuera de la numeración de fases ([phases/S1](phases/S1-simplified-profile-and-quips.md)). Criterios: perfil con básicos, fotos, «Sobre ti» (bio, ocupación, ≤ 5 de 10 intereses) y preferencias; preguntas, estilo de vida y rasgos eliminados en todas las capas con migración segura; motor `aff-2`; frase de Cupido por pareja persistida, con respaldo local y proveedor LLM desactivado por defecto. Pendiente: tu validación, revisión jurídica antes de activar el proveedor y decidir el modelo.

## Fase 14 — Autenticación real, retirada del modo demo y preparación para usuarios reales 🛠 🧪 (pendiente de tu validación)
Encargo del propietario del 2026-12-30, que adelanta este trabajo a la antigua Fase 14 ([phases/14](phases/14-real-auth-and-demo-removal.md), [ADR 0032](decisions/0032-cuentas-de-prueba-controladas-y-retirada-de-la-demo.md)).
- **Criterios:** la app arranca siempre en el acceso real y no queda modo demo ni dependencia de fixtures fuera de las pruebas; registro, verificación, acceso, recuperación, cambio de contraseña y sesiones reales; Google en la app y Apple en iOS listos para activarse con credenciales; cuentas `*full@example.com` controladas (solo CLI, sin correos, cohorte aislada, nunca en producción); correo real por SMTP con TLS, plantillas de marca, reintentos sin duplicados; staging/producción no arrancan sin la configuración obligatoria; 17 pruebas obligatorias automatizadas.
- **Pendiente externo:** proveedor SMTP y dominio con SPF/DKIM/DMARC, credenciales de Google y Apple por entorno, *development build* (EAS) para Google en el móvil ([AUTH_PROVIDERS](AUTH_PROVIDERS.md)).
- **Bloque 14B** (2026-12-31, [ADR 0033](decisions/0033-telefono-y-vinculacion-de-metodos.md)) 🛠 🧪: teléfono + código SMS para alta e inicio y vinculación de métodos (correo, teléfono, Apple, Google) sin fusiones ni quedarse sin método. **Pendiente externo:** contratar un proveedor SMS (de pago, requiere autorización).

## Fase 15 — Preparación para producción: confianza, edad, privacidad y eliminación de cuentas 🛠 🧪 (pendiente de tu validación)
Encargo del propietario del 2026-12-31 ([phases/15](phases/15-production-readiness.md), ADR [0034](decisions/0034-mfa-administrativa-totp.md), [0035](decisions/0035-moderacion-mod-2-justificacion-y-escaner.md), [0036](decisions/0036-privacidad-exportacion-contactos-y-eliminacion-web.md)).
- **Criterios:** denuncias de extremo a extremo con categorías graves restringidas; bloqueos aplicados en el servidor en todas las superficies; moderación operable con MFA, justificación y auditoría; procedimientos de incidentes graves; edad mínima validada en servidor, inmutable y con bloqueo tras intento de menor; estudio de verificación de edad; inventario de datos, conservación, proveedores, EIPD preliminar; consentimientos con historial; exportación de datos; eliminación desde la app y desde la web cubriendo datos y ficheros; matriz contrastada de Apple y Google.
- **Pendiente externo y bloqueantes para publicar:** [RELEASE_CHECKLIST](RELEASE_CHECKLIST.md) (revisión jurídica, datos del responsable, contactos, dominio, SMTP/SMS, almacenamiento, equipo de moderación, cuentas de desarrollador).

## Fase 16 — Beta privada y publicación ⏳ (antes «Fase 15»; no empezada)
Revisión legal, políticas, fichas de tienda, EAS Build, TestFlight / pruebas internas de Google Play, checklist de seguridad y privacidad verificada.
