# Panel de moderación de cupii (`apps/admin`)

SPA estática sin dependencias ni paso de compilación: `index.html` + módulos ES (`js/`) + `styles.css`.
La API la sirve en `/admin/` (mismo origen que `/api/v1`) con CSP estricta (`script-src 'self'`, `style-src 'self'`, `img-src 'self' blob:`), `no-store` y `X-Frame-Options: DENY`. Solo con `ADMIN_PANEL_ENABLED` (por defecto, solo en development/test). Ruta configurable con `ADMIN_PANEL_DIR`.

## Uso en local
1. Conceder rol (solo por CLI): `make admin-grant ID=<accountId> ROLE=supervisor` (o `moderator`, `admin`).
2. Arrancar la API (`make api`) y abrir `http://127.0.0.1:8000/admin/` (`make admin-panel` imprime la URL). El origen debe estar en `CORS_ORIGINS` (el login web comprueba `Origin` y la cabecera `X-Cupii-Client: web`).
3. Iniciar sesión con correo y contraseña. El token de acceso vive solo en memoria; el refresh va en cookie HttpOnly del mismo origen (recargar mantiene la sesión).

## Secciones
Resumen · Casos (filtros, cursor) y detalle (denuncias seudónimas, evidencias, fotos bajo demanda, medidas con confirmación, notas, transiciones con `expectedVersion`) · Apelaciones · Fotos (cola de revisión) · Cuenta (solo por enlace o id) · Auditoría · Estadísticas. Cada sección aparece solo si el rol tiene el permiso.

## Reglas de seguridad del código
Solo `textContent`/`createElement` (nunca `innerHTML`), sin `eval`, sin almacenamiento de tokens, sin exportaciones, sin scripts ni estilos en línea. 403 `admin_forbidden` ⇒ pantalla «Sin acceso»; 403 `reauthentication_required` ⇒ botón para volver a iniciar sesión; 409 ⇒ recargar; 403 `admin_mfa_required` ⇒ pantalla de código (TOTP o recuperación); `admin_mfa_not_enrolled` ⇒ «Sin acceso» (alta solo por CLI, ADR 0034). El contenido de casos de explotación infantil nunca se muestra (`evidence_withheld`).

## Pruebas
- Tipos: `apps/mobile/node_modules/.bin/tsc --noEmit --allowJs --checkJs --target es2022 --module es2022 --lib es2022,dom apps/admin/js/*.js`
- E2E real (Playwright + uvicorn + PostgreSQL `cupid_e2e8c2`, datos sintéticos): `SYNTHETIC_PASSWORD=<clave inventada> apps/admin/tests/setup-e2e.sh` (recrea la base) y luego, con la misma variable exportada, `node apps/admin/tests/admin.e2e.mjs`. Capturas en `docs/phases/screenshots/08/admin-*.png`. Hay que recrear la base antes de cada ejecución.
