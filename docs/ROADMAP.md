# Roadmap de cupii

> Regla: **no se avanza de fase sin validación explícita del propietario**. Cada fase termina con una app ejecutable.
> Estado: ✅ completada · 🧪 implementada, pendiente de validación · ⏳ pendiente.
> IDs de tarea: `F<fase>-<área>-<n>` (áreas: MOB móvil, API backend, INF infra, QA calidad, DOC documentación, SEC seguridad).

| Fase | Nombre | Estado |
|---|---|---|
| 1 | Fundamentos técnicos y primera interfaz | ✅ (validada por el propietario) |
| 1B | Rediseño UX/UI e interacciones locales | 🧪 |
| 2 | Perfiles, roles y preferencias (UI + dominio, aún local) | ⏳ |
| 3 | Autenticación y seguridad de usuarios | ⏳ |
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

## Fase 1 — Fundamentos técnicos y primera interfaz ✅

**Objetivo:** base técnica sólida y primera experiencia visual interactiva con datos sintéticos.
**Dependencias:** ninguna.

| ID | Tarea | Estado |
|---|---|---|
| F1-DOC-1 | CLAUDE.md, README, PRODUCT, ARCHITECTURE, ROADMAP, CHANGELOG, ADRs | 🧪 |
| F1-INF-1 | Monorepo, `.gitignore`, `.editorconfig`, `Makefile` | 🧪 |
| F1-INF-2 | Docker Compose: PostgreSQL/PostGIS + API; BD de pruebas | 🧪 |
| F1-API-1 | FastAPI mínimo: configuración por entornos, factory, logs JSON, request id, errores RFC 9457 | 🧪 |
| F1-API-2 | API `/api/v1`, health/liveness/readiness, OpenAPI | 🧪 |
| F1-API-3 | SQLAlchemy async + Alembic con migración base | 🧪 |
| F1-MOB-1 | Expo + TS estricto + Expo Router + web de desarrollo | 🧪 |
| F1-MOB-2 | Sistema de diseño y componentes base | 🧪 |
| F1-MOB-3 | Capa de datos intercambiable (repositorios + mock) | 🧪 |
| F1-MOB-4 | Pantallas: Bienvenida, Cupido, Recomendaciones, Perfil; navegación por roles | 🧪 |
| F1-QA-1 | Pruebas unitarias/integración (API con PostgreSQL real; móvil con Jest + RNTL) | 🧪 |
| F1-QA-2 | CI GitHub Actions (lint, tipos, pruebas, build web) | 🧪 |
| F1-QA-3 | Revisión de arquitectura y seguridad | 🧪 |

**Criterios de aceptación**
- `make setup` + `make db-up` + `make api-dev` dejan la API respondiendo en `/api/v1/health` y `/api/v1/health/ready`.
- `make mobile-web` muestra la app en el navegador sin backend activo.
- La navegación inferior refleja los roles; cambiar de modo en Perfil la actualiza al instante.
- Evaluar una pareja incrementa el contador y avanza; aceptar/descartar recomendaciones cambia su estado localmente.
- Todos los datos simulados están etiquetados como tales; no se simula ni match ni chat.
- `make check` en verde y CI configurada.

**Pruebas manuales:** ver «Batería de pruebas manuales» en el README. **Resultados reales y validaciones pendientes:** [QUALITY.md](QUALITY.md).
**Entregables:** código, documentación, pruebas y CI (rama `claude/cupii-fase-1-dev-n21oq8`, commit `8d0d2c2`, CI en verde). Validada por el propietario desde el navegador del móvil.

---

## Fase 1B — Rediseño UX/UI e interacciones locales 🧪

**Objetivo:** que la app parezca un producto social moderno y que evaluar parejas sea rápido y divertido.
**Alcance:** solo interfaz e interacciones locales; sin cambios en el backend.
**Dependencias:** Fase 1.

| ID | Tarea | Estado |
|---|---|---|
| F1B-DOC-1 | Referencias de mercado, identidad y [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md); contrato de componentes; ADR 0006 | 🧪 |
| F1B-MOB-1 | Tokens, tipografías, logo y componentes reutilizables | 🧪 |
| F1B-MOB-2 | Bienvenida con 3 modos y tutorial de swipe que se puede saltar | 🧪 |
| F1B-MOB-3 | Swipe de Cupido (gesto, botones, teclado, ratón), «¡Flechazo!», deshacer, chispas y motivos | 🧪 |
| F1B-MOB-4 | Perfil ampliado (hoja de detalle) y retratos ilustrados; fixtures coherentes | 🧪 |
| F1B-MOB-5 | Para ti: tarjeta grande, apoyo comunitario explicado, barra de acciones fija, Revisadas | 🧪 |
| F1B-MOB-6 | Perfil social, modos independientes y «Mi impacto» (real local frente a ejemplo) | 🧪 |
| F1B-MOB-7 | Barra inferior con zonas seguras, nombres cortos, por rol; corrección `100dvh` en Safari | 🧪 |
| F1B-QA-1 | Pruebas adaptadas y nuevas (99/99) y Playwright en 8 resoluciones (emuladas) | 🧪 |

