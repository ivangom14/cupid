# Inventario de datos personales (a 2026-12-31)

Fuente: modelos y código de `apps/api/src/cupid_api/`. **«Base (a validar)» es una propuesta de trabajo, no una decisión jurídica.** Rutas relativas a `modules/`.

Acceso: **U** la propia persona · **O** otras personas usuarias (según reglas) · **Mod** moderación (panel, con rol) · **Srv** solo servidor/operación (incluye quien administre la BD) · **P** proveedor externo.

Destino: salvo que se indique, PostgreSQL del servidor de cupii (sin proveedor de alojamiento contratado). Las fotos van al sistema de ficheros (`MEDIA_ROOT`).

## Cuenta, acceso y consentimientos

| Dato | Finalidad | Base jurídica (a validar) | Categoría | Origen | Acceso | Destino | Conservación | Eliminación | Dependencias |
|---|---|---|---|---|---|---|---|---|---|
| Correo (`accounts.email`) y verificación | Registro, acceso, recuperación | Contrato (6.1.b) | Identificativo | Usuario / Apple / Google (ocultos) | U (Mod: ver nota) | BD; SMTP al enviar códigos | Mientras exista la cuenta; cuentas sin verificar y sin otro método: 7 días (`identity/maintenance.py`) | Se pone a NULL al eliminar | SMTP (no contratado) |
| Teléfono verificado (`accounts.phone`) | Alta, acceso | Contrato | Identificativo | Usuario | U (solo pista enmascarada) | BD; número y código al proveedor SMS al enviar | Mientras exista la cuenta | NULL al eliminar | SMS (`SMS_PROVIDER=disabled` por defecto) |
| Retos de correo/SMS (HMAC del código; del número en SMS; correo nuevo al añadirlo) | Códigos de un solo uso y límites | Contrato / interés legítimo (antiabuso) | Seguridad | Sistema | Srv | BD | 1 día tras caducar o usarse | Purga horaria; al eliminar la cuenta | — |
| Hash de contraseña (Argon2id) | Acceso | Contrato | Credencial | Usuario | Srv | BD | Mientras exista la cuenta | Borrado al eliminar | — |
| Identidad Apple/Google (`sub`, pista de correo) | Acceso federado (oculto en la app) | Contrato | Identificativo | Proveedor OIDC | Srv / U (enmascarado) | BD | Mientras exista la cuenta | Borrado al eliminar | Apple/Google |
| Fecha de nacimiento declarada (`accounts.birth_date`), estado, `age_declared_at`, `age_rejected_at` | Requisito 18+, edad pública, motor | Contrato / obligación legal (a validar) | Personal (edad **declarada**, no verificada) | Usuario | U (fecha); O (solo edad); Srv | BD; copia en el índice del motor | Cuenta activa | La fecha se borra al eliminar; **`age_declared_at`/`age_rejected_at` permanecen** en la fila anonimizada | `matchmaking_candidates` |
| Sesiones, refresh tokens (hash), etiqueta genérica del dispositivo («iPhone», «Windows»…), tipo de cliente | Mantener la sesión y revocarla | Contrato / seguridad | Seguridad | Sistema | U (lista de sesiones) / Srv | BD; en el móvil `expo-secure-store`, en web cookie `HttpOnly` | Caducidad 30 d inactiva / 90 d absoluta; revocadas 30 d; caducadas 1 d más | Revocadas al eliminar; tokens borrados | — |
| Eventos de seguridad (`security_events`: tipo, id de cuenta, detalles mínimos; en fallos de código, HMAC truncado de la IP) | Detectar abusos, auditoría | Interés legítimo (a validar) | Seguridad | Sistema | Srv | BD | **180 días** | Purga; la cuenta queda como id anonimizado | — |
| Registros de consentimiento (documento, versión, estado, fecha, contexto) | Acreditar aceptaciones | Obligación legal / contrato | Consentimiento | Usuario | U / Srv | BD | **Sin purga** (se conservan tras eliminar la cuenta, ligados al id anonimizado) | No se borran (PENDIENTE de plazo) | — |
| Recibo de eliminación (solo SHA-256 de un token aleatorio, canal, fechas, id anonimizado) | Consultar el estado de la eliminación | Contrato / derechos | Técnico | Sistema | Quien tenga el token | BD | **30 días** (`DELETION_RECEIPT_DAYS`, 1–90) | Purga por plazo | ADR 0036 |
| IP de la petición | Límites de tasa | Interés legítimo | Técnico | Red | Srv | **Memoria del proceso** (se pierde al reiniciar); en la BD solo el HMAC truncado de fallos de código | Ventana del límite (≤ 24 h) | Automática | Tras un proxy, `X-Forwarded-For` con `TRUSTED_PROXY_HOPS` |
| Logs de la API (método, ruta, estado, duración, id de petición; sin IP, cuerpos ni cabeceras; errores sin filas de BD) | Operación | Interés legítimo | Técnico | Sistema | Srv | stdout | **PENDIENTE** (sin política de rotación) | PENDIENTE | Alojamiento |

## Perfil, fotos, preferencias y motor

