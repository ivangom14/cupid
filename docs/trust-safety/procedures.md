# Procedimientos de confianza y seguridad

> Borrador operativo (2026-12-31). Lo jurídico está marcado **PENDIENTE de asesoramiento jurídico**. Base: [ADR 0021](../decisions/0021-seguridad-transversal-y-bloqueos.md), [0022](../decisions/0022-moderacion-denuncias-medidas-y-administracion.md), [0035](../decisions/0035-moderacion-mod-2-justificacion-y-escaner.md) (catálogo `mod-2`), [operations.md](operations.md). cupii **no** es un servicio de emergencias: ante peligro inmediato, **112**.

## 1. Reglas comunes

- **Denuncia ≠ infracción.** Nada sanciona automáticamente. Revisar evidencia antes de medir.
- **Roles:** `moderator` (casos no restringidos, medidas limitadas); `supervisor` (restringidos, apelaciones, alto impacto, reaperturas, revocaciones); `admin` no ve casos. Conflicto de interés: nadie actúa sobre sus casos. Panel con MFA (Fase 15).
- **Medidas** (códigos reales): `no_violation`, `warning`, `correction_request`, `content_removal` (foto o campo de perfil), `restrict_publish|evaluate|discover|contact` (moderador ≤ 30 d; más o indefinida, supervisor), `suspension_temporary` (moderador ≤ 7 d), `suspension_indefinite` y `permanent_disable` (supervisor con inicio de sesión reciente, 15 min). **Preventiva:** solo `restrict_contact` ≤ 72 h, en casos P0. La justificación interna (10–1000 caracteres) es obligatoria al medir y al resolver (ADR 0035).
- **Evidencia:** la crea el sistema al denunciar: `profile_snapshot` (nombre, bio, profesión), `interaction_reference`, `message_snapshot` (**solo el mensaje denunciado**) y `photo_reference` con retención del original (sin copias). Se purga **180 días tras cerrar** el caso (provisional). No hacer capturas, descargas ni copias fuera del panel.
- **Aviso:** si la persona denunciada elimina la cuenta, se borran las conversaciones (queda solo lo ya denunciado). Los casos se conservan.
- **Comunicaciones:** al denunciante, acuse genérico sin resultado; al afectado, solo el motivo general del aviso y la vía de apelación. **Nunca** revelar quién denunció ni detalles que lo identifiquen. Motivación de decisiones (art. 17 DSA): **PENDIENTE jurídico** si el texto actual basta.
- **Escalado:** moderador → supervisor → propietario del servicio (**[PENDIENTE: persona y canal de guardia]**) → asesoría jurídica / autoridades.
- **Autoridades:** art. 18 DSA (delito que amenace la vida o la seguridad). Destinatario, formato, plazo y conservación: **PENDIENTE de asesoramiento jurídico**. No hay mecanismo de retención legal en el sistema.

## 2. Objetivos de primera revisión (`sla-1`, PROVISIONALES, decisión del propietario pendiente)
P0 4 h · P1 24 h · P2 72 h · P3 168 h. Son objetivos internos, no promesas a usuarios ni plazos legales. No hay guardia 24/7 definida: sin ella, P0 en 4 h **no está garantizado**.

## 3. Matriz por situación

Severidad: **Crítica / Alta / Media**. Categorías reales entre paréntesis (`P0`–`P3`).