**Criterios de aceptación**
- **Swipe:**
  - las acciones dan el mismo resultado con gesto, botones o teclado;
  - si no se llega al umbral, la tarjeta vuelve a su sitio;
  - deshacer restaura la tarjeta, el contador y los motivos;
  - las pulsaciones rápidas nunca duplican una evaluación.
- **«¡Flechazo!» y «Me interesa»** nunca se presentan como match. El apoyo comunitario nunca aparece como probabilidad.
- **Pantallas de 320 a 430 px y escritorio:**
  - sin scroll horizontal;
  - acciones principales visibles sin hacer scroll;
  - barra inferior completa en Safari de iOS.
- **Roles:** sin pestañas vacías; los modos persisten tras recargar.
- **Datos simulados:** etiquetados de forma discreta; las guardas de producción siguen activas.
- **Pruebas en dispositivo:** el propietario prueba en su móvil (batería B1–B16 del README).

**Resultados reales:** [QUALITY.md](QUALITY.md). Subida a `claude/cupii-fase-1-dev-n21oq8`. Pendiente: validación del propietario en dispositivo físico (Safari de iPhone, Expo Go).

---

## Fase 2 — Perfiles, roles y preferencias ⏳

**Objetivo:** modelo de dominio de perfil y preferencias, edición en la app (aún con almacenamiento local), contratos de API definidos.
- F2-MOB-1 Flujo de creación de perfil (datos básicos, intereses, estilo de vida, objetivos, bio) con validación.
- F2-MOB-2 Preferencias (edad, distancia, orientación/géneros buscados, tipo de relación) separadas de datos públicos.
- F2-MOB-3 Activar/desactivar roles de forma independiente (con reglas: solo-Cupido no aparece como candidato).
- F2-API-1 Esquemas Pydantic y OpenAPI de perfil/preferencias (contrato, sin persistencia todavía) + tipos TS generados o verificados por prueba de contrato.
- F2-SEC-1 Clasificación de datos (público / privado / sensible / interno) documentada.
**Criterios:** validaciones equivalentes en cliente y servidor (pruebas), datos sensibles marcados, UI con estados de error/carga.
**Dependencias:** Fase 1.

## Fase 3 — Autenticación y seguridad de usuarios ⏳
Registro/inicio de sesión con estándar consolidado (decisión ADR: proveedor OIDC gestionado vs. implementación con librería auditada; Sign in with Apple obligatorio si hay login social en iOS), tokens de acceso cortos + refresh rotatorio, `expo-secure-store`, declaración y verificación básica de edad (18+), rate limiting de endpoints de auth, eliminación de cuenta (requisito de tiendas), auditoría de eventos de seguridad.
**Dependencias:** Fase 2 (contratos).

## Fase 4 — Persistencia e integración de perfiles ⏳
Módulos `users`, `profiles`, `preferences` con migraciones, restricciones e índices; repositorios `api` en la app (sustituyen `mock` sin tocar pantallas); subida de fotos a almacenamiento S3 compatible local (MinIO en Compose) con validación de tipo/tamaño, eliminación de EXIF y redimensionado; exportación de datos (RGPD).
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

## Fase 10 — Rankings y recompensas de visibilidad ⏳
Rankings semanal/mensual/histórico/local/amigos, Flechas, recompensas con límites. Redis solo si las mediciones lo justifican.

## Fase 11 — Notificaciones y funcionalidades sociales ⏳
Push (Expo Notifications / APNs / FCM), preferencias de notificación, amigos.

## Fase 12 — Moderación avanzada, robustez y pruebas de carga ⏳
Panel de moderación, pruebas de carga con usuarios sintéticos (RPS, concurrencia, p50/p95/p99, CPU, memoria, PostgreSQL, matchmaking, chat), observabilidad completa, backups y restauración probados.

## Fase 13 — Beta privada y publicación ⏳
Revisión legal, políticas, fichas de tienda, EAS Build, TestFlight / pruebas internas de Google Play, checklist de seguridad y privacidad verificada.
