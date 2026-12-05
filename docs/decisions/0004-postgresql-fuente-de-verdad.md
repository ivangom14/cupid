# ADR 0004 — PostgreSQL (PostGIS) como fuente de verdad

**Decisión.** PostgreSQL 16 con la imagen `postgis/postgis` desde el inicio (la extensión se activará en la migración que la necesite, Fase 5). Integridad mediante restricciones, claves foráneas, índices y transacciones; migraciones versionadas con Alembic y convención de nombres de restricciones. Las pruebas usan una base PostgreSQL real (`cupid_test`), nunca SQLite. Redis, colas y otras bases de datos solo cuando una medición lo justifique.

**Consecuencias.** Las pruebas de backend requieren Docker (o PostgreSQL local). CI usa un servicio PostgreSQL/PostGIS. Evitar cambiar de imagen al introducir geolocalización.
