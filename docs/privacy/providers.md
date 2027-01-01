# Proveedores y destinatarios externos

> **No hay ningún proveedor contratado ni ningún contrato de encargo del tratamiento (DPA) firmado.** No asumir ubicaciones ni transferencias: verificar al contratar. Fuentes: `core/config.py`, `docs/AUTH_PROVIDERS.md`, `apps/mobile/package.json`.

| Función | Estado | Datos que recibiría | Finalidad | Ubicación / transferencias | DPA | Configuración de privacidad | Conservación | Riesgos |
|---|---|---|---|---|---|---|---|---|
| Alojamiento | **No contratado** (desarrollo en servidor propio, `127.0.0.1` + Tailscale) | Todo | Ejecutar la API | PENDIENTE (preferible EEE) | Ninguno | TLS, cifrado de disco: PENDIENTE | PENDIENTE | Acceso del operador |
| Base de datos (PostgreSQL) | Autoalojada en desarrollo | Todo | Persistencia | Ídem | Ninguno | Cifrado en reposo PENDIENTE | Ver conservación | Superusuario ve todo |
| Almacenamiento de fotos | **Sistema de ficheros local**; S3 u otro no contratado | Fotos | Servir fotos | Ídem | Ninguno | Sin EXIF/GPS; URL firmadas | Ver conservación | Copias, permisos |
| Correo SMTP | **No contratado** (Mailpit solo local) | Dirección, códigos, avisos de cuenta | Verificación y recuperación | PENDIENTE | Ninguno | TLS obligatorio fuera de desarrollo; remitente verificado | La del proveedor | Rebotes sin tratar |
| SMS | Puerto `SmsSender`; `disabled` por defecto. Adaptador Twilio escrito; **no contratado** (una cuenta de prueba no sirve, error 572006) | Número y texto con código | Acceso por teléfono | Probablemente fuera del EEE (a verificar) | Ninguno | Regiones permitidas, topes | La del proveedor | Coste, fraude de bombeo, transferencias |
| Apple / Google (acceso) | Código presente, **oculto** en la app; sin credenciales | `id_token` (sujeto, correo) | Inicio de sesión | Fuera del EEE posible | Condiciones del proveedor (a revisar) | Sin vinculación por correo | — | Reevaluar antes de mostrar |
| Push (Expo, con APNs/FCM) | `PUSH_PROVIDER=disabled`; sin EAS ni APNs/FCM | Token, texto genérico (o nombre de pila en «detallado»), ids de destino | Avisos | EE. UU. probable (a verificar) | Ninguno | Texto de mensajes nunca se envía | La del proveedor | Metadatos de uso de app de citas en la pantalla de bloqueo |
| IA de texto (Anthropic) | Puerto con adaptador; **`LLM_ENABLED=false`** | Nombre de pila, bio (contactos ocultados), profesión, intereses de dos personas | Frase de Cupido | Fuera del EEE probable (a verificar) | Ninguno | Sin logs de prompts; tope diario | La de sus condiciones (sin verificar) | Apple 5.1.2(i): permiso previo; datos sensibles en bio |
| Contraseñas filtradas (Have I Been Pwned, *range API*) | Adaptador presente; `BREACHED_PASSWORD_CHECK_ENABLED=false` | Solo los primeros caracteres del hash SHA-1 (k-anonimato) | Rechazar contraseñas conocidas | Fuera del EEE posible (a verificar) | — | — | — | Informar si se activa |
| Moderación automática | **Ninguno**; puerto `ContentScanner` `disabled` (`fake` solo en pruebas) | — | — | — | — | Requiere autorización, DPA y EIPD | — | Ver ADR 0035 |
| Analítica / publicidad / *crash reporting* | **Ninguno** (sin SDK en `package.json`; fuentes empaquetadas) | — | — | — | — | — | — | Verificar el binario final (Expo) |
| Monitorización | **Ninguna** | — | — | — | — | — | — | Sin alertas de incidentes |
| Compilación/tiendas (EAS, App Store, Google Play) | No contratado | Código; datos de las tiendas | Distribución | Fuera del EEE | Condiciones de tienda | — | — | Declaraciones de privacidad |

Antes de activar cualquiera: contrato (art. 28), registro de actividades, garantías de transferencia (arts. 44-49), actualizar la política de privacidad y la EIPD.
