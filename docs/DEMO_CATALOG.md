# Catálogo de demo (cupii)

Catálogo de **24 identidades completamente ficticias** que alimentan los repositorios mock de desarrollo. Código en `apps/mobile/src/data/mock/catalog/` (`identities.ts`, `scenarios.ts`), fotos planificadas en `apps/mobile/assets/demo-photos/manifest.json` (prompts, `appearance`, procedencia y reglas: no se duplican aquí).

## Reglas

- Todo es ficticio: ninguna persona, foto o historia corresponde a alguien real; nada de celebridades ni parecidos.
- Todo va etiquetado (`isSynthetic: true`, textos «Demo» / «Perfil ficticio» en la interfaz).
- Solo desarrollo. En producción los datos mock están prohibidos: `parseEnv` rechaza `EXPO_PUBLIC_DATA_SOURCE=mock` con `EXPO_PUBLIC_APP_ENV=production` y `createMockRepositories` lanza además un error propio (guard defensivo).
- Solo el nombre de pila (sin apellidos); adultas (22-58 años).
- Los datos de elegibilidad (`gender`, `interestedIn`, `ageRange`, `maxDistanceKm`) y la `persona` son internos y nunca forman parte de `PublicProfile`.
- Las pantallas no importan `@/data/mock`; solo `src/data`, las pruebas y `src/test` lo hacen (lo verifica `isolation.test.ts`).

## Identidades

| id      | Nombre  | Edad | Ciudad                     | Profesión                         | Intención                  | Pares           |
| ------- | ------- | ---- | -------------------------- | --------------------------------- | -------------------------- | --------------- |
| diego   | Diego   | 33   | Madrid (Lavapiés)          | Cocinero                          | Estable, sin prisa         | pair-14         |
| nuria   | Nuria   | 29   | Madrid (Malasaña)          | Fisioterapeuta                    | Relación estable           | pair-5, pair-14 |
| javier  | Javier  | 36   | Madrid (Chamberí)          | Archivero                         | Relación estable           | pair-5          |
| marina  | Marina  | 34   | Madrid (Carabanchel)       | Ingeniera de caminos              | Algo casual, abierto a más | pair-6          |
| adrian  | Adrián  | 41   | Madrid (Arganzuela)        | Arquitecto técnico                | Estable, sin prisa         | pair-7          |
| lorena  | Lorena  | 27   | Madrid (Lavapiés)          | Ilustradora freelance             | Primero amistad            | pair-6, pair-10 |
| noa     | Noa     | 31   | Madrid (Usera)             | Fotografía de producto freelance  | Primero amistad            | pair-10         |
| ismael  | Ismael  | 38   | Getafe                     | Profesor de secundaria            | Estable, sin prisa         | pair-7          |
| julia   | Júlia   | 28   | Barcelona (Gràcia)         | Periodista cultural               | Estable, sin prisa         | pair-3          |
| pau     | Pau     | 30   | Barcelona (Poblenou)       | Técnico de iluminación en teatros | Estable, sin prisa         | pair-3, pair-11 |
| samir   | Samir   | 22   | Badalona                   | Estudiante de Informática         | Algo casual, abierto a más | pair-11         |
| lucia   | Lucía   | 29   | Valencia (Ruzafa)          | Diseñadora de producto            | Estable, sin prisa         | pair-1          |
| hugo    | Hugo    | 31   | Valencia (Benimaclet)      | Cocinero                          | Estable, sin prisa         | pair-1, pair-9  |
| vera    | Vera    | 40   | Valencia (El Cabanyal)     | Veterinaria                       | Aún lo estoy descubriendo  | pair-9          |
| rocio   | Rocío   | 25   | Sevilla (Triana)           | Bailaora y profesora de baile     | Relación estable           | pair-4          |
| alvaro  | Álvaro  | 27   | Sevilla (Nervión)          | Fisioterapeuta deportivo          | Relación estable           | pair-4          |
| mateo   | Mateo   | 32   | Bilbao (Deusto)            | Ingeniero de sonido               | Relación estable           | pair-2          |
| unai    | Unai    | 34   | Bilbao (Indautxu)          | Barista y tostador de café        | Relación estable           | pair-2          |
| candela | Candela | 33   | Málaga (Teatinos)          | Instructora de buceo              | Algo casual, abierto a más | pair-8          |
| rafa    | Rafa    | 37   | Málaga (El Palo)           | Camarero y guía de rutas en kayak | Algo casual, abierto a más | pair-8          |
| marta   | Marta   | 54   | Zaragoza (Delicias)        | Profesora de instituto            | Relación estable           | pair-12         |
| jorge   | Jorge   | 58   | Zaragoza (Casco Histórico) | Carpintero y restaurador          | Relación estable           | pair-12         |
| toni    | Toni    | 46   | Palma (Santa Catalina)     | Patrón de embarcaciones           | Estable, sin prisa         | pair-13         |
| aina    | Aina    | 43   | Palma (Son Espanyolet)     | Restauradora de muebles           | Estable, sin prisa         | pair-13         |

