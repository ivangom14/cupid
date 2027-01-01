# Procedimiento de ejercicio de derechos (borrador)

> Plazos legales (un mes, prorrogable en casos complejos, arts. 12.3 RGPD): **a validar**. No todos los derechos son automáticos ni absolutos. Las funciones marcadas «Fase 15» están en el código de la API, pero su integración en la app y sus pruebas seguían en curso al redactar esto: **verificarlas antes de publicar** y de anunciarlas.

**Canal:** la app, la página pública `/cuenta/eliminar/` y el correo configurado en `CONTACT_PRIVACY_EMAIL` (servido en `GET /api/v1/legal/contacts`). **[PENDIENTE: correo de privacidad]**. Persona responsable de atenderlo: **PENDIENTE**.

## Pasos para una solicitud manual
1. Registrar fecha, derecho y canal (sin copiar datos innecesarios). **PENDIENTE:** registro de solicitudes (no existe en el sistema).
2. Verificar identidad por un canal ya verificado de la cuenta; no pedir documentos sin necesidad.
3. Comprobar excepciones (tabla).
4. Responder por escrito, indicando qué se hizo, qué se conserva y por qué, y el derecho a reclamar ante la AEPD.

| Derecho | Qué hay hoy | Manual | Condiciones / excepciones | Pendiente |
|---|---|---|---|---|
| **Acceso** (art. 15) | Perfil, cuenta, sesiones, consentimientos en la app. `POST /api/v1/account/data-export` (Fase 15; JSON, misma confirmación que eliminar, 3 cada 24 h) e historial `GET /api/v1/account/consents/history` (Fase 15) | Completar finalidades, destinatarios y plazos (usar este inventario) | La exportación excluye datos de terceros, denuncias sobre la persona, notas internas y puntuaciones: revisar si el art. 15 obliga a parte de ello | Decidir sobre puntuaciones y medidas |
| **Rectificación** (16) | Editar perfil, preferencias, fotos; añadir o cambiar teléfono; añadir correo | Fecha de nacimiento: CLI auditada `make identity-correct-birth-date` (Fase 15); si resulta menor, se deshabilita | Cambio de un correo ya verificado: no localizado en la app (verificar) | Definir prueba para corregir la fecha |
| **Supresión** (17) | Eliminación en la app (contraseña o sesión reciente), inmediata; web `/cuenta/eliminar/` con código por correo/SMS (Fase 15, requiere proveedor real) | Cuentas solo Apple/Google sin correo verificado: por contacto | Excepciones en [retention-policy.md](retention-policy.md) (seguridad, defensa de reclamaciones, obligación legal): justificar caso a caso | Plazos de excepciones; copias |
| **Oposición** (21) | Dejar «Busco pareja», retirar consentimiento sensible, ranking y «Descubrir» voluntarios, preferencias de notificación | Valorar oposición a tratamientos por interés legítimo (antiabuso, guardas) | Puede denegarse por motivos legítimos imperiosos. **No hay opción de no ser mostrado a Cupidos** sin dejar de participar | Decidir |
| **Limitación** (18) | No hay mecanismo | Deshabilitar la cuenta (`identity` CLI `disable`) conserva datos sin uso, pero bloquea el acceso: valorar antes | Casos tasados | Mecanismo específico |
| **Portabilidad** (20) | La exportación JSON (Fase 15) | — | Solo datos facilitados/observados tratados por consentimiento o contrato; no las inferencias ni datos de otros | Validar alcance y formato |
| **Retirada del consentimiento** (7.3) | `sensitive_profile_data` en la app, efecto inmediato (borra género/preferencias, termina matches); push: ajustes del sistema y de la app; marketing: no se envía | — | No afecta a la licitud previa. No afecta a términos (contrato): para eso, eliminar | Texto de aviso antes de retirar |
| **Decisiones automatizadas** (22) | El motor propone parejas; la comunidad vota; **la persona decide**; las sanciones las aplica una persona | Explicar la lógica si se pide | Evaluar si la suspensión preventiva o la exclusión del motor son decisiones con efecto significativo | Revisión jurídica |
| **Reclamación ante la AEPD** | Informar en la política: Agencia Española de Protección de Datos (www.aepd.es) | — | Siempre disponible; también tutela judicial | Indicar DPD si se designa |

Apelación de medidas de moderación (no es un derecho RGPD): una por medida, desde la app (ADR 0022).
