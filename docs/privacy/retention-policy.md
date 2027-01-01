# Política de conservación (borrador)

> Estado real del código a 2026-12-31. Todo plazo está **pendiente de revisión jurídica**; «provisional» = además marcado así en el código o ADR. «Sin purga» = hoy se conserva indefinidamente.
> Purgas automáticas: bucle de retención (`RETENTION_INTERVAL_SECONDS`, 3600 s) para identidad, moderación y conexiones; bucles propios de `safety`, fotos, notificaciones y reputación.

| Categoría | Qué | Por qué | Cuánto | Quién accede | Cómo se borra |
|---|---|---|---|---|---|
| Cuentas activas | Correo, teléfono, credenciales, fecha de nacimiento | Prestar el servicio | Mientras la cuenta exista | La persona; operación | Eliminación de cuenta |
| Cuentas inactivas | — | — | **PENDIENTE de decisión: no existe política de inactividad** | — | — |
| Cuentas sin verificar | Alta no verificada sin otro método | Limpieza | 7 días | Operación | Purga (`identity/maintenance.py`) |
| Sesiones y tokens | Sesiones, hashes | Seguridad | 30 d inactiva / 90 d máx.; revocadas 30 d; caducadas +1 d | Operación; la persona ve sus sesiones | Purga |
| Códigos y nonces | Retos correo/SMS, nonces | Un solo uso y límites | 1 d tras caducar/usar | Operación | Purga |
| Perfiles y preferencias | Perfil, intereses, preferencias, borrador | Servicio | Cuenta activa (sensibles: mientras haya consentimiento) | Según visibilidad | Eliminación / retirada del consentimiento |
| Fotos | Ficheros y metadatos | Servicio | Cuenta activa; subidas sin terminar 1 h; borrados diferidos 300 s | Según visibilidad; Mod | Borrado tras el commit, reintentos, limpieza de huérfanos |
| Mensajes | Conversaciones | Chat | **PENDIENTE** (hoy: hasta que una de las dos cuentas se elimine) | Las dos personas | Cascada al eliminar |
| Matches y oportunidades | Historial | Coherencia e impedir recrear el match | Sin purga; operaciones y eventos 30 d | Las dos personas | Ver excepciones |
| Evaluaciones | Votos, agregados, actividad, señales | Recomendaciones y antiabuso | Sin purga | Operación; el Cupido su actividad | Anonimización/desvinculación al eliminar |
| Motor | Índice, parejas, asignaciones, exposición, frases | Emparejar | Vida de la participación; asignaciones caducadas sin purga | Operación | Eliminación / retirada del consentimiento |
| Denuncias | Fila y texto | Moderación y DSA | Texto: 180 d tras cerrar el caso (provisional); fila: **sin purga** | Mod | Purga del texto |
| Evidencias | Instantáneas, referencias, foto retenida | Decisión y recurso | **180 d tras cerrar** (provisional); caso abierto: sin caducidad (retención de foto ≤ 730 d) | Mod | Se vacía el contenido y se libera la foto |
| Casos, notas, medidas, apelaciones, restricciones | Historial | Trazabilidad | Notas: 180 d; resto **sin purga** | Mod; el afectado (motivo general) | PENDIENTE |
| Auditoría administrativa | Cadena SHA-256 | Rendición de cuentas | **730 d** (provisional) | Supervisor/admin | Única excepción al solo-inserción: purga |
| Datos de seguridad | `security_events` | Antiabuso | 180 d | Operación | Purga |
| Consentimientos | Historial | Prueba | **Sin purga** (PENDIENTE) | La persona; operación | — |
| Evasión | HMAC de correo / identidad | Que una suspensión no se eluda | Temporal: fin + 180 d (**provisional**, `EVASION_RETENTION_DAYS` 1–730); permanente: mientras esté en vigor | Operación | Revocación o purga |
| Recibos de eliminación | SHA-256 de token, canal, fechas | Consultar estado | 30 d (configurable 1–90) | Quien tenga el token | Purga |
| Notificaciones | Centro, entregas, eventos, dispositivos | Avisos | 180 d (cuenta 365 d); entregas/eventos 30 d; dispositivos muertos 30 d | La persona; operación | Purga; al eliminar |
| Reputación | Libro, historial, rankings | Reconocimiento | 730 d / 400 d / 35 d; resto vida de la cuenta | La persona | Al eliminar (el libro sigue hasta su plazo) |
| Logs | stdout | Operación | **PENDIENTE** | Operación | PENDIENTE |
| Copias de seguridad | `pg_dump` + fotos | Recuperación | **Sin caducidad**; manuales y **sin cifrar** ([BACKUP_RESTORE](../operations/BACKUP_RESTORE.md)) | Quien acceda al servidor | Manual |

## Excepciones a la eliminación (tras eliminar la cuenta)

| Se conserva | Motivo | Riesgo / pendiente |
|---|---|---|
| Fila de cuenta anonimizada (id, fechas, `age_declared_at`, `age_rejected_at`) | Integridad referencial | Valorar borrar las fechas de edad |
| Consentimientos | Prueba | Plazo sin definir |
| Eventos de seguridad (180 d) | Antiabuso | — |
| Matches `unavailable` | Hecho histórico | Revisar necesidad |
| Votos anonimizados / desvinculados; libro de reputación | Agregados y trazabilidad | Revisar anonimato real |
| Denuncias, casos, medidas, evidencias, fotos retenidas | Seguridad de terceros, defensa | Plazos sin definir salvo evidencias y auditoría |
| Guardas antievasión | Suspensión en vigor | Ponderación de interés legítimo PENDIENTE |
| Copias de seguridad | Técnico | Definir caducidad y cómo no reintroducir borrados al restaurar |

**Importante:** los mensajes se borran cuando cualquiera de las dos personas elimina la cuenta; solo sobrevive el mensaje denunciado como evidencia. Un posible requerimiento de conservación (autoridades) no tiene hoy mecanismo de retención legal: **PENDIENTE jurídico**.
