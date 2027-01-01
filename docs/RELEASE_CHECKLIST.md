# Preparación para producción y publicación (matriz y checklist)

Actualizado en la [Fase 15](phases/15-production-readiness.md) (2026-12-31; validación final y batería P1–P23, 2027-01-01). Sustituye a la checklist provisional de la Fase 8. **No certifica cumplimiento** ni garantiza la aprobación de las tiendas. Requisitos de las tiendas con fuentes: [store-requirements.md](trust-safety/store-requirements.md). Privacidad: [docs/privacy/](privacy/README.md). Procedimientos: [procedures.md](trust-safety/procedures.md).

Marca un elemento como hecho solo con evidencia (prueba ejecutada, documento aprobado, configuración comprobada). Un documento o una pantalla **no** cumplen por sí solos un requisito.

## 1. Matriz de preparación

Naturaleza: **Técnico** (código y pruebas), **Externo** (servicio o cuenta por contratar o configurar), **Negocio** (decisión del propietario), **Legal** (validación jurídica).

Estados: **1** implementado y probado (automatizado) · **2** implementado, pendiente de validación manual (navegador real, dispositivo, propietario) · **3** pendiente de configuración externa · **4** pendiente de decisión empresarial · **5** pendiente de validación jurídica · **6** bloqueante para publicar.

