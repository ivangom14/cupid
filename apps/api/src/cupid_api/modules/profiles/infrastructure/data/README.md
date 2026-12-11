# Catálogo de municipios de España (`localities_es.csv`)

Municipios (código INE de 5 dígitos, nombre, provincia, población y centro aproximado) usados por
el selector de ciudad del perfil. Solo se guarda el municipio, nunca la posición exacta de nadie.

**Atribución.** Datos derivados de [GeoNames](https://www.geonames.org) (`ES.zip`, entidades de
código `ADM3`), publicados bajo licencia
[Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). Se han filtrado,
normalizado los nombres con artículo final (`Ballestero, El` → `El Ballestero`) y asignado la
provincia oficial a partir del código INE. La atribución debe mantenerse en la app o en su
documentación pública.

**Regenerar** (determinista; ordenado por código):

```
python3 infra/scripts/build-localities.py [--zip ES.zip]
```

**Cargar en la base de datos** (upsert idempotente; la migración `0003_profiles` ya lo hace):

```
python -m cupid_api.modules.profiles.cli localities-sync
```
