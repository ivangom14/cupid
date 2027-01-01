# Copias de seguridad, restauración y recuperación

**No existe un sistema de copias automáticas.** Existen scripts manuales (`make backup`, `make restore`; `infra/scripts/{backup,restore}.sh`) probados en el servidor de desarrollo. Configurar copias automáticas, cifradas y fuera del servidor es un **requisito previo al lanzamiento**.

## Qué se copia
1. PostgreSQL con `pg_dump -Fc` (primero), sin los datos de `spatial_ref_sys`.
2. Ficheros de fotos (`MEDIA_ROOT`, WebP sin metadatos) en `media.tar` (después).
3. `manifest.txt` con fecha, recuentos y SHA-256 (verificado al restaurar).

Orden: una fila escrita tras el volcado puede no tener fichero (se reconcilia como `failed`), nunca al revés; los huérfanos los borra el mantenimiento.

La copia **contiene datos personales y no está cifrada** (se crea con `umask 077`): cifrarla antes de sacarla del servidor. Las claves (`AUTH_TOKEN_SECRET`, `MEDIA_URL_SECRET`, `EVASION_HMAC_KEYS`, `ADMIN_MFA_ENCRYPTION_KEYS`) **no** están en la copia: guardarlas aparte. Sin `EVASION_HMAC_KEYS`, una BD restaurada con guardas vigentes no arranca (ADR 0028), a propósito; sin la versión de `ADMIN_MFA_ENCRYPTION_KEYS` con la que se cifró un factor, ese factor no se puede usar (503 `admin_mfa_unavailable`) y hay que volver a darlo de alta por CLI (ADR 0034).

## Simulacro realizado (Fase 13, 2026-12-25)
Modo local, datos **sintéticos** (BD `cupid_e2e9`) → BD nueva `cupid_restore13`:

```bash
CUPII_DB_URL=postgresql://cupid:…@localhost:5432/cupid_e2e9 CUPII_MEDIA_ROOT=<dir> infra/scripts/backup.sh <dest>
RESTORE_CONFIRM=cupid_restore13 CUPII_DB_URL=postgresql://cupid:…@localhost:5432/cupid_restore13 \
  CUPII_MEDIA_ROOT=<otro dir> infra/scripts/restore.sh <dest>/<fecha>
```

Resultado: volcado de 784 KB; restaurado con 29 cuentas, 4 mensajes, 1 match y migración `0013` idénticos al origen; el mantenimiento final marcó 54 fotos sin fichero (el origen sintético no tenía ficheros en ese directorio: comportamiento esperado). **No probado:** copias en Docker en este contenedor (sin demonio Docker), cifrado, copia fuera del servidor, restauración en otra máquina, tiempo de restauración con volumen real.

## Restauración (resumen)
1. Parar la API (`make stop` o detener el proceso).
2. `make restore DIR=backups/<fecha>` (pide escribir el nombre de la BD destino; nunca borra ficheros: mueve `photos/` a `photos.pre-restore.<fecha>`).
3. Arrancar la API: aplica migraciones pendientes y comprueba las claves de B-01.
4. `make photos-check`; revisar `/api/v1/health/ready`.

Respeto del borrado: una copia anterior contiene cuentas eliminadas después. Antes de producción hay que decidir (con jurídico) la caducidad de las copias y el procedimiento para no reintroducir datos borrados al restaurar.

## Recuperación ante fallos
| Fallo | Qué pasa | Qué hacer |
|---|---|---|
| PostgreSQL caído | `/health/ready` 503; las rutas devuelven 500 sin datos del usuario | recuperar la BD; la API reconecta sola (`pool_pre_ping`) |
| Consulta o bloqueo colgado | se cancela a los 30 s / 10 s (`DB_*_MS`) | revisar logs (`error_type`) |
| Bucle de fondo fallando | sigue reintentando; `/health/ready` lo marca `failing`/`stale` | logs del bucle (solo tipo de excepción) |
| SMTP caído | el correo se pierde (tarea en memoria, A-09); la persona puede pedir reenvío | revisar `email delivery failed`; outbox persistente pendiente |
| Push (Expo) caído | entregas `failed` con reintentos y recibos | `make notifications-failures` / `notifications-retry` |
| Reinicio de la API | WebSockets se reconectan (app); límites de tasa en memoria se reinician | — |
| Clave de evasión perdida | la API no arranca si hay guardas vigentes con esa versión | restaurar la clave desde su copia segura; no hay otra vía |

## Limpieza de recursos temporales
- Subidas sin terminar y borrados diferidos de fotos: bucle de fotos (cada 300 s).
- Retención de identidad, moderación y conexiones: bucle de retención (`RETENTION_INTERVAL_SECONDS`, Fase 13); también por CLI (`make identity-purge`, `moderation-purge`, `connections-purge`).
- Guardas de B-01: purga en el bucle de `safety`.
- Notificaciones y reputación: sus propios bucles.

## Pendiente antes del lanzamiento (Fase 15, revisión final)

Estado: **no resuelto**; requiere decisiones de infraestructura y de conservación (no se toman aquí).

- **Cifrado de las copias.** Los scripts no cifran. Alternativas: (a) cifrado en el cliente con `age` o GPG y clave pública en el servidor, clave privada fuera de él; (b) cifrado del almacenamiento de destino (p. ej., un bucket con cifrado y KMS del proveedor); (c) servicio gestionado de PostgreSQL con copias cifradas. Recomendación técnica: (a) + (b), porque (b) solo no protege contra quien tenga acceso a la cuenta de almacenamiento. Pendiente: proveedor de alojamiento y custodia de claves.
- **Copia fuera del servidor y automatización.** Sin programar. Pendiente: destino, frecuencia, retención de las copias y alertas.
- **Eliminaciones y copias.** Una restauración devolvería datos de cuentas eliminadas después de la copia. Antes de lanzar hay que fijar la retención de las copias (la política de privacidad dice hoy «durante un tiempo», sin plazo) y un procedimiento para volver a aplicar, tras restaurar, las eliminaciones posteriores a la copia (p. ej., un registro de eliminaciones fuera de la BD, solo con ids). Pendiente de decisión jurídica sobre el plazo.
- **Simulacro de restauración** en otra máquina, con volumen real y tiempo medido.
