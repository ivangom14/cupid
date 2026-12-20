# ADR 0023 — Publicación de fotos y moderación de fotos y perfiles

- Estado: aceptada (Fase 8A, 2026-12-19)
- Relacionadas: [0012](0012-recorte-como-metadatos-y-parche-de-react-native-web.md), [0014](0014-almacenamiento-de-fotos.md), [0022](0022-moderacion-denuncias-medidas-y-administracion.md)

## Contexto

Desde la Fase 4 una foto `ready` (validada, reencodada a WebP sin metadatos) es visible para terceros autorizados. Existía `moderation_status ∈ {not_reviewed, approved, rejected}` sin uso. La Fase 8 distingue validación técnica, procesado, moderación de contenido y disponibilidad pública.

## Alternativas

| | A: previa manual | B: posterior | C: híbrida |
|---|---|---|---|
| Seguridad | Máxima | Depende de denuncias | Alta si la cola se atiende |
| Carga operativa | Toda foto pasa por una persona | Solo denuncias | Toda foto se revisa, pero sin bloquear |
| Experiencia | Espera hasta aprobar; perfil incompleto | Inmediata | Inmediata (beta cerrada) o con espera (modo previo) |
| Tiempo de publicación | Horas o días | Segundos | Configurable |
| Escalabilidad / coste | Lineal con las fotos | Baja | Lineal, pero priorizable |
| Riesgo en beta | Bajo | Alto con desconocidos | Bajo con cuentas de prueba |

## Decisión

**Híbrida (C), configurable con `PHOTO_PUBLICATION_POLICY`:**

- `post_review` (por defecto en `development`): las fotos técnicamente válidas son visibles para terceros autorizados con `not_reviewed` o `approved`; **todas** entran en la cola de revisión del panel (`ix_profile_photos_review_queue`) y pueden denunciarse.
- `pre_review`: solo `approved` es visible para terceros (y cuenta para la completitud y la elegibilidad de cara a los demás). **Obligatoria** en `staging` y `production` (la configuración se niega a arrancar con `post_review` allí).
- Mientras no haya controles operativos suficientes, la app sigue limitada a cuentas de prueba.

Estados de moderación: `not_reviewed`, `approved`, `rejected`, `restricted`, `removed`, `needs_review`. Nunca visibles para terceros: `rejected`, `restricted`, `removed`, `needs_review`. El propietario ve sus fotos con el estado y un aviso, y puede borrarlas o sustituirlas.

**Retirada de una foto** (`content_removal`): `moderation_status='removed'` (sin borrar el original, que queda retenido como evidencia mientras dure el caso). Efectos:
- deja de servirse por cualquier URL (asignación, conexión) porque cada petición comprueba la visibilidad en BD;
- la foto principal para terceros pasa a ser la siguiente visible por posición; no se reordenan los datos del usuario y se le pide que elija;
- recuento de fotos visibles, completitud y elegibilidad se recalculan (publicación en `core.account_changes`, que revalida parejas y oportunidades);
- un recorte (`crop`) se conserva con el original; no hay miniaturas propias que limpiar (variantes derivadas del mismo original).

**Moderación de perfiles**: campos `first_name` (nombre público), `bio`, `occupation` (profesión) y respuestas a preguntas (`answers`). `content_removal` de un campo lo vacía en el perfil (la evidencia conserva el texto denunciado), crea un aviso (`profile_moderation_notices`) que el propietario ve hasta que lo reescribe, y recalcula completitud y elegibilidad. Un `restrict_publish` impide cambiar textos públicos y fotos.

**Validaciones automáticas fiables**: los textos públicos rechazan enlaces (URL, dominios con esquema o `www.`) y direcciones de correo (`422 profile_text_not_allowed`), porque son vía habitual de spam, estafas y datos de contacto prematuros. No hay listas de palabras prohibidas (usos legítimos) y ningún filtro automático suspende cuentas: como mucho genera una señal para revisión humana.

**Fuera de alcance**: reconocimiento facial, biometría, inferencia de edad u otras características a partir de fotos, servicios externos de moderación.

## Adenda tras la revisión de seguridad (2026-12-20, hallazgos D-03 y D-04)

- **La cola de revisión no permite navegar libremente por las fotos.** `GET /admin/photos/{id}/image` solo sirve fotos pendientes (`not_reviewed` o `needs_review`) de otras personas. Cualquier otra foto se ve únicamente como evidencia de un caso, con permiso y auditoría.
- **Una decisión de una medida no se deshace desde la cola.** `POST /admin/photos/{id}/review` solo decide fotos pendientes, o degrada una ya aprobada. Una foto `rejected`, `restricted` o `removed` no vuelve a `approved` por esa vía: hace falta revocar la medida o que prospere una apelación.
