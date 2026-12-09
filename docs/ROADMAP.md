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
| 3 | Identidad, autenticación y seguridad de acceso | 🧪 |
| 4 | Persistencia e integración de perfiles con el backend | ⏳ |
| 5 | Generación de parejas candidatas | ⏳ |
| 6 | Evaluaciones comunitarias (modalidad A real) | ⏳ |
| 7 | Recomendaciones y aceptación mutua | ⏳ |
| 8 | Matches y chat | ⏳ |
| 9 | Gamificación y reputación | ⏳ |
| 10 | Rankings y recompensas de visibilidad | ⏳ |
| 11 | Notificaciones y funcionalidades sociales | ⏳ |
| 12 | Moderación avanzada, robustez y pruebas de carga | ⏳ |
| 13 | Preparación de beta privada y publicación | ⏳ |

Ajuste respecto a la propuesta inicial: **bloqueo y denuncia** básicos se adelantan a la Fase 8 (antes de habilitar el chat) y la **verificación de edad declarada** a la Fase 3, para no depender de la Fase 12 en medidas imprescindibles.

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

## Fase 4 — Persistencia e integración de perfiles ⏳
Además (heredado de la Fase 3): rutas `/me/*` reales con `require_ready_account` (sustituyen al sandbox), migración de los datos locales por ámbito a la API, consentimiento `sensitive_profile_data` exigido para activar «Busco pareja», borrado en cascada de perfil/fotos/preferencias al eliminar la cuenta, límites de frecuencia en PostgreSQL si hay varias réplicas.
Implementar el puerto `ProfileStore` del módulo `profiles` con SQLAlchemy y migraciones según ARCHITECTURE §8 (restricciones e índices), roles en el servidor (`PUT /me/roles`) y `SessionProvider` delegando en el repositorio; repositorio `api` de `me` que traduce `saveProfile` a los endpoints por sección; repositorios `api` en la app (sustituyen `mock` sin tocar pantallas); subida de fotos a almacenamiento S3 compatible local (MinIO en Compose) con validación de tipo/tamaño, eliminación de EXIF y redimensionado; exportación de datos (RGPD).
**Dependencias:** Fase 3.

## Fase 5 — Generación de parejas candidatas ⏳
PostGIS (ubicación aproximada), consultas de elegibilidad acotadas e indexadas, procesamiento incremental, reevaluación por cambios, par canónico único. Pruebas de concurrencia y de exclusión (bloqueos, preferencias, roles).

## Fase 6 — Evaluaciones comunitarias ⏳
Asignación equilibrada a Cupidos, envío idempotente de evaluaciones, `UNIQUE(pair, cupid)`, conflictos de interés, primeras señales antiabuso (tiempos mínimos, rate limiting).

## Fase 7 — Recomendaciones y aceptación mutua ⏳
Agregación de votos, umbrales configurables, equilibrio y exposición mínima, aceptación individual, creación de match única y transaccional.

## Fase 8 — Matches y chat ⏳
WebSockets, mensajes persistentes, chat solo tras aceptación mutua, **bloqueo y denuncia**, consulta de recomendaciones con más respaldo.

## Fase 9 — Gamificación y reputación ⏳
XP, niveles, insignias, reputación centrada en calidad, mecanismos antiabuso.

**Evolución prevista de «Mi actividad como Cupido»** (se diseña en esta fase; nada implementado aún):
- **Niveles e insignias** que premien la **calidad** de las recomendaciones, no el volumen. Ejemplo: parejas propuestas que acaban en conversación recíproca o con valoración positiva de ambas personas.
- **Ranking opcional** solo de la aportación como Cupido (calidad y constancia), entre quienes lo activen. Nunca rankings de atractivo ni de popularidad de perfiles.
- **Recompensas** simbólicas o funcionales (insignias, acceso anticipado) ligadas a la calidad. Nada que incentive evaluar rápido o en masa.
- **Privacidad:**
  - nunca se muestran rechazos individuales ni quién votó «No encajan»;
  - solo se ven cifras agregadas y propias;
  - no se usa el contenido de los chats;
  - la participación en rankings es voluntaria y revocable.
- **Requisitos técnicos:**
  - métricas en servidor, con ADR previo, idempotencia y antiabuso (PRODUCT §5);
  - hasta entonces, las cifras son locales («En este dispositivo») o de demo.

## Fase 10 — Rankings y recompensas de visibilidad ⏳
Rankings semanal/mensual/histórico/local/amigos, Flechas, recompensas con límites. Redis solo si las mediciones lo justifican.

## Fase 11 — Notificaciones y funcionalidades sociales ⏳
Push (Expo Notifications / APNs / FCM), preferencias de notificación, amigos.

## Fase 12 — Moderación avanzada, robustez y pruebas de carga ⏳
Panel de moderación, pruebas de carga con usuarios sintéticos (RPS, concurrencia, p50/p95/p99, CPU, memoria, PostgreSQL, matchmaking, chat), observabilidad completa, backups y restauración probados.

## Fase 13 — Beta privada y publicación ⏳
Revisión legal, políticas, fichas de tienda, EAS Build, TestFlight / pruebas internas de Google Play, checklist de seguridad y privacidad verificada.