| Dato | Finalidad | Base (a validar) | Categoría | Origen | Acceso | Destino | Conservación | Eliminación | Dependencias |
|---|---|---|---|---|---|---|---|---|---|
| Nombre de pila, ciudad (municipio), profesión, bio, intereses (máx. 5) | Perfil visible | Contrato | Personal; el texto libre **puede contener datos sensibles** | Usuario | U; O (Cupidos con asignación, recomendado, match); Mod (instantánea al denunciar) | BD; nombre, bio, profesión e intereses a la IA **solo si se activa** | Cuenta activa | Borrado al eliminar | Cambios de perfil al motor |
| Coordenadas aproximadas del municipio | Límite de distancia | Contrato | Ubicación aproximada | Catálogo de localidades (la app **no usa GPS**) | Srv; O ven solo distancia redondeada a 5 km en «Para ti»; a Cupidos nunca | BD | Cuenta activa | Con el perfil / índice | PostGIS |
| Género y géneros buscados (incl. `anyGender`), «Busco pareja» | Motor de compatibilidad | **Consentimiento explícito** (`sensitive_profile_data`, art. 9.2.a, a validar) | **Categoría especial** (orientación sexual) | Usuario | U; Srv | BD (`profiles`, `search_preferences`, índice del motor) | Mientras haya consentimiento y cuenta | Retirar el consentimiento o eliminar los borra | [special-categories.md](special-categories.md) |
| Edad y distancia máximas buscadas | Límites estrictos | Contrato | Privado | Usuario | U; Srv | BD | Cuenta activa | Con el perfil | — |
| Borrador del alta (`onboarding_drafts`) | No perder el progreso | Contrato | Igual que el perfil (sin género/preferencias sin consentimiento) | Usuario | U | BD | Cuenta activa | Al eliminar o retirar consentimiento | — |
| Fotos (WebP reencodado, sin EXIF/GPS; original + encuadre) y estado de revisión | Perfil | Contrato | Imagen; puede revelar datos sensibles. **Sin biometría ni reconocimiento facial** | Usuario (selector de fotos/cámara) | U; O (URL firmada + comprobación en BD, solo fotos en estado visible); Mod (cola y evidencias) | Sistema de ficheros local | Cuenta activa; retenidas como evidencia (hasta 730 d con caso abierto, 180 d tras cerrarlo) | Borrado tras el commit, con reintento; las retenidas, al liberar la retención | Almacenamiento; copias de seguridad |
| Índice de candidatos y parejas, puntuaciones internas, asignaciones, exposición | Generar parejas para Cupidos | Contrato + consentimiento para los datos sensibles | **Perfilado** | Derivado | Srv | BD | Mientras la cuenta participe; asignaciones caducan (**sin purga de filas** localizada) | Borrado al eliminar; el índice también al retirar el consentimiento | Motor `aff-2`, `cyc-2` |
| Frase de Cupido (texto, huella del contexto, proveedor/modelo, salida rechazada ≤ 1000 si `QUIP_STORE_REJECTED`) | Entretenimiento | **A decidir** (IA desactivada) | Derivado de perfil | IA o respaldo local | Cupidos asignados; Srv | BD; proveedor solo si se activa | Vida de la pareja | Con la pareja | `LLM_ENABLED=false` |

## Interacciones entre personas

