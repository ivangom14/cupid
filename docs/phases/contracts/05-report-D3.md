# Informe D3 — revisión de seguridad independiente de la Fase 5

Alcance: `modules/matchmaking/**`, `core/account_changes.py`, `core/config.py` (matchmaking), `profiles/application/matchmaking_facts.py`, cambios en profiles/photos/identity, migración 0005, y en la app `apiCupidRepository.ts`, `AssignmentScreen.tsx`, `useAssignmentDeck.ts`.
Pruebas nuevas: `apps/api/tests/security/phase5/test_matchmaking_security.py` (16 casos, PostgreSQL real).

## Hallazgos

| Id | Gravedad | Hallazgo | Corrección | Prueba |
|---|---|---|---|---|
| D3-01 | Media | Al eliminar la cuenta (fila tombstone, sin cascada FK) quedaban en matchmaking las parejas `(account_low, account_high, score, bucket)` y las asignaciones `cupid_account_id` de la persona: su id seguía enlazado a terceros. | `MatchmakingLifecycle.on_account_deleted` borra (respetando el orden de bloqueos candidatos→parejas) asignaciones del Cupido, parejas donde participa, exposición y marca sintética; recuenta las parejas activas de las contrapartes. `sync.py` | `test_account_deletion_leaves_no_matchmaking_rows_of_the_person` (falla sin el arreglo); `test_hub` actualizado (antes fijaba «invalidated»/«withdrawn») |
| D3-02 | Baja | `/media/assignments/...` (sin autenticación) hacía 3-4 consultas a BD antes de cualquier comprobación barata: amplificación de carga con firmas basura. | Rechazo previo sin BD de firma mal formada (no 64 hex) y `exp` fuera de ventana (`signer.in_window`). `serving.py`, `media.py` | `test_malformed_or_out_of_window_signatures_never_touch_the_database` (cuenta sentencias SQL: 0) |
| D3-03 | Baja-media | Una URL de foto de asignación seguía sirviendo (hasta su caducidad, ≤ 15 min) tras deshabilitar la cuenta del **Cupido** (solo se comprobaba la cuenta del miembro de la pareja). | `serve_assignment_photo` exige cuenta activa del Cupido y del miembro. `serving.py` | `test_a_disabled_cupid_keeps_no_working_photo_urls` |
| D3-04 | Baja (funcional/privacidad de sesión) | La app cachea la lista con `staleTime: Infinity`; las URL firmadas caducan antes (≤ 15 min) que la asignación (30 min): fotos rotas en la pareja de reserva y URL viejas retenidas. | `useAssignmentDeck`: renueva la lista (GET, sin efectos) 60 s antes de que caduque la firma más próxima (mín. 10 s entre renovaciones, solo con la pestaña activa). | Jest `renews the signed photo URLs before they expire` en `AssignmentScreen.test.tsx` |

## Verificado sin hallazgo (con prueba o ya cubierto)

- BOLA/enumeración: asignación ajena y desconocida ⇒ mismo 404 (código, título, detalle) en GET/view/preview-skip; la identidad solo sale del token (`tests/matchmaking/test_api.py`). Los ids inválidos dan 422 con independencia del estado.
- Medios: manipulación de slot/position/variant/exp/sig ⇒ 404 idéntico; clave HMAC derivada distinta de `/media/photos`; la firma liga el id de foto (foto reemplazada ⇒ URL muerta); cierra al expirar, soltar, invalidar, borrar foto, deshabilitar miembro (`test_media.py`) y, nuevo, retirar el consentimiento (`test_consent_withdrawal_stops_the_photos_and_erases_sensitive_index_data`: fila de índice borrada, pareja invalidada, URLs 404, asignación 410).
- Claves JSON ⊆ lista blanca y ningún log (DEBUG) contiene ids de cuenta/foto, fechas de nacimiento ni nombres (`test_response_keys_are_exactly_the_public_projection_and_logs_stay_clean`).
- Cuerpos: `want` fuera de 1..5 o campos extra ⇒ 422 sin crear nada; view repetido cuenta una vez (pareja y exposición).
- Producción: `preview-skip` 403 y `previewNavigation=false`; `MATCHMAKING_PREVIEW_NAVIGATION` activado en producción falla al arrancar; cuentas sintéticas fuera del índice (`test_preview_navigation_is_impossible_in_production`, `test_synthetic_accounts_never_enter_the_index_in_production`).
- Generación: la reposición bajo demanda no espera a otro generador (try-lock; `test_on_demand_generation_never_waits_for_another_generator`), POST 20/min por cuenta, ventana `selection_window` y `scan_budget_rows` acotados, `_pairs_of` con LIMIT.
- Carreras: top-ups concurrentes de varios Cupidos + invalidaciones concurrentes no dejan asignaciones abiertas sobre parejas inactivas/revisión vieja ni al Cupido dentro de su pareja; topes por Cupido y por pareja se respetan (`test_concurrent_top_ups_and_invalidations_...`). Autoevaluación imposible, también si el Cupido pasa a buscar pareja tras ser asignado (`test_a_cupid_who_starts_seeking_...`).
- App: caché de TanStack vaciada al cambiar de ámbito (`ScopedProviders`), repositorio con `dispose` (nada resuelve tras cerrar sesión), ids codificados en ruta, ningún `data/mock` en la pantalla.

## Riesgos residuales (sin cambio, a decidir)

1. `confirm_view` lo declara el cliente: un Cupido malicioso puede «ver» sin evaluar y consumir plazas (hasta 3 parejas por 30 min por cuenta). La Fase 6 (votos reales) debe atarlo al voto.
2. `invalidate_pairs` no devuelve plazas (`assigned_count`, exposición) de asignaciones no vistas; una pareja reabierta tras invalidar cuenta dos veces. Efecto: agotamiento prematuro de topes, no fuga de datos.
3. Deshabilitar por CLI no publica en el hub (documentado en el contrato): la cubren la revalidación en vivo y, ahora, la comprobación de cuenta en medios.
4. Volver a ser visible (`refresh_candidate` tras borrar la fila) reinicia `joined_at` (bonus de «perfil nuevo» manipulable alternando el rol): bajo impacto.
5. Las URL firmadas viajan en query y pueden aparecer en logs de acceso de un proxy; son credenciales portadoras de vida corta (≤ 15 min, acotadas a la asignación); igual que `/media/photos`.

## Validación real (automatizada, PostgreSQL real; sin dispositivo ni emulador)

- `ruff check`, `ruff format --check`, `mypy src tests`: limpio.
- `uv run pytest -q`: 1142 passed (suite completa). `tests/matchmaking tests/security`: verde.
- App: `npm run lint`, `npm run typecheck`: limpios; `npm test -- --ci`: 78 suites, 869 tests verdes.
- Los 3 hallazgos de API se verificaron en rojo revirtiendo temporalmente el arreglo. No se cambiaron esquemas ni contratos.