Usuaria demo: **Ana**, 30, Madrid, «Estable, sin prisa»; interesada (interno) en hombres y mujeres. «Para ti» propone 6 identidades del área de Madrid elegibles con Ana (diego, nuria, javier, marina, adrian, lorena), con apoyo comunitario simulado y variado; la lista se ordena por apoyo. Los motivos salen de `reasonsForRecommendation`, nunca de frases escritas a mano.

## Pares (modo Cupido)

Cada par es mutuamente elegible (género, edad y distancia dentro de las preferencias de ambas personas) y cada identidad aparece como máximo en 2 pares. `sharedInterests` es la intersección real y `affinityHints` solo contiene frases derivadas de los datos.

| Par     | Personas        | Km  | Intereses comunes | Escenario                                    |
| ------- | --------------- | --- | ----------------- | -------------------------------------------- |
| pair-1  | Lucía · Hugo    | 4   | 4                 | many_affinities                              |
| pair-2  | Mateo · Unai    | 3   | 4                 | many_affinities, same_gender                 |
| pair-3  | Júlia · Pau     | 5   | 4                 | many_affinities                              |
| pair-4  | Rocío · Álvaro  | 3   | 1                 | complementary                                |
| pair-5  | Nuria · Javier  | 5   | 1                 | complementary                                |
| pair-6  | Lorena · Marina | 6   | 0                 | same_gender, different_goals, few_affinities |
| pair-7  | Adrián · Ismael | 13  | 2                 | same_gender, nearby_city, moderate           |
| pair-8  | Candela · Rafa  | 5   | 4                 | casual_both, many_affinities                 |
| pair-9  | Vera · Hugo     | 5   | 0                 | different_goals, few_affinities              |
| pair-10 | Noa · Lorena    | 4   | 3                 | many_affinities                              |
| pair-11 | Samir · Pau     | 10  | 1                 | nearby_city, different_goals, few_affinities |
| pair-12 | Marta · Jorge   | 4   | 4                 | many_affinities                              |
| pair-13 | Toni · Aina     | 3   | 1                 | complementary                                |
| pair-14 | Diego · Nuria   | 4   | 2                 | moderate                                     |

Etiquetas internas (`pairScenarios`): `many_affinities` (≥3 intereses comunes), `complementary` (≤2 comunes, misma intención), `different_goals`, `few_affinities` (≤1 común), `nearby_city` (ciudades distintas cercanas), `same_gender`, `casual_both` (ambas «Algo casual») y `moderate`. Las pruebas comprueban que cada etiqueta coincide con los datos.

## Generar las fotos sin coste

1. Usa una herramienta **local** con pesos abiertos y **licencia que permita uso comercial**. Comprueba la licencia del modelo concreto (no la de la herramienta) y anótala en `provenance.modelLicense`.
2. Coherencia facial: usa siempre la descripción `appearance` de la identidad más el `prompt` de cada foto, con una semilla fija o una imagen de referencia facial por identidad (generada por ti, nunca de una persona real).
3. Revisión humana antes de aceptar cada imagen: descarta parecidos con personas reales o celebridades, manos y fondos con artefactos, texto ilegible y cualquier rasgo que no encaje con la identidad.

## Especificación técnica

JPEG (o WebP) 4:5, **1080×1350**, calidad ~80, **≤ 300 KB**, sRGB, sin metadatos EXIF/GPS. 2-4 fotos por identidad; la primera es la principal.

## Registrar las fotos

1. Copia cada imagen a `apps/mobile/assets/demo-photos/<id>/<n>.jpg` (el nombre debe coincidir con `file` del manifiesto).
2. En `manifest.json` rellena `provenance` (`tool`, `model`, `modelLicense`, `generatedAt`, `seed`, `editedBy`) y pon `status: "generated"`.
3. Desde `apps/mobile`: `npm run demo-photos:sync`. Valida extensión y tamaño y regenera `src/data/mock/photos.generated.ts` solo con los archivos existentes.
4. `node scripts/sync-demo-photos.mjs --check` (y `photos.test.ts` en jest) falla si el archivo generado no está sincronizado o hay fotos en disco sin registrar.

Mientras no haya fotos, `photos` queda vacío y la interfaz usa los retratos ilustrados (`portraits`) como respaldo.
