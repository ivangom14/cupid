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
| 2 | [Perfiles, roles y preferencias](02-profiles-and-preferences.md) | ✅ 🧪 ☁️ · 👤 pendiente (batería P1–P20) | `6dc5f31` (+ registro del hash) |
| 2E | [Refinamiento de la experiencia y cierre de la Fase 2](02E-ux-refinement.md) | ✅ 🧪 (Chromium emulado) · 👤 pendiente (batería 2E del README) · subida para pruebas (base `eac792f`) | — |
| 3–13 | Ver [ROADMAP](../ROADMAP.md) | ⏳ | — |

## Contratos de trabajo

Especificaciones para orquestador y subagentes, conservadas como histórico: [01B](contracts/01B-contract.md) · [01C](contracts/01C-contract.md) · [02](contracts/02-contract.md) · [02E](contracts/02E-contract.md).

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