| Requisito | Estado | Naturaleza | Evidencia / lo que falta | ¿Bloquea publicar? |
|---|---|---|---|---|
| Denuncias de perfil, foto, mensaje y conversación con categorías `mod-2` | 1, 2 | Técnico | pruebas `tests/moderation`, `tests/security/phase8`; flujo en la app sin probar en dispositivo | No |
| Categorías graves restringidas (CSAE, contenido íntimo no consentido) y evidencia CSAE retenida | 1, 5 | Técnico + Legal | `evidence_withheld`; conservación y comunicación a autoridades **pendientes de jurídico** | **Sí** (procedimiento CSAM) |
| Bloqueos aplicados en todas las superficies (servidor) | 1 | Técnico | auditoría de la Fase 15 + pruebas de las Fases 8–12 | No |
| Bloqueo tras eliminar y volver a registrarse la persona bloqueada | 4 | Negocio | no hay guarda por bloqueos ordinarios (regla vigente); decidir | No (riesgo asumido si se decide) |
| Moderación humana operativa (equipo, turnos, objetivos `sla-1`) | 4 | Negocio | sin equipo designado; objetivos provisionales | **Sí** |
| Panel con roles, auditoría encadenada y MFA TOTP | 1, 2 | Técnico | `tests/moderation/test_mfa*`, E2E del panel 26/26; alojamiento del panel en producción sin decidir | **Sí** hasta decidir dónde se aloja |
| Justificación interna obligatoria y antigüedad/retrasos en la cola | 1 | Técnico | pruebas de moderación | No |
| Escaneo automático de fotos | 3, 4 | Externo + Negocio | puerto `ContentScanner` desactivado; proveedor requiere autorización, contrato y EIPD | No (con `pre_review` y equipo) |
| Filtrado de texto (bio, chat) | 4, 5 | Negocio + Legal | solo enlaces/correos en bio; chat sin filtro (confidencialidad de comunicaciones) | Riesgo Apple 1.2: decidir |
| Edad mínima 18 validada en servidor, fecha inmutable, bloqueo tras intento de menor, corrección auditada | 1 | Técnico | `tests/identity` | No |
| Verificación real de edad | 4, 5 | Negocio + Legal | solo declaración ([age-verification.md](trust-safety/age-verification.md)) | Riesgo DSA art. 28 / ley española en tramitación |
| Restricción a adultos en tiendas (Apple 18+, Google «Restrict Minor Access») | 4 | Negocio | declaraciones del titular de las cuentas | **Sí** |
| Exportación de datos (acceso/portabilidad) | 1, 2 | Técnico | `tests/privacy`; alcance pendiente de jurídico | No |
| Historial de consentimientos con contexto | 1, 2 | Técnico | `tests/identity` | No |
| Base jurídica del art. 9 y textos de consentimiento | 5 | Legal | [special-categories.md](privacy/special-categories.md) | **Sí** |
| Política de privacidad, términos, normas, seguridad infantil | 5, 3 | Legal + Externo | borradores con campos `[PENDIENTE]` en `apps/public-web/legal/`; datos del responsable y dominio | **Sí** |
| EIPD | 5 | Legal | análisis preliminar [dpia-preliminary.md](privacy/dpia-preliminary.md); formal pendiente | **Sí** (probable obligación) |
| Registro de actividades, contratos de encargo, transferencias | 5, 3 | Legal + Externo | [providers.md](privacy/providers.md): ningún proveedor contratado | **Sí** |
| Plazos de conservación | 4, 5 | Negocio + Legal | [retention-policy.md](privacy/retention-policy.md): varios sin plazo (mensajes, matches, cuentas inactivas) | **Sí** |
| Canal de contacto (seguridad, privacidad, seguridad infantil) visible en app y web | 1, 3 | Técnico + Externo | configurable y mostrado; **direcciones sin aportar** (producción no arranca sin ellas) | **Sí** |
| Eliminación desde la app | 1, 2 | Técnico | `tests/identity`, E2E; textos completos | No |
| Eliminación desde la web (URL para Google Play) | 1, 2, 3 | Técnico + Externo | `/cuenta/eliminar/`; requiere dominio HTTPS público, SMTP y SMS reales | **Sí** hasta desplegar |
| Ficheros de fotos borrados (original y variantes) y reintentos | 1 | Técnico | pruebas de fotos; copias de seguridad sin purga automática | No (documentado) |
| Guarda contra evasión de suspensiones (HMAC) | 1, 5 | Técnico + Legal | ADR 0028; plazo de 180 días provisional | **Sí** hasta validar |
| Almacenamiento de fotos en producción (S3 o equivalente) y copias cifradas | 3, 4 | Externo + Negocio | solo disco local y scripts manuales | **Sí** |
| SMTP y SMS reales | 3 | Externo | no contratados | **Sí** |
| Builds iOS/Android (EAS), cuentas de desarrollador, cuenta de revisión | 3, 4 | Externo + Negocio | no existen; las cuentas de prueba no valen en producción | **Sí** |
| Etiquetas de privacidad / Data safety / IARC / CSAE autocertificación | 4 | Negocio | declaraciones del titular, apoyadas en el inventario | **Sí** |
| Riesgo «hot-or-not» (Apple 1.2) y diferenciación (4.3(b)) | 4 | Negocio | explicar el modelo Cupido en la ficha y en las notas de revisión | Riesgo de rechazo |
| Páginas públicas dentro de la imagen Docker y arranque rechazado si faltan | 1 | Técnico | P23 (2027-01-01): imagen construida, 8 páginas dentro, contenedor `healthy`, `/cuenta/eliminar/` y `/legal/*` 200 en desarrollo, staging y producción; fallo seguro sin variables obligatorias; Compose y CI ([phases/15 §Batería](phases/15-production-readiness.md#batería-p1p23-resultados-reales-2027-01-01)) | No |
| Bloqueo de edad eludible eliminando y volviendo a registrarse | 4, 5 | Negocio + Legal | alternativas en [phases/15 §Riesgos](phases/15-production-readiness.md#riesgos-técnicos-pendientes) | Riesgo (ligado a la verificación de edad) |
| Tokens push cifrados en reposo | 3 | Técnico + Externo | en claro hoy, sin salir de la API; cifrar al activar push (EAS/APNs/FCM) | No mientras `PUSH_PROVIDER=disabled` |
| Purgas automáticas (mensajes, matches, votos, casos) | 4, 5 | Negocio + Legal | sin política aprobada no se borra nada | **Sí** (ligado a los plazos) |
| Resultado del escáner en un caso de moderación | 4, 5 | Negocio + Legal | hoy solo `needs_review` y cola de fotos; caso del sistema al contratar proveedor | No |
| Eliminación web de cuentas OIDC sin correo del proveedor | 4 | Negocio | Apple/Google ocultos; resolver antes de reactivarlos | No mientras sigan ocultos |

### Estado de la batería P1–P23 por tipo de validación (2027-01-01)

| Tipo | Estado |
|---|---|
| **Técnica** (automatizada contra API real y contenedor) | ✅ P23 completa; P1–P18, P21, P22 en el servidor (`make e2e` 415/415, de ellas 73 de la Fase 15); P7 por los E2E de las Fases 8 y chat |
| **Manual** (persona, pantallas de app y panel) | ⏳ pendiente: columnas «Lo que sigue pendiente» de P1–P18, P21, P22 |
| **Dispositivo físico** | ⏳ P19 (Safari real, Expo Go, VoiceOver) y P15 en Safari real |
| **Jurídica** | ⏳ P20 (textos, art. 9, EIPD, plazos, CSAM) |
| **Configuración externa** | ⏳ SMTP, SMS, dominio, `CONTACT_*`, claves de producción, almacenamiento, copias, push |
| **Publicación** | ❌ no apta: ver los «Sí» de la matriz |

## 2. Checklist por área

### Legal y privacidad (asesoramiento jurídico)
- [ ] Datos del responsable (razón social, NIF, domicilio, DPD si procede) y dominio — propietario.
- [ ] Revisión de privacidad, términos, normas y página de seguridad infantil.
- [ ] Base jurídica del art. 9 RGPD y textos de consentimiento.
- [ ] EIPD formal; registro de actividades.
- [ ] Plazos de conservación aprobados (incluidos B-01, evidencias, auditoría, mensajes).
- [ ] Contratos de encargo y transferencias internacionales por proveedor.
- [ ] Procedimiento de brechas y de requerimientos de autoridades.
- [ ] Procedimiento CSAM y amenazas (DSA art. 18): destinatario, conservación.
- [ ] Calificación DSA (micro/pequeña), puntos de contacto, exposición de motivos.

### Técnica y configuración
- [x] MFA TOTP para el equipo (ADR 0034).
- [ ] Claves de producción en un gestor de secretos (`AUTH_TOKEN_SECRET`, `EVASION_HMAC_KEYS`, `ADMIN_MFA_ENCRYPTION_KEYS`, `MEDIA_URL_SECRET`).
- [ ] `CONTACT_SAFETY_EMAIL`, `CONTACT_PRIVACY_EMAIL`, `CONTACT_CHILD_SAFETY_EMAIL`, `CONTACT_SUPPORT_URL`.
- [ ] Dominio HTTPS público para la API y las páginas `/legal/*` y `/cuenta/eliminar/`.
- [ ] SMTP con dominio verificado (SPF/DKIM/DMARC) y proveedor SMS.
- [ ] Almacenamiento de fotos gestionado y copias cifradas con restauración probada.
- [ ] Límites de tasa compartidos (si hay más de una instancia); CAPTCHA/atestación (decisión).
- [ ] Builds de release (EAS) y prueba en dispositivos reales.

### Operación
- [ ] Equipo de moderación con roles, MFA y formación; guardias; objetivos de tiempo aprobados.
- [ ] Plantillas de comunicación de medidas y apelaciones.
- [ ] Prueba completa de los procedimientos de [procedures.md](trust-safety/procedures.md) en staging.

### Tiendas (titular de la cuenta de desarrollador)
- [ ] Apple: clasificación 18+, App Privacy, notas de revisión (modelo Cupido, 1.2 y 4.3(b)), cuenta de revisión, URL de privacidad y soporte.
- [ ] Google: Restrict Minor Access, Data safety (incluida la URL de eliminación), IARC, autocertificación CSAE con contacto, acceso para revisión.
