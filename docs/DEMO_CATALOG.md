# Catálogo de demo (cupii)

Catálogo de **27 identidades completamente ficticias** que alimentan los repositorios mock de desarrollo. Código en `apps/mobile/src/data/mock/catalog/` (`identities.ts`, `scenarios.ts`); fotos y su manifiesto en `apps/mobile/assets/demo-photos/manifest.json` (dimensiones, foco, `appearance`, procedencia, prompts de las pendientes y reglas: no se duplican aquí).

## Reglas

- Todo es ficticio: ninguna persona, foto o historia corresponde a alguien real; nada de celebridades ni parecidos.
- Todo va etiquetado (`isSynthetic: true`, textos «Demo» / «Perfil ficticio» en la interfaz).
- Solo desarrollo. En producción los datos mock están prohibidos: `parseEnv` rechaza `EXPO_PUBLIC_DATA_SOURCE=mock` con `EXPO_PUBLIC_APP_ENV=production` y `createMockRepositories` lanza además un error propio (guard defensivo).
- Solo el nombre de pila (sin apellidos); adultas (22-58 años). Una misma identidad es coherente con sus fotos (aspecto, edad aparente, aficiones).
- Los datos de elegibilidad (`gender`, `interestedIn`, `ageRange`, `maxDistanceKm`) y la `persona` son internos y nunca forman parte de `PublicProfile`.
- Las pantallas no importan `@/data/mock`; solo `src/data`, las pruebas y `src/test` lo hacen (lo verifica `isolation.test.ts`).

## Identidades

| id      | Nombre  | Edad | Ciudad                     | Profesión                         | Intención                  | Fotos |
| ------- | ------- | ---- | -------------------------- | --------------------------------- | -------------------------- | ----- |
| diego   | Diego   | 33   | Madrid (Lavapiés)          | Cocinero                          | Estable, sin prisa         | 3     |
| nuria   | Nuria   | 29   | Madrid (Malasaña)          | Fisioterapeuta                    | Relación estable           | 3     |
| javier  | Javier  | 42   | Madrid (Chamberí)          | Archivero                         | Relación estable           | 2     |
| marina  | Marina  | 34   | Madrid (Carabanchel)       | Ingeniera de caminos              | Algo casual, abierto a más | -     |
| adrian  | Adrián  | 41   | Madrid (Arganzuela)        | Arquitecto técnico                | Estable, sin prisa         | -     |
| lorena  | Lorena  | 27   | Madrid (Lavapiés)          | Ilustradora freelance             | Primero amistad            | -     |
| noa     | Noa     | 31   | Madrid (Usera)             | Fotografía de producto freelance  | Primero amistad            | -     |
| ismael  | Ismael  | 38   | Getafe                     | Profesor de secundaria            | Estable, sin prisa         | -     |
| irene   | Irene   | 28   | Madrid (Retiro)            | Logopeda                          | Estable, sin prisa         | 2     |
| marcos  | Marcos  | 33   | Madrid (Prosperidad)       | Analista de datos                 | Aún lo estoy descubriendo  | 2     |
| sara    | Sara    | 35   | Madrid (La Latina)         | Ceramista y profesora de taller   | Relación estable           | 2     |
| julia   | Júlia   | 28   | Barcelona (Gràcia)         | Periodista cultural               | Estable, sin prisa         | -     |
| pau     | Pau     | 30   | Barcelona (Poblenou)       | Técnico de iluminación en teatros | Estable, sin prisa         | -     |
| samir   | Samir   | 22   | Badalona                   | Estudiante de Informática         | Algo casual, abierto a más | -     |
| lucia   | Lucía   | 29   | Valencia (Ruzafa)          | Diseñadora de producto            | Estable, sin prisa         | 3     |
| hugo    | Hugo    | 31   | Valencia (Benimaclet)      | Cocinero                          | Estable, sin prisa         | 3     |
| vera    | Vera    | 40   | Valencia (El Cabanyal)     | Veterinaria                       | Aún lo estoy descubriendo  | -     |
| rocio   | Rocío   | 25   | Sevilla (Triana)           | Bailaora y profesora de baile     | Relación estable           | 3     |
| alvaro  | Álvaro  | 27   | Sevilla (Nervión)          | Fisioterapeuta deportivo          | Relación estable           | 3     |
| mateo   | Mateo   | 32   | Bilbao (Deusto)            | Ingeniero de sonido               | Relación estable           | -     |
| unai    | Unai    | 34   | Bilbao (Indautxu)          | Barista y tostador de café        | Relación estable           | -     |
| candela | Candela | 33   | Málaga (Teatinos)          | Instructora de buceo              | Algo casual, abierto a más | -     |
| rafa    | Rafa    | 37   | Málaga (El Palo)           | Camarero y guía de rutas en kayak | Algo casual, abierto a más | -     |
| marta   | Marta   | 54   | Zaragoza (Delicias)        | Profesora de instituto            | Relación estable           | -     |
| jorge   | Jorge   | 58   | Zaragoza (Casco Histórico) | Carpintero y restaurador          | Relación estable           | -     |
| toni    | Toni    | 46   | Palma (Santa Catalina)     | Patrón de embarcaciones           | Estable, sin prisa         | -     |
| aina    | Aina    | 43   | Palma (Son Espanyolet)     | Restauradora de muebles           | Estable, sin prisa         | -     |

