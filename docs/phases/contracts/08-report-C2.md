# Informe C2 — Panel de moderación (`apps/admin/**`)

## Archivos
`index.html`, `styles.css`, `README.md`, `js/{main,api,dom,ui,labels}.js`, `js/views/{overview,cases,case,account,appeals,photos,audit,stats}.js`, `tests/admin.e2e.mjs`, `tests/setup-e2e.sh`. Sin dependencias nuevas. Capturas (×2) en `docs/phases/screenshots/08/admin-*.png`.

## Implementado
SPA de módulos ES con `// @ts-check`, rutas por hash. Login web (`/auth/login` con `X-Cupii-Client: web`; token solo en memoria; refresh por cookie HttpOnly al recargar; logout). `/admin/me` filtra secciones. Resumen, cola con filtros y cursor, detalle (denuncias seudónimas, perfil mínimo, evidencias bajo demanda, historial, notas, asignar, transiciones con `expectedVersion`, aplicar medida con `<dialog>` de confirmación, revocar con motivo), cuenta (solo enlace/id), apelaciones (resolver con confirmación), cola de fotos, auditoría, estadísticas (tablas; denuncias/infracciones/medidas separadas). Fotos solo con «Mostrar foto» (fetch con Authorization → blob, aviso extra si sensible/restringido). Manejo de 401 (refresh → login), 403 `admin_forbidden` (también ante rol revocado a mitad de sesión), `reauthentication_required`, 503 MFA, 409. Solo `textContent`/`createElement`; sin `innerHTML`/`eval`/storage (comprobado con grep).

## Resultados reales
- `tsc --noEmit --allowJs --checkJs …`: limpio.
- E2E Chromium 158 contra uvicorn real + PostgreSQL `cupid_e2e8c2` (cuentas sintéticas, `setup-e2e.sh`): **25 correctos, 0 fallos**. Cubre CSP/cabeceras, login y error, sin rol ⇒ «Sin acceso», token no en storage, recarga con sesión, cola/filtros/restringidos, detalle, asignar, transición, nota, medida (cancelar y confirmar), apelación del sujeto por API de usuario, resolución (misma persona ⇒ `reviewer_conflict`; otra supervisora ⇒ estimada), revocación de medida, auditoría, estadísticas, moderadora (sin Auditoría/Estadísticas/restringidos), **revocar rol ⇒ pierde acceso**, logout, viewport móvil sin desborde, 0 violaciones CSP.
- WebKit no está instalado en el contenedor: no probado. No probado en dispositivo/navegadores reales distintos de Chromium.
- Simulados con `page.route` (no API real): foto en la cola (no hay fotos en los datos sintéticos), 403 `reauthentication_required`, 409 y 503 MFA.
- Ejecuciones repetidas sobre la misma base fallan (estado acumulado): recrear con `setup-e2e.sh` antes de cada ejecución.

## Hallazgos / pendientes
- No toqué `apps/api`. Sin fallos de la API detectados. Observación: `EvidenceSummaryOut` no indica `hasPhoto`; el panel lo conoce al abrir la evidencia. La foto de evidencia solo se pudo probar vía mock (sin fotos reales en el escenario).
- Los avisos 403 genéricos del servidor se muestran traducidos por código; códigos no mapeados muestran el `detail` en inglés.
