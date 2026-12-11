# ADR 0014 — Almacenamiento y entrega de fotos de perfil

- Estado: aceptada (Fase 4A, 2026-12-10)
- Relacionadas: [0004](0004-postgresql-fuente-de-verdad.md), [0012](0012-recorte-como-metadatos-y-parche-de-react-native-web.md), [0013](0013-identidad-integrada-en-el-backend.md)

## Contexto

La Fase 4 guarda fotos reales en el servidor. Requisitos del propietario: nada de binarios en PostgreSQL, todo ejecutable en su servidor Ubuntu sin contratar servicios, ficheros que sobrevivan a reinicios, sin directorios públicos, eliminación fiable y una interfaz que permita cambiar de almacenamiento sin tocar dominio ni pantallas.

## Alternativas

| Criterio | A. Ficheros locales en volumen persistente | B. Compatible con S3 autohospedado (MinIO u otro) |
|---|---|---|
| Coste y operación | Ninguno extra: un directorio/volumen | Un servicio más que actualizar, vigilar y respaldar; consola y credenciales propias |
| Licencia | — | MinIO: AGPL-3.0 y su distribución comunitaria ha reducido funciones y publicación de binarios; alternativas (Garage, SeaweedFS) menos conocidas |
| Escalado | Una sola instancia de API (o volumen compartido) | Varias instancias, CDN y URL prefirmadas nativas |
| Desarrollo y pruebas | Trivial (`tmp_path`) | Requiere el servicio en CI y en local |
| Coherencia con la BD | Igual en ambos: dos sistemas sin transacción común ⇒ estados explícitos + mantenimiento | Igual |

## Decisión

1. **Alternativa A ahora**, detrás del puerto `ObjectStorage` (`modules/photos/application/ports.py`) con el adaptador `LocalFileStorage`. Un adaptador S3 (cualquier proveedor o autohospedado) se añadirá cuando haya más de una instancia de API o se quiera CDN; dominio, API y app no cambian. La ruta `ROADMAP` anterior («MinIO en Compose») queda sustituida: su coste operativo no se justifica con una sola instancia.
2. **Ubicación:** `MEDIA_ROOT` (local: `apps/api/var/media`, ignorado por Git; Docker: volumen `cupii_media`). Rutas `photos/<2 hex>/<clave>/<variante>.webp` con claves aleatorias de 128 bits generadas por el servidor; nunca nombres ni datos del usuario. Escritura atómica (temporal + `fsync` + `rename`), permisos 0700/0600. El directorio **nunca** se sirve directamente.
3. **Procesado** con Pillow (mantenida, licencia HPND): validación por contenido, límites de tamaño/dimensiones/píxeles/proporción, orientación EXIF aplicada, **sin metadatos** (EXIF/GPS eliminados al recodificar), variantes `full` (≤ 2048 px) y `thumb` (≤ 512 px) en WebP **sin recortar**: el encuadre sigue siendo un metadato normalizado sobre la imagen completa (ADR 0012), así no hay doble recorte y se puede reencuadrar. El original subido no se conserva. **HEIC/HEIF no se acepta en el servidor**: iOS y Safari entregan JPEG al elegir (la app pide la representación compatible); decodificar HEIC exigiría `pillow-heif`/libheif (códecs con licencias y superficie de ataque adicionales). Se rechaza con un mensaje claro.
4. **Subida en dos pasos**: reserva idempotente (`clientUploadId`) que aparta un hueco bajo un bloqueo consultivo por cuenta (límite de 6 garantizado con subidas simultáneas desde varios dispositivos) + cuerpo binario leído en *streaming* con corte. La sustituta no elimina la anterior hasta estar lista.
5. **Entrega:** URL firmadas HMAC-SHA-256 (`photoId|variant|exp`, clave propia derivada del secreto de tokens o `MEDIA_URL_SECRET`), con caducidad alineada a intervalos (6 h por defecto) para que sean cacheables, **y** comprobación en BD en cada petición (foto lista, no eliminada, cuenta activa). Por eso eliminar una foto o la cuenta corta el acceso al instante aunque la URL no haya caducado. `Cache-Control: private`. En la Fase 4 solo el propietario recibe URL; las Fases 5–6 las emitirán en contextos autorizados (Cupido, «Para ti»).
6. **Coherencia y eliminación:** estados `pending_upload → processing → ready | failed`, `deleted` como lápida; borrado físico diferido (gracia corta) por un mantenimiento idempotente (bloqueo consultivo de PostgreSQL, bucle en la API y CLI) que también caduca reservas, elimina huérfanos y marca `failed` las filas sin fichero. Sin colas ni Redis.

## Consecuencias

- Una sola instancia de API (o un volumen compartido) hasta el adaptador S3. Copias de seguridad: `pg_dump` + copia del directorio, en ese orden; tras restaurar, la reconciliación marca las filas sin fichero.
- Revocación de URL ya emitidas: inmediata para fotos/cuentas eliminadas (comprobación en BD); una URL filtrada de una foto activa sirve hasta caducar (≤ 6 h + intervalo). Con CDN habrá que acortar la caducidad o usar invalidación.
- Evolución con volumen: adaptador S3 + URL prefirmadas del proveedor y CDN con caducidad corta; procesado en una cola de trabajos si la latencia de subida lo exige (hoy es síncrono en un hilo acotado); inventario del almacén en lugar de recorrer el árbol para los huérfanos.
- Moderación de fotos: el estado existe (`moderation_status`), sin proceso todavía (Fase 12). Sin reconocimiento facial ni inferencias.

## Anexo (2026-12-10, revisión de seguridad D de la Fase 4)

- **Límite de 6 en la reserva:** cuenta las fotos `ready` (también las nacidas por sustitución) y las reservas activas que no sustituyen a otra (F-07). La comprobación al finalizar sigue como red de seguridad.
- **Sustitución sin foto a la que sustituir:** si la foto reemplazada ya no está `ready` al finalizar (borrada o sustituida por otra subida concurrente), la subida termina en `failed` (`replaced_gone`) con 409 `upload_not_pending`; nunca se convierte en una foto extra (F-08).
- **Credenciales solo hacia la API:** el cliente móvil rechaza subir a una URL de otro origen aunque la indique una ruta (F-10).
