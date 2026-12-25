# Fase 12 · Informe del subagente A (backend)

Estado: **implementado y probado automáticamente** (PostgreSQL real, proveedor `fake` y
`httpx.MockTransport`). No se ha enviado ningún push real ni se ha hablado con Expo. Sin commit.

## Archivos
Nuevos, en `apps/api/`:
- `migrations/versions/0012_notifications.py` (seis tablas y cursores al final de cada origen).
- `src/cupid_api/modules/notifications/`: `infrastructure/{models,expo,fake}.py`,
  `application/{capture,cursors,preference_store,processing,dispatch,maintenance,runner,lifecycle,
  operator}.py`, `application/service.py` (implementado), `bootstrap.py`, `cli.py`.
- `application/notification_facts.py` en `identity`, `connections`, `chat`, `reputation` y
  `moderation`.
- `tests/notifications/db/` (85 pruebas).

Modificados: `migrations/env.py` (import de los modelos), `reputation/domain/vocabulary.py`
(`LEVEL_NAMES`), `pyproject.toml` y `uv.lock` (`httpx` pasa a ejecución; ninguna otra dependencia),
`.env.example`, `/Makefile` (`notifications-process|stats|failures|retry|purge`) y
`contracts/openapi.json` + `api.generated.ts` (regenerados con `make contracts`).

## Para el orquestador y el subagente móvil
- **Contratos:** no he cambiado esquemas. Los contratos estaban desfasados respecto a
  `application/errors.py` (modificado después de generarlos): al regenerar solo desaparece
  `too_many_devices`. `apps/mobile/src/data/api/apiNotificationsRepository.ts` todavía lo lista;
  hay que quitarlo y pasar `tsc`.
- **Android:** según la documentación de Expo, si el `channelId` no existe en el dispositivo la
  notificación no se muestra. El servidor envía como `channelId` el valor de la categoría.

## Desviaciones respecto al contrato
- `down_revision = "0011"` (el id real; el contrato decía `0011_rewards`).
- `notification_cursors` tiene además `floor_position` y `floor_at` (suelo de la ventana de solape).
- Los eventos de nivel e insignia no se purgan (mantienen la deduplicación de por vida).
- El hecho de chat no lee el lado emisor para notificar al autor: solo el destinatario.
- El ranking avisa solo al **entrar** en el top 3 respecto a la ejecución anterior.
- Expo: `MessageRateExceeded` es temporal; un `PUSH_TOO_MANY_EXPERIENCE_IDS` reenvía de uno en uno.
- Si la entrega agrupable está en `processing`, el evento se aplaza 5 s sin gastar intento.

## Resultados reales (2026-12-25, UTC)
- `pytest tests/notifications`: **132 passed** (47 de dominio, 85 con base de datos o adaptador).
  Después endurecí una aserción en `test_capture.py` y repetí ese fichero.
- `pytest tests/test_migrations.py test_openapi.py test_config.py identity connections chat
  reputation moderation safety security`: **1425 passed**, 50 min.
- `ruff check`, `ruff format --check`: limpios. `mypy src tests`: sin errores (621 ficheros).
- `alembic upgrade head` + `alembic check` en `cupid_mig12`: sin deriva.
- `make contracts-check`: al día.

No ejecutado: el resto de la suite de la API (perfiles, fotos, matchmaking, evaluaciones) ni nada
de la app móvil.

## Pendiente
- Validación real de push (credenciales de Expo/APNs/FCM, dispositivo físico, proyecto EAS).
- Sin prueba específica: límites de frecuencia de las rutas, dos capturas simultáneas y
  conservación de datos propios de la Fase 11 al migrar (la prueba de migración comprueba cuentas).
- Una sola instancia del bucle como diseño probado; la concurrencia cubierta es la del procesado.
- La base `cupid_mig12` queda creada en el PostgreSQL local; se puede borrar.
