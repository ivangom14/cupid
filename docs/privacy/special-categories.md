# Categorías especiales (art. 9 RGPD) en cupii

> Análisis técnico para una persona especialista / DPD. **No decide la base jurídica.**

## 1. Qué puede revelar orientación o vida sexual

| Elemento | Qué revela | Dónde está |
|---|---|---|
| Género + géneros buscados (o `anyGender`) | Orientación sexual de forma directa | `profiles`, `search_preferences`, `matchmaking_candidates` |
| «Busco pareja» activo | Que la persona busca pareja | `profiles.is_seeking` |
| **Parejas que se muestran a un Cupido** | El motor solo forma parejas compatibles en ambos sentidos: quien ve a dos personas juntas puede **inferir** que cada una acepta el género aparente de la otra | Pantalla de Cupido |
| «Para ti» y recomendaciones | Ver a alguien como propuesta implica que ambas preferencias coinciden | Ambas personas |
| Matches y chat | Relación concreta y contenido (puede incluir vida sexual, salud, religión…) | `connections`, `chat` |
| Votos de Cupido | Opinión de un tercero sobre la compatibilidad de dos personas | `evaluations` |
| Bio, profesión, intereses, fotos | Texto e imágenes libres que pueden revelar cualquier categoría especial | Perfil |
| Denuncias y evidencias | Pueden contener datos de cualquier categoría | `moderation` |

**Inferencia clave:** el rol Cupido está activo por defecto (`profiles.is_cupid` = verdadero), así que **cualquier persona usuaria** puede llegar a ver parejas y deducir la orientación de personas reales, a veces conocidas suyas. No hay exclusión por contactos ni por zona (no se localizó ningún mecanismo para evitar que alguien vea a conocidos).

## 2. Uso y destinatarios

| Uso | ¿Usa datos especiales? |
|---|---|
| Motor de emparejamiento (`matchmaking`) | Sí: género, géneros aceptados, edad, distancia, intereses (afinidad interna, nunca porcentajes). Sin fotos ni nombres |
| Mostrado a otras personas | El perfil público (`PublicProfile`) **no incluye género ni preferencias**: nombre, edad, ciudad, profesión, bio, intereses, fotos. La compatibilidad se infiere (§1) |
| Ranking, reputación, recompensas | No usan género ni preferencias; sin rankings por género/edad/ciudad |
| Estadísticas internas | No se han localizado desgloses por género u orientación (**verificar** antes de publicar) |
| IA (frases) | **Desactivada por defecto.** Si se activa: nombre de pila, bio (con contactos ocultados), profesión e intereses de las dos personas. **Nunca** género, preferencias, edad, ciudad, fotos ni ids. La bio puede contener datos sensibles y el hecho de formar pareja puede sugerir la orientación a quien tenga contexto. El prompt prohíbe deducir el género del nombre |
| Push | Textos genéricos; «detallado» añade solo el nombre de pila en mensajes y conexiones |
| Moderación | La instantánea de evidencia copia nombre, bio y profesión, **no** género, fecha de nacimiento, ubicación ni preferencias |
| Logs y auditoría | Sin contenido ni datos personales por diseño |

## 3. Consentimiento actual
`sensitive_profile_data`, versionado (`2026-12-dev`, **texto provisional**), comprobado en el servidor bajo bloqueo de fila. Retirarlo borra género y preferencias, saca a la persona del motor, cierra recomendaciones abiertas y **termina sus matches**. Los registros de consentimiento se conservan.

## 4. Tras suspensión o eliminación

| Situación | Qué queda |
|---|---|
| Suspensión | Los datos se conservan; la persona deja de ser visible/contactable; puede eliminar la cuenta |
| Eliminación | Se borran perfil, preferencias, fotos, índice del motor, parejas, mensajes. Quedan: matches y oportunidades convertidas como hecho histórico (id anonimizado), votos anonimizados, denuncias/casos/medidas, evidencias hasta su plazo, guardas antievasión (si había suspensión), consentimientos, eventos de seguridad, auditoría |
| Copias de seguridad | Contienen los datos hasta que se borren manualmente (sin caducidad) |

## 5. Preguntas abiertas para el DPD / asesoría
1. ¿Es el consentimiento explícito la base adecuada para el art. 9, y está «libremente dado» si sin él no hay «Busco pareja»?
2. ¿La **inferencia** de orientación por Cupidos es una comunicación de datos especiales que exija consentimiento específico e informado («otras personas pueden deducir a quién buscas»)? ¿Debe poder excluirse a la persona de ser evaluada por Cupidos sin dejar el servicio, o limitar quién puede serlo?
3. ¿Los datos especiales en texto libre, fotos y mensajes necesitan una base propia?
4. ¿Los matches conservados tras la eliminación siguen siendo datos especiales y deben anonimizarse o borrarse?
5. ¿Debe desactivarse el rol Cupido por defecto?
6. ¿Qué consentimiento e información hacen falta antes de activar la IA (afecta a dos personas que no ejecutan la acción)? Hoy **no existe** consentimiento específico para IA.
7. ¿Qué medidas adicionales (cifrado en reposo de preferencias y mensajes, controles de acceso del operador de BD)?
