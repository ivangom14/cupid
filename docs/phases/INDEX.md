# Histórico de fases de cupii

Un documento por fase con el resumen técnico (qué se hizo, dónde, cómo se probó y qué queda). Es la memoria del proyecto entre sesiones: **tras `/clear`, lee README → CLAUDE.md → esta tabla → solo el documento de la fase activa** (y los anteriores únicamente si la tarea los toca).

## Leyenda de estado

Los estados son acumulativos; cada documento indica cuáles se cumplen y con qué evidencia.

| Estado | Significado |
|---|---|
| ⏳ Pendiente | No iniciada. |
| 🛠 En desarrollo | Trabajo en curso en el árbol de trabajo. |
| ✅ Implementada | El alcance aprobado está implementado. |
| 🧪 Probada automáticamente | Lint, tipos y pruebas ejecutados con resultado real registrado (indicar si es emulación). |
| 👤 Validada por el propietario | El propietario la ha probado y aprobado (dispositivo o navegador indicado). |
| ☁️ Guardada en remoto | Commit subido a GitHub (hash verificado) y resultado de la CI. |

## Fases

| Fase | Documento | Estado | Commits |
|---|---|---|---|
| 1 | [Fundamentos técnicos y primera interfaz](01-foundation.md) | ✅ 🧪 👤 ☁️ | `8d0d2c2` |
| 1B | [Rediseño UX/UI e interacciones locales](01B-design-and-ux.md) | ✅ 🧪 👤 ☁️ | `150c9a5` |
| 1C | [Refinamiento visual, perfiles sintéticos y fotos](01C-realistic-demo.md) | ✅ 🧪 ☁️ · aceptada como base (👤 batería C1–C18 sin resultado registrado) | `be0f1a0`, `83200a5` |
| 2 | [Perfiles, roles y preferencias](02-profiles-and-preferences.md) | ✅ 🧪 👤 ☁️ (validada al autorizar la Fase 3, 2026-12-09) | `6dc5f31` (+ registro del hash) |
| 2E | [Refinamiento de la experiencia y cierre de la Fase 2](02E-ux-refinement.md) | ✅ 🧪 👤 ☁️ (validada al autorizar la Fase 3) | `fb49451` |
| 3 | [Identidad, autenticación y seguridad de acceso](03-identity-and-authentication.md) | ✅ 🧪 👤 ☁️ (aceptada de forma general por el propietario al autorizar la Fase 4, 2026-12-10; sin registro individual de A1–A27) | `01845cf` (+ `458b7d7`, `7542fb6`) |
| 4 | [Persistencia de perfiles, fotos e integración](04-profile-persistence-and-storage.md) | ✅ 🧪 ☁️ (validada de forma suficiente al autorizar la Fase 5, 2026-12-11) | `3e98ecc`, `8b4d865` |
| 5 | [Motor de emparejamiento y parejas candidatas](05-matchmaking-engine.md) | ✅ 🧪 ☁️ (validada «suficientemente» al autorizar la Fase 6, 2026-12-12; sin registro individual de Q1–Q21) | `2c9f91e` |
| 6 | [Evaluaciones comunitarias, votaciones y respaldo de parejas](06-community-evaluations.md) | ✅ 🧪 ☁️ (Chromium emulado; pendiente de tu validación: batería V1–V21) | `53ae7ad` (+ ajuste «sin parejas») |
| 7 | [Recomendaciones comunitarias, aceptación mutua y matches reales](07-recommendations-and-matches.md) | ✅ 🧪 ☁️ (validada «suficientemente» al autorizar la Fase 8, 2026-12-19; sin registro individual de R1–R20) | `1517ca0`, `150551d` (CI ✅) |
| 8 | [Seguridad, bloqueo, denuncias y moderación](08-trust-safety-and-moderation.md) | ✅ 🧪 ☁️ (validada «suficientemente» al autorizar la Fase 9, 2026-12-20; sin registro individual de S1–S24) | `69677b5`, `e64b63c` (CI 50 min) |
| 9 | [Chat privado entre matches](09-private-chat.md) | ✅ 🧪 (API real + WebSocket real + Chromium emulado; dada por validada al encargar la Fase 10, 2026-12-23, sin registro individual de M1–M17) | «Fase 9: chat privado…» (ver `git log`) |
| 10 | [Reputación, niveles, insignias y ranking de Cupidos](10-ranking-levels-badges.md) | ✅ 🧪 (API real + Chromium emulado; pendiente de tu validación: batería G1–G16; no aceptada) | `1495890` |
| 11 | [Recompensas y ventajas de visibilidad](11-rewards-and-visibility.md) | ✅ 🧪 (API real + Chromium emulado; pendiente de tu validación: batería W1–W14; no aceptada) | `45a5bf4` |
| 12 | [Notificaciones y comunicaciones](12-notifications.md) | ✅ 🧪 (API real + Chromium emulado; push real sin probar; pendiente de tu validación: batería N1–N22; no aceptada) | `c6ee04a` |
| 13 | [Hardening, auditoría integral y preparación para beta cerrada](13-hardening-beta-readiness.md) | 🛠 🧪 (implementada; pendiente de tu validación y de revisión jurídica de B-01; no aceptada) | `722ae95` |
| R1 | [Propuesta de rediseño UX/UI (prototipo independiente)](R1-redesign-proposal.md) | ✅ 🧪 (Chromium emulado; elegida **Verbena + Lavanda**; no toca la app) | ver git log |
| R2 | [Implementación de Verbena (bloques 1–3)](R2-verbena-implementation.md) | 🛠 🧪 (Jest + Chromium emulado; pendiente de tu validación) | ver git log |
| R3 | [Rediseño de «Logros» (antes «Ranking»): insignias, recompensas y clasificación](R3-ranking-rewards-redesign-proposal.md) | ✅ 🧪 (A · «Tu camino» aprobada e implementada; Chromium emulado a 320/375/390/400; pendiente de tu validación; fase 2 aplazada) | — (árbol de trabajo) |
| S1 | [Perfil simplificado y frases de Cupido (LLM)](S1-simplified-profile-and-quips.md) | ✅ 🧪 (API + Jest; vista emulada; sin commit; pendiente de tu validación; proveedor LLM desactivado) | — (árbol de trabajo) |
| 14 | [Autenticación real, retirada del modo demo y preparación para usuarios reales](14-real-auth-and-demo-removal.md) | 🛠 🧪 (implementada; pendiente de tu validación: batería T1–T16; bloque **14B** teléfono y vinculación de métodos sin commit, batería T17–T28) | `8132a54` (+14B sin commit) |
| 15 | [Preparación para producción: confianza, edad, privacidad y eliminación de cuentas](15-production-readiness.md) | 🛠 🧪 (API real + Jest + Chromium emulado; pendiente de tu validación y de revisión jurídica; **no apta para publicar**: bloqueantes en [RELEASE_CHECKLIST](../RELEASE_CHECKLIST.md)) | sin commit |
| 15 | Ver [ROADMAP](../ROADMAP.md) (beta privada y publicación) | ⏳ | — |