Las pruebas (`photos.test.ts`) comprueban el recuento exacto de fotos por identidad.

Usuaria demo: **Ana**, 30, Madrid, «Estable, sin prisa»; interesada (interno) en hombres y mujeres. «Para ti» propone 8 identidades del área de Madrid elegibles con Ana (diego, nuria, javier, sara y marcos con fotos; marina, adrian y lorena ilustradas), con apoyo comunitario simulado y variado; la lista se ordena por apoyo. Los motivos salen de `reasonsForRecommendation`, nunca de frases escritas a mano.

## Pares (modo Cupido)

Cada par es mutuamente elegible (género, edad y distancia dentro de las preferencias de ambas personas) y cada identidad aparece como máximo en 2 pares. `sharedInterests` es la intersección real y `affinityHints` solo contiene frases derivadas de los datos. La elegibilidad no depende de tener fotos: solo el **orden** de la demo empieza por parejas con fotos en ambas personas (pares 1-7) y sigue con las ilustradas.

| Par     | Personas        | Km  | Intereses comunes | Fotos | Escenario                                    |
| ------- | --------------- | --- | ----------------- | ----- | -------------------------------------------- |
| pair-1  | Lucía · Hugo    | 4   | 4                 | 3 · 3 | many_affinities                              |
| pair-2  | Irene · Diego   | 4   | 3                 | 2 · 3 | many_affinities                              |
| pair-3  | Rocío · Álvaro  | 3   | 1                 | 3 · 3 | complementary, few_affinities                |
| pair-4  | Nuria · Javier  | 5   | 1                 | 3 · 2 | complementary, few_affinities                |
| pair-5  | Marcos · Sara   | 3   | 2                 | 2 · 2 | moderate                                     |
| pair-6  | Sara · Nuria    | 4   | 2                 | 2 · 3 | same_gender                                  |
| pair-7  | Irene · Marcos  | 5   | 1                 | 2 · 2 | different_goals, few_affinities              |
| pair-8  | Mateo · Unai    | 3   | 4                 | - · - | many_affinities, same_gender                 |
| pair-9  | Júlia · Pau     | 5   | 4                 | - · - | many_affinities                              |
| pair-10 | Lorena · Marina | 6   | 0                 | - · - | same_gender, different_goals, few_affinities |
| pair-11 | Adrián · Ismael | 13  | 2                 | - · - | same_gender, nearby_city, moderate           |
| pair-12 | Candela · Rafa  | 5   | 4                 | - · - | casual_both, many_affinities                 |
| pair-13 | Vera · Hugo     | 5   | 0                 | - · 3 | different_goals, few_affinities              |
| pair-14 | Noa · Lorena    | 4   | 3                 | - · - | many_affinities                              |
| pair-15 | Samir · Pau     | 10  | 1                 | - · - | nearby_city, different_goals, few_affinities |
| pair-16 | Marta · Jorge   | 4   | 4                 | - · - | many_affinities                              |
| pair-17 | Toni · Aina     | 3   | 1                 | - · - | complementary                                |

Etiquetas internas (`pairScenarios`): `many_affinities` (≥3 intereses comunes), `complementary` (≤2 comunes, misma intención), `different_goals`, `few_affinities` (≤1 común), `nearby_city` (ciudades distintas cercanas), `same_gender`, `casual_both` (ambas «Algo casual») y `moderate`. Las pruebas comprueban que cada etiqueta coincide con los datos.

