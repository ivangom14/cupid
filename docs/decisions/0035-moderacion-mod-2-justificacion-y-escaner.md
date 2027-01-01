# ADR 0035: Moderación `mod-2`: categorías graves, justificación interna, objetivos de tiempo y puerto de escaneo

- Estado: aceptada (Fase 15, 2026-12-31), **pendiente de validación del propietario**; los objetivos de tiempo son **provisionales** (decisión empresarial).
- Relacionadas: [0022](0022-moderacion-denuncias-medidas-y-administracion.md), [0023](0023-publicacion-y-moderacion-de-fotos-y-perfiles.md). Procedimientos: [procedures.md](../trust-safety/procedures.md).

## Contexto
La auditoría de la Fase 15 encontró que la suplantación, la extorsión, el contenido íntimo no consentido y la explotación sexual infantil llegaban en categorías genéricas (`fake_profile`, `sexual_content`) sin prioridad crítica ni acceso restringido; que una medida podía aplicarse sin justificación interna; que la cola no mostraba antigüedad ni retrasos; y que no existía ningún punto de integración para detección automática.

## Decisión
1. **Catálogo `mod-2`** (`moderation/domain/categories.py`, migración `0019`): `impersonation` (P1), `extortion` (P0), `non_consensual_intimate` (P0, restringido) y `child_sexual_exploitation` (P0, restringido: solo supervisores). La medida preventiva (`restrict_contact` ≤ 72 h) vale para todos los P0. **Nada sanciona ni oculta automáticamente** (denuncia ≠ infracción). Añadir categorías = nueva versión del catálogo + migración del `CHECK`.
2. **Justificación interna obligatoria** (10–1000 caracteres) al aplicar una medida (`moderation_actions.justification`) y al resolver un caso (`moderation_cases.resolution_justification`). Solo la ven moderadores; nunca se copia a la auditoría (solo «justificación aportada»), nunca al usuario ni a los logs.
3. **Objetivos de primera revisión `sla-1`** (provisionales): P0 4 h, P1 24 h, P2 72 h, P3 7 días. Se calculan al leer (`ageHours`, `dueAt`, `overdue`); no son compromisos frente a usuarios ni plazos legales.
4. **Puerto `ContentScanner`** (`core/content_scan`): `disabled` por defecto, `fake` solo en pruebas; sin proveedor real (requiere autorización, contrato de encargo y EIPD; nunca se envían fotos ni mensajes fuera). Una foto marcada pasa a `needs_review` (invisible para terceros con cualquier política) y entra en la cola de revisión. `scan_text` existe pero **no** se aplica: escanear el chat afecta a la confidencialidad de las comunicaciones y necesita decisión y análisis jurídico.

## Consecuencias
- Los casos más graves quedan en la cabeza de la cola y fuera de la vista de moderadores sin rol de supervisor.
- La detección de CSAM por *hash* (p. ej. servicios de coincidencia de huellas) exige un acuerdo con un proveedor u organismo y asesoramiento jurídico: **pendiente**.