| Dato | Finalidad | Base (a validar) | Categoría | Origen | Acceso | Destino | Conservación | Eliminación | Dependencias |
|---|---|---|---|---|---|---|---|---|---|
| Voto de Cupido (`fit`/`no_fit`), agregados, ciclos, actividad diaria, señales antiabuso | Recomendaciones | Contrato / interés legítimo | Sobre el Cupido y sobre dos terceros (opinión) | Cupido | El Cupido solo su actividad; nadie ve votos ajenos; Srv | BD | **Sin purga** | Cupido eliminado: votos invalidados y anonimizados; candidato eliminado: votos desvinculados | — |
| Recomendaciones (oportunidad, participaciones) y decisiones «Me interesa»/«Descartar» | Conectar personas | Contrato | Personal; revela interés | Sistema / usuario | Cada persona, solo lo suyo | BD; operaciones y eventos 30 d (`rec-1`) | Oportunidades: sin purga | Al eliminar: las no convertidas en match se borran; participación, evidencia y operaciones propias se borran | — |
| Matches | Conversar | Contrato | Revela relación | Sistema | Las dos personas | BD | **Sin purga** (hecho histórico) | Quedan `unavailable` tras eliminar una cuenta (ids anonimizados) | — |
| Conversaciones y mensajes | Chat | Contrato | Comunicaciones privadas; pueden contener cualquier dato | Usuarios | Las dos personas; Mod solo **el mensaje denunciado** | BD (sin cifrado extremo a extremo) | **Sin plazo** (PENDIENTE jurídico) | Se borran **para ambos** cuando cualquiera elimina la cuenta | La evidencia denunciada sigue su propio plazo |
| Bloqueos | Protección | Interés legítimo / contrato | Relación entre personas | Usuario | Quien bloquea (su lista); Srv | BD | Mientras existan las dos cuentas | Desbloqueo; se borran al eliminar cualquiera de las dos cuentas | — |
| Denuncias (categoría, texto ≤ 1000, objetivo, señales) | Moderación | Obligación legal (DSA, a validar) / interés legítimo | Puede incluir datos sensibles y de terceros | Denunciante | Mod (denunciante seudónimo); el denunciado nunca | BD | Texto: 180 d tras cerrar el caso; la fila: **sin purga** | Al eliminar al denunciante, `reporter_id` = NULL | — |
| Casos, historial, notas internas, justificaciones | Moderación y trazabilidad | Ídem | Sensible | Mod / sistema | Mod (restringidos: solo supervisor) | BD | Notas: 180 d tras el cierre; casos e historial: **sin purga** | Sujeto eliminado: el caso se conserva | — |
| Evidencias (instantánea de textos del perfil, referencia de interacción, **solo el mensaje** denunciado, referencia de foto) | Decidir y apelar | Ídem | Sensible | Sistema | Mod | BD y fichero retenido | **180 d tras cerrar** (provisional); sin caducidad mientras el caso esté abierto (la retención de foto, máx. 730 d) | Purga automática del contenido | `moderation/application/retention.py` |
| Medidas, avisos, apelaciones, restricciones | Sanciones y recurso | Obligación legal / interés legítimo | Sensible | Mod / usuario | El afectado (motivo general), Mod | BD | **Sin purga** (PENDIENTE) | Permanecen tras eliminar la cuenta | — |
| Auditoría administrativa (ids y códigos, encadenada) | Rendición de cuentas | Obligación / interés legítimo | Datos del equipo y del sujeto (ids) | Sistema | Supervisor/admin | BD | **730 d** (provisional) | Purga | — |
| Eventos de seguridad entre módulos (`safety_events`) | Propagar bloqueos/medidas | Contrato | Ids | Sistema | Srv | BD | **Sin purga localizada** | — | — |
| Guardas antievasión (HMAC-SHA-256 de correo / `proveedor:sujeto`) | Impedir que una suspensión se eluda | Interés legítimo (ponderación PENDIENTE) | Seudonimizado | Sistema | Srv | BD; clave fuera de la BD | Temporal: fin + **180 d** (provisional); permanente: mientras esté en vigor | Revocar la libera; purga | ADR 0028 |
| Reputación, niveles, insignias, ranking, recompensas, Descubrir Cupidos | Reconocer a Cupidos | Contrato; ranking y «Descubrir» **voluntarios** (opt-in) | Perfilado sobre Cupidos (puntuación interna) | Derivado | U; en ranking/«Descubrir», alias aleatorio o perfil público sin cifras | BD | Libro 730 d; historial 400 d; ejecuciones de ranking/destacados 35 d; resto sin purga | Borrado al eliminar salvo el libro (ids y códigos) | — |
| Feedback «¿Buena recomendación?» | Mejorar la señal | Contrato | Opinión privada | Usuario | Nadie más | BD | Vida de la cuenta | Borrado al eliminar | — |

## Notificaciones y otros

| Dato | Finalidad | Base (a validar) | Categoría | Origen | Acceso | Destino | Conservación | Eliminación | Dependencias |
|---|---|---|---|---|---|---|---|---|---|
| Notificaciones y preferencias | Avisar | Contrato | Códigos, ids, recuentos | Sistema | U | BD | 180 d (cuenta: 365 d) | Borradas al eliminar | — |
| Dispositivos push: **token en claro** (`notification_devices.token`, necesario para enviar) + `token_hash`, plataforma, etiqueta, versión | Envío push | Consentimiento (permiso del sistema) | Identificador de dispositivo | App | Srv (nunca en respuestas ni logs) | BD; Expo si `PUSH_PROVIDER=expo` | Inactivos 30 d | Borrados al eliminar | Expo (desactivado) |
| Entregas y eventos de notificación | Fiabilidad | Contrato | Técnico | Sistema | Srv | BD | 30 d | Purga | — |
| MFA de administración (secreto cifrado AES-256-GCM, hashes de códigos, elevaciones) | Proteger el panel | Interés legítimo / seguridad | Credenciales del **equipo** | CLI | Srv | BD | Mientras tenga rol | CLI de baja / borrado en cascada | ADR 0034 (Fase 15) |
| Contexto enviado a la IA | Frase | A decidir | Nombre de pila, bio, profesión, intereses de **dos personas** | Perfil | Proveedor | Anthropic **solo si se activa** | La del proveedor (sin contrato) | — | [providers.md](providers.md) |
| Ajustes locales de la app (ámbito `cupii.scope.<id>.*`, id de dispositivo, aviso de cierre de sesión pendiente) | UX | Necesario para el servicio | Técnico | App | U | Dispositivo | Hasta borrar datos/desinstalar | Claves antiguas borradas al arrancar | — |

**No se recoge:** ubicación GPS, contactos del teléfono, audio/vídeo, pagos, identificadores publicitarios ni analítica (no hay SDK de analítica en `apps/mobile/package.json`).