## Fotos

**Procedencia:** 26 fotos sintéticas de personas 100 % ficticias, generadas con una herramienta de IA externa por el propietario del proyecto (modelo no indicado; **licencia del modelo pendiente de confirmar por el propietario**, anotada en `provenance`). Optimizadas a WebP (lado mayor 1280 px, calidad 68-80, ≤ 300 KB, sin metadatos EXIF). Solo desarrollo.

| Identidad | Fotos | Principal (01, vertical 3:4)              | Secundarias                                                         |
| --------- | ----- | ----------------------------------------- | ------------------------------------------------------------------- |
| alvaro    | 3     | Chaqueta verde en una plaza               | 02 bici de gravel (4:5 vertical) · 03 guitarra en casa (4:3 horiz.) |
| diego     | 3     | Chaqueta vaquera en una calle de ladrillo | 02 ruta en un pinar (4:5) · 03 cocinando (4:3)                      |
| hugo      | 3     | Sudadera beige en la calle                | 02 pádel (4:5) · 03 con su perro en el césped (4:3)                 |
| irene     | 2     | Chaqueta granate entre árboles en flor    | 02 patinando en línea (4:5)                                         |
| javier    | 2     | Camisa de lino en un patio con azulejos   | 02 paseo por la orilla de la playa (4:5)                            |
| lucia     | 3     | Camisa blanca en una terraza de ladrillo  | 02 cámara en un pueblo de piedra (4:5) · 03 tostada en casa (4:3)   |
| marcos    | 2     | Camisa de cuadros en una terraza          | 02 pizza casera (4:3 horizontal)                                    |
| nuria     | 3     | Americana gris en una calle del barrio    | 02 calle empedrada (4:5) · 03 terraza con café (4:3)                |
| rocio     | 3     | Camiseta beige en una calle con hiedra    | 02 bici en un parque (4:5) · 03 terraza frente a la playa (4:3)     |
| sara      | 2     | Chaqueta amarilla en un balcón con café   | 02 torno de cerámica (4:3 horizontal)                               |

Las otras 17 identidades **siguen sin fotos** (estado `pending` en el manifiesto, con sus prompts) y usan el retrato ilustrado: marina, adrian, lorena, noa, ismael, julia, pau, samir, vera, mateo, unai, candela, rafa, marta, jorge, toni y aina. El retrato ilustrado (`portraits`) es además el respaldo de cada foto si no carga.

Las proporciones (3:4, 4:5 y 4:3) nunca se deforman: la interfaz recorta alrededor de `focus` (centro de la cara normalizado 0-1; `faceSize` = ancho de cara / ancho de foto).

## Añadir más fotos

1. Elige o genera la imagen (persona ficticia, sin parecidos con personas reales; revisión humana de manos, fondos y texto).
2. Optimízala a WebP (lado mayor ≤ 1280 px, ≤ 300 KB, sin EXIF) y guárdala como `apps/mobile/assets/demo-photos/<id>/NN.webp`: NN consecutivo desde `01` (la principal).
3. En `manifest.json` sustituye la foto pendiente por la real: `id` `<id>-N`, `file`, `width`, `height`, `focus {x, y}`, `faceSize`, `scene`, `alt` (español, breve, sin rasgos sensibles), `status: "generated"` y `provenance`.
4. Mide el foco (centro de la cara, 0-1) y revísalo a mano en una miniatura y en la tarjeta de Cupido.
5. Desde `apps/mobile`: `npm run demo-photos:sync` y después `npm run demo-photos:sync -- --check`. El script valida extensión, tamaño, que las dimensiones del manifiesto coincidan con la cabecera real del fichero, foco en [0, 1], ids y ficheros únicos, numeración consecutiva y ausencia de URL remotas, y regenera `src/data/mock/photos.generated.ts` (solo `require` locales).
6. Si la identidad es nueva, añádela a `identities.ts` con coherencia entre foto, edad aparente y aficiones, y revisa su elegibilidad y la de las parejas en `scenarios.ts`.

## Generar fotos nuevas sin coste

1. Usa una herramienta con **licencia del modelo que permita uso comercial** y anótala en `provenance.modelLicense`.
2. Coherencia facial: misma descripción `appearance` más el `prompt` de cada foto pendiente, con una semilla fija o una referencia facial generada por ti (nunca de una persona real).
