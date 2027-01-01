# Análisis preliminar de evaluación de impacto (EIPD)

> **Base de trabajo para una persona especialista. No es una EIPD completa ni una declaración de cumplimiento.** Fecha: 2026-12-31.

## 1. Naturaleza, alcance, contexto y fines
Aplicación de citas 18+ (España/UE) donde «Cupidos» de la comunidad votan si dos personas encajan; las recomendaciones solo dan lugar a match si ambas aceptan; chat de texto 1:1. Sin anuncios, pagos ni analítica. Ver [data-inventory.md](data-inventory.md) y [special-categories.md](special-categories.md).

## 2. Tratamientos probablemente de alto riesgo
- Datos de categoría especial (orientación sexual) **a escala**, incluida su inferencia por terceros.
- Perfilado y recomendaciones (compatibilidad, afinidad, reputación de Cupidos).
- **Evaluación de personas por la comunidad** (poco habitual: tratamiento innovador).
- Mensajes privados y fotografías.
- Personas vulnerables: posibles menores (edad solo declarada), víctimas de acoso, personas no «fuera del armario».
- Moderación con datos sensibles y decisiones que excluyen del servicio.

## 3. Riesgos para las personas, mitigaciones y huecos

| Riesgo | Mitigaciones que existen | Huecos |
|---|---|---|
| *Outing* (un conocido deduce la orientación) | Perfil sin género ni preferencias; sin apellidos; sin distancia para Cupidos; votos privados; bloqueo bidireccional | Cupido activo por defecto; sin exclusión de conocidos ni opción de no ser evaluado |
| Acoso y amenazas | Bloqueo transversal (ADR 0021), denuncias, medidas, suspensión con revocación de sesiones; chat solo entre matches | Sin filtro de texto; equipo y horario de moderación sin definir; sin emergencias |
| Discriminación o juicio sobre la persona | Sin ranking de atractivo ni porcentajes; no se penaliza `no_fit`; afinidad no usa fotos, nombres ni rasgos protegidos | Sesgos de Cupidos no medidos |
| Exposición de fotos | URL firmadas con comprobación en BD; sin EXIF; `pre_review` en staging/producción | Capturas de pantalla inevitables; sin CSAM *hash matching* |
| Extorsión / sextorsión | Chat solo texto; sin enlaces activos; categorías `extortion` / `non_consensual_intimate` (mod-2) | Datos de contacto pueden compartirse en el chat; sin avisos preventivos |
| Suplantación / perfiles falsos | Verificación de correo/teléfono, denuncias, categoría `impersonation` | Sin verificación de identidad ni de fotos |
| Menores | 18+ declarado y validado en servidor, bloqueo de reintento (Fase 15), denuncia `underage` restringida, medida preventiva | Sin verificación real; otra cuenta elude el bloqueo |
| Acceso indebido y brechas | Argon2id, tokens cortos y rotados, MFA TOTP para el equipo (Fase 15), auditoría encadenada, logs sin datos | Sin cifrado en reposo ni copias cifradas; sin procedimiento de brechas (arts. 33-34) |
| Conservación excesiva | Purgas parciales | Sin plazos para mensajes, casos, consentimientos, logs, copias, cuentas inactivas |
| Proveedores y transferencias | Ninguno activo; IA, SMS y push desactivados | Sin DPA ni evaluación |
| Falta de control/transparencia | Consentimiento sensible con retirada efectiva; eliminación en app y web; exportación (Fase 15) | Textos provisionales; no se explica que otras personas pueden inferir la orientación |
| Denuncias falsas | Denuncia ≠ infracción; sin sanción automática; apelación | Apelación por el mismo equipo si solo hay un supervisor |

## 4. Recomendación
Realizar una **EIPD formal antes de tratar datos de personas reales** (también en una beta). Criterios que apuntan a su obligatoriedad: datos especiales a gran escala, evaluación/perfilado, tratamiento innovador y colectivos vulnerables; además la lista de la AEPD de tratamientos que la exigen (art. 35.4) — **a verificar en el texto oficial** (no se pudo leer en la investigación de la Fase 8). Si el riesgo residual sigue alto, valorar consulta previa a la AEPD (art. 36).

## 5. Preguntas pendientes
Responsable y DPD; número esperado de personas y zonas; base del art. 9 e inferencias; necesidad y proporcionalidad de la evaluación comunitaria frente a alternativas; plazos; procedimiento de brechas; opinión de personas afectadas (art. 35.9); verificación de edad; uso futuro de IA y escaneo de contenido.
