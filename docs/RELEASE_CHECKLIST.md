# Checklist de preparación para publicación (completar en la Fase 13)

Fuente: «DP» = decisión de producto; referencias a [regulatory.md](trust-safety/regulatory.md). Marca `[ ]` → `[x]` solo con evidencia. Esto **no** certifica cumplimiento.

## 1. Legal y privacidad
- [ ] Revisión jurídica de política de privacidad, términos y normas de la comunidad (textos hoy provisionales) — asesoramiento (regulatory §4).
- [ ] Consentimiento art. 9 revisado y registro de actividades (RGPD arts. 9, 30; sin verificar).
- [ ] EIPD realizada y documentada (RGPD art. 35; lista AEPD sin verificar).
- [ ] Plazos de conservación aprobados (denuncias, evidencias, auditoría, bloqueos tras borrar cuenta) — DP + jurídico.
- [ ] Contratos de encargado y transferencias (almacenamiento, correo, copias) — RGPD art. 28/44 (sin verificar).
- [ ] Procedimiento de ejercicio de derechos y de brechas (72 h: sin verificar en consulta).
- [ ] Datos de la empresa y contacto (LSSI; sin verificar).

## 2. DSA / moderación
- [ ] Calificación DSA y tamaño (micro/pequeña) confirmados — art. 19 (verificado), jurídico.
- [ ] Puntos de contacto autoridades y usuarios publicados — arts. 11-12 (sin verificar).
- [ ] Notificación y acción + exposición de motivos en cada medida — arts. 16-17 (verificado).
- [ ] Apelaciones gratuitas, ≥ 6 meses, revisión humana — art. 20 (excluido si micro/pequeña; DP y tiendas lo aconsejan).
- [ ] Política de abuso de denuncias y suspensión tras aviso — art. 23 (DP si exento).
- [ ] Procedimiento de notificación de amenaza a la vida a autoridades — art. 18 (verificado).
- [ ] Recuento de usuarios mensuales — art. 24(3) (verificar).

## 3. Menores y edad
- [ ] Decisión sobre verificación de edad ([age-verification.md](trust-safety/age-verification.md)); mantener «declarada ≠ verificada» si no se implanta — DP.
- [ ] Procedimiento restringido para `underage` y contenido de menores — ADR 0022.
- [ ] Seguimiento del proyecto de LO 121/000052 y directrices art. 28 — jurídico.
- [ ] Clasificación de edad honesta en tiendas — Apple 2.3.6.

## 4. Seguridad técnica
- [ ] MFA obligatoria para administradores — DP (fase 8 ADR).
- [ ] CAPTCHA / atestación de dispositivo en registro, denuncias y login — DP.
- [ ] Límites de tasa compartidos entre instancias (no en memoria) — DP.
- [ ] Almacenamiento S3 (o equivalente) con claves/URL firmadas y cifrado — DP.
- [ ] Copias de seguridad cifradas y prueba de restauración; respeto del borrado — RGPD art. 32 (sin verificar).
- [ ] Revisión de dependencias, secretos y pentest básico — BP.
- [ ] Sin cuentas/datos sintéticos fuera de desarrollo — CLAUDE.md.

## 5. Operación de moderación
- [ ] Objetivos de tiempo por prioridad (p. ej. crítica/alta/normal) — DP (no hay plazo legal verificado).
- [ ] Guardias y escalado fuera de horario — DP.
- [ ] Procedimiento de contenido ilegal/CSAM, conservación y reporte a autoridades — jurídico, art. 18, Google CSS.
- [ ] Gestión de requerimientos judiciales y de autoridades — jurídico.
- [ ] Formación y bienestar de moderadores; acceso mínimo y auditado — BP.
- [ ] Plantillas de comunicación (motivos, apelación) — art. 17.

## 6. App Store (Apple)
- [ ] 1.2: filtrado, denuncia con respuesta oportuna, bloqueo, contacto publicado (verificado).
- [ ] 5.1.1(v): eliminación de cuenta en la app (verificado).
- [ ] 4.3(b): justificar diferenciación frente a apps de citas (verificado).
- [ ] 1.1.4 / 2.3.6 / privacidad y etiquetas — revisar texto vigente completo (leído parcialmente).

## 7. Google Play
- [ ] UGC: términos aceptados, moderación continua, denuncia y bloqueo (verificado).
- [ ] Eliminación de cuenta: ruta in-app y **URL web** funcional; Data safety (verificado).
- [ ] Child Safety Standards: autocertificación, contacto de seguridad infantil, página web CSAE, proceso CSAM (verificar página oficial).
- [ ] «Restrict Minor Access» para apps de citas (parcial).
- [ ] Formulario de contenido y clasificación coherentes con el UGC.