| Situación | Categoría · prioridad | Severidad | Medida inicial | Responsable | ¿Preventiva? | Resolución |
|---|---|---|---|---|---|---|
| Acoso | `harassment` P1 (también `abusive_behaviour` P2, `hate` P2) | Alta | `warning`, `content_removal`; si persiste `restrict_contact` | Moderador; suspensión > 7 d supervisor | Solo si hay riesgo (subir a `threats`) | Patrón, gravedad, bloqueo previo; reincidencia ⇒ suspensión |
| Suplantación | `impersonation` P1 (perfil/fotos: `fake_profile` P1, `unauthorized_photos` P1) | Alta | `content_removal` de las fotos; `restrict_discover`/`contact` | Moderador; suspensión indefinida supervisor | No (P1) | Comprobar indicios; no pedir documentos por canales improvisados |
| Amenazas / riesgo | `threats` P0, `safety_risk` P0 | Crítica | `restrict_contact` preventiva ≤ 72 h; después suspensión | Moderador → supervisor de inmediato | Sí | Valorar aviso a autoridades (**PENDIENTE jurídico**); informar a la víctima de 112 y bloqueo |
| Extorsión / sextorsión | `extortion` P0 | Crítica | `restrict_contact` preventiva; `suspension_indefinite` si se confirma | Supervisor | Sí | Recomendar a la víctima no pagar, no borrar pruebas, denunciar a policía (texto a validar) |
| Contenido íntimo no consentido | `non_consensual_intimate` P0, **restringido** | Crítica | `content_removal` + `restrict_contact`; suspensión | **Solo supervisor** | Sí | Retirar sin reenviar ni copiar; confirmado ⇒ `permanent_disable` |
| Sospecha de menor | `underage` P0, restringido | Crítica | Ver §4 | Supervisor | Sí | §4 |
| Explotación sexual infantil (CSAE/CSAM) | `child_sexual_exploitation` P0, restringido | Crítica máxima | Ver §5 | Supervisor | Sí | §5 |
| Fraude / estafa | `scam` P1, `spam` P3 | Alta | `restrict_contact`/`discover`, `content_removal`; `permanent_disable` si es claro | Moderador; definitiva supervisor | Solo si se trata como `safety_risk` | Avisar a los afectados solo con un texto general |
| Perfil falso | `fake_profile` P1 | Alta | `correction_request` o `restrict_discover` | Moderador | No | Sin verificación de identidad: decidir por indicios |
| Contenido sexual no permitido | `sexual_content` P1, `inappropriate_photos` P2 | Alta/Media | `content_removal` + `warning` | Moderador | No | Reincidencia ⇒ `restrict_publish` |

Preservación en todos los casos: la del §1. Cola de fotos: solo decide fotos pendientes; nunca reinstaura lo retirado por una medida.

## 4. Menores (integrado con la moderación)

1. **Detección:** denuncia `underage` (perfil, foto o conversación), intento de declarar < 18 años (el servidor lo rechaza y bloquea nuevas declaraciones, `age_declaration_locked`) o indicios que vea la moderación en la cola de fotos (abrir caso como `underage`).
2. **Caso restringido** (solo supervisores), P0.
3. **Preventiva:** `restrict_contact` ≤ 72 h: fuera del motor, recomendaciones y contactos. Con riesgo para terceros, añadir `restrict_discover`.
4. **Revisión:** la denuncia no prueba la edad. **No** pedir documentos por formularios improvisados, **no** usar reconocimiento ni estimación facial.
5. **Medida:** si se concluye que hay un menor o no se puede descartar de forma razonable (criterio y prueba: **PENDIENTE jurídico**), suspensión indefinida / `permanent_disable`; evaluar si se contactó con adultos y si hay indicios de abuso (§5). Los datos del menor: conservación/eliminación **PENDIENTE jurídico**.
6. **Apelación:** disponible; método para probar la edad **PENDIENTE**.
7. **Reincidencia / nuevo registro:** la guarda antievasión solo actúa **mientras haya una suspensión en vigor**. El bloqueo de declaración es por cuenta: otra cuenta con otro correo lo elude (riesgo residual).
8. **Corrección de fecha errónea:** solo por CLI auditada (`make identity-correct-birth-date`, Fase 15); si la fecha corregida es de un menor, la cuenta se deshabilita.

## 5. Explotación y abuso sexual infantil

- **Nunca** descargar, copiar, reenviar, capturar ni describir con detalle el material. No pulsar «Mostrar» evidencia fotográfica salvo necesidad estricta de la persona designada (**criterio PENDIENTE jurídico**; hoy el panel no lo impide técnicamente).
- **Preservar por referencia:** el original queda retenido por el sistema (`photo_reference`), los mensajes denunciados como evidencia. No cerrar el caso sin instrucción jurídica (al cerrar empieza el plazo de 180 días).
- Retirar (`content_removal`) y suspender (`suspension_indefinite` / `permanent_disable`).
- **Comunicación a autoridades: procedimiento PENDIENTE de asesoramiento jurídico.** No se inventan destinatarios ni plazos. Google Play exige (Child Safety Standards) normas publicadas, denuncia en la app, proceso de actuación ante CSAM y un punto de contacto de seguridad infantil; el canal competente en España debe **validarse**.
- Punto de contacto: **[PENDIENTE: persona designada y `CONTACT_CHILD_SAFETY_EMAIL`]**.
- Sin detección automática (hash matching): pendiente de acuerdo y asesoramiento.

## 6. Pendiente
Guardias y turnos; formación y apoyo al equipo; plantillas de respuesta; procedimiento de brechas; protocolo de requerimientos de autoridades; registro de intervenciones con autoridades; simulacro antes de la beta.
