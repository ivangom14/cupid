# ADR 0036: Derechos de privacidad, páginas públicas, contactos y eliminación de cuentas desde la web

- Estado: aceptada (Fase 15, 2026-12-31), **pendiente de validación del propietario y de revisión jurídica** (textos, plazos, bases jurídicas).
- Relacionadas: [0013](0013-identidad-integrada-en-el-backend.md), [0028](0028-endurecimiento-y-guarda-contra-evasion-de-suspensiones.md), [0033](0033-telefono-y-vinculacion-de-metodos.md). Inventario y conservación: [docs/privacy/](../privacy/README.md).

## Contexto
Google Play exige una vía **web** para solicitar la eliminación de la cuenta; el RGPD reconoce acceso y portabilidad (no existía exportación); el usuario no podía consultar su historial de consentimientos; no había ningún canal de contacto publicado; los textos legales eran una línea; y un menor rechazado podía reintentar al instante con otra fecha.

## Decisión
1. **Módulo `privacy`** (último de la cadena; nadie lo importa): `POST /account/data-export` devuelve un JSON (`export-1`) con lo que cada módulo expone en `application/privacy_facts.py`. Solo datos del solicitante: nunca ids de cuenta, correos ni mensajes de otras personas, denuncias sobre él, notas de moderación, puntuaciones internas ni claves de almacenamiento. Misma confirmación que la eliminación y 3 exportaciones/24 h.
2. **Historial de consentimientos** (`GET /account/consents/history`) con el **contexto** de cada cambio (`sign_up`, `account_settings`, `password_reset`, `support`, `system`).
3. **Contactos** configurables (`CONTACT_SAFETY_EMAIL`, `CONTACT_PRIVACY_EMAIL`, `CONTACT_CHILD_SAFETY_EMAIL`, `CONTACT_SUPPORT_URL`), servidos en `GET /legal/contacts` y mostrados en la app y en las páginas públicas. **Nunca se inventan**: vacíos ⇒ «canal pendiente de configurar»; producción no arranca sin los de seguridad y privacidad.
4. **Páginas públicas estáticas** servidas por la API desde `apps/public-web/` (CSP estricta, sin recursos de terceros ni analítica): `/legal/privacidad/`, `/legal/terminos/`, `/legal/normas/`, `/legal/seguridad-infantil/` (normas de seguridad infantil de Google Play) y `/cuenta/eliminar/`. URL estables bajo el dominio de la API (dominio definitivo **pendiente**).
5. **Eliminación desde la web**: código de un solo uso por correo o SMS (`delete_account`), respuesta idéntica exista o no la cuenta, mismos límites y presupuestos de fallos que el resto de códigos; la confirmación ejecuta **el mismo** núcleo de `delete_account` que la app (oyentes, guarda contra evasión, revocación de sesiones). Pueden eliminarse también cuentas deshabilitadas o suspendidas (derecho de supresión); la guarda contra evasión se aplica igual.
6. **Recibos de eliminación** (`account_deletion_receipts`): solo el SHA-256 de un token aleatorio entregado una vez, el canal y las fechas; estado calculado en vivo (`completed` / `storage_pending`; las fotos retenidas como evidencia **no** cuentan como pendientes, para no delatar un caso a su sujeto); se purgan a los 30 días.
7. **Edad**: un intento de declarar menos de 18 años bloquea nuevas declaraciones de esa cuenta (`age_declaration_locked`); la corrección de una fecha errónea solo la hace soporte por CLI auditada (`make identity-correct-birth-date`), y si la fecha corregida es de un menor la cuenta se deshabilita.

## Consecuencias
- La eliminación web depende de que el correo o el teléfono estén **verificados** y de un proveedor SMTP/SMS real (no contratados): hasta entonces la página funciona en desarrollo (Mailpit / fichero) pero no para usuarios reales.
- Una cuenta solo con Apple/Google (ocultos) no tiene vía web sin correo verificado: deberá eliminarse desde la app o por el contacto de privacidad.
- El bloqueo por edad se elude eliminando la cuenta y registrándose de nuevo (incluso con el mismo correo, que la eliminación libera) o con otro correo: riesgo residual documentado, sin guarda (no se conservan identificadores de quien no tiene una suspensión); la verificación de edad real sigue pendiente ([age-verification.md](../trust-safety/age-verification.md)).