## Contratos de trabajo

Especificaciones para orquestador y subagentes, conservadas como histórico: [01B](contracts/01B-contract.md) · [01C](contracts/01C-contract.md) · [02](contracts/02-contract.md) · [02E](contracts/02E-contract.md) · [03](contracts/03-contract.md) (+ informes [A](contracts/03-report-A.md), [B](contracts/03-report-B.md), [C](contracts/03-report-C.md), [D](contracts/03-report-D.md), [E](contracts/03-report-E.md)) · [04](contracts/04-contract.md) (+ informes [A](contracts/04-report-A.md), [B](contracts/04-report-B.md), [C](contracts/04-report-C.md), [D](contracts/04-report-D.md)) · [05](contracts/05-contract.md) (+ informes [A](contracts/05-report-A.md), [B](contracts/05-report-B.md), [C](contracts/05-report-C.md), [D1](contracts/05-report-D1.md), [D2](contracts/05-report-D2.md), [D3](contracts/05-report-D3.md)) · [06](contracts/06-contract.md) (+ informes [A](contracts/06-report-A.md), [B](contracts/06-report-B.md), [C](contracts/06-report-C.md), [D1](contracts/06-report-D1-security.md), [D2](contracts/06-report-D2.md)) · [07](contracts/07-contract.md) (+ informes [A](contracts/07-report-A.md), [B](contracts/07-report-B.md), [C](contracts/07-report-C.md), [D](contracts/07-report-D.md)) · [08](contracts/08-contract.md) (+ informes [A](contracts/08-report-A.md), [B](contracts/08-report-B.md), [C1](contracts/08-report-C1.md), [C2](contracts/08-report-C2.md), [D2](contracts/08-report-D2.md); investigación D1 en [trust-safety/](../trust-safety/) y [RELEASE_CHECKLIST](../RELEASE_CHECKLIST.md)) · [09](contracts/09-contract.md) (+ informes [A](contracts/09-report-A.md), [B](contracts/09-report-B.md), [C](contracts/09-report-C.md), [D](contracts/09-report-D.md)) · [10](contracts/10-contract.md) (+ informes [A](contracts/10-report-A.md), [B](contracts/10-report-B.md), [C](contracts/10-report-C.md)) · [S1](contracts/S1-contract.md) · [15](contracts/15-contract.md) · [11](contracts/11-contract.md) (+ informes [A](contracts/11-report-A.md), [B](contracts/11-report-B.md), [C](contracts/11-report-C.md)).

## Plantilla de un documento de fase

```
# Fase N — Nombre
Estado · Fechas · Commits
## Objetivo · ## Alcance (y fuera de alcance) · ## Dependencias
## Funcionalidades implementadas · ## Módulos y archivos relevantes
## Decisiones técnicas (enlaza ADR) · ## Cambios en contratos de API · ## Cambios en el modelo de datos
## Dependencias nuevas · ## Pruebas ejecutadas y resultados reales · ## Instrucciones de validación
## Limitaciones · ## Deuda técnica · ## Tareas pendientes · ## Impacto sobre fases posteriores
```
