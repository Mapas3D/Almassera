# Almàssera · Atlas 3D de l'Horta

Mapa 3D de Almàssera (València) en **un único `index.html`** (MapLibre GL, datos abiertos incrustados): edificios con altura LiDAR, huerta y acequias, sol real, tiempo, metro simulado y una simulación de la vida del pueblo (personas y coches).

## Publicar (GitHub Pages)

1. Crea un repositorio vacío en GitHub (p. ej. `almassera-3d`) y sube este contenido:
   ```bash
   git remote add origin git@github.com:TU_USUARIO/almassera-3d.git
   git push -u origin main
   ```
2. En el repositorio: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. El flujo `.github/workflows/pages.yml` publica la web en cada `push` a `main`:
   `https://TU_USUARIO.github.io/almassera-3d/`.

Para probarlo en local basta un servidor estático (no abras el HTML con `file://`):
```bash
python3 -m http.server 8000   # y abre http://localhost:8000
```

## Datos de OpenStreetMap incrustados (sin Overpass)

> Para un municipio nuevo no hace falta seguir estos pasos a mano: `tools/crear_municipio.py` hace todo (ver «Crear el atlas de otro municipio»). Aquí se explica cómo funcionan por dentro.

`index.html` lleva un bloque `/*OSM:BEGIN*/const OSM=…;/*OSM:END*/`. Si vale `null`, la página consulta Overpass al abrirse; si contiene datos, no hace ninguna petición a Overpass (lugares, paradas, calles y acequias salen del propio archivo). El límite municipal va aparte, en la constante `BOUND` (Catastro).

1. Ejecuta esta consulta en <https://overpass-turbo.eu> y exporta **Datos en bruto → JSON** como `export.json`:
   ```
   [out:json][timeout:90];
   rel["boundary"="administrative"]["admin_level"="8"]["name"~"Alm[aà]ssera"];map_to_area->.a;
   (
     nwr(area.a)[~"^(tourism|amenity|shop|leisure|historic)$"~"."][name];
     nwr(area.a)[highway=bus_stop];
     nwr(area.a)[railway~"^(tram_stop|station)$"];
     way(area.a)["highway"~"^(residential|service|unclassified|tertiary|secondary|primary|living_street|pedestrian|footway|path|cycleway|track)$"];
     way(area.a)["waterway"~"^(canal|ditch|drain|stream)$"];
   );
   out geom tags;
   ```
2. Incrústalo (filtra al término municipal con `BOUND` y recorta las etiquetas):
   ```bash
   python3 tools/embed_osm.py export.json index.html
   ```
   Las tres calles de acceso se conservan hasta 1 km fuera del término (la de Cases de Bàrcena queda fuera de él). El script imprime un resumen y comprueba que aparecen los colegios, las guarderías y las tres calles de acceso (si falta alguna, ajusta el nombre en OSM o la expresión `ACC` de `index.html`). Se puede repetir cuando OSM cambie.

## Vida del pueblo: qué simula y con qué supuestos

| Elemento | Regla |
|---|---|
| **CEIP Carraixet** | L–J 9:00–16:30, V hasta 13:15 |
| **Palma Almàssera** (antes «Col·legi Yocris» en OSM) | L–V 9:00–16:30 |
| Junio y septiembre | jornada intensiva, salida a las 13:00 · julio y agosto sin clase |
| **Guarderías** Pati-Pati y Rondalles 2 | horario **estimado**: entrada 8:00–9:30, salida 12:45–13:30 y 16:30–17:30 (cerradas en agosto) |
| **Mercado** | miércoles y jueves 7:00–14:00, pico hacia las 10:00 |
| **Metro** | siempre hay gente en el andén; sube desde 3 min antes de cada tren (horario teórico FGV) |
| **Hora punta de coches** | L–V, hasta 28 coches: 8–9 h (salida, hacia fuera) y 18–19 h (regreso, hacia dentro) por Avinguda del Mar, Camí de les Cases de Bàrcena (así figura en OSM) y Carrer del Cardenal Benlloch |

Solo se tratan como centros escolares los dos colegios y las dos guarderías; cualquier otro `school`/`kindergarten` de OSM aparece en el mapa pero no genera tráfico escolar.
Rondalles 2 no figura en OSM: se añade a mano en `CFG.poiExtra` (39.5124834, -0.3557554). Los horarios están en `CFG.colegios` y `CFG.guarderias`.
Las densidades se ajustan en `frame()`: `tp` (personas) y `tc` (coches de fondo), `commute()` (hora punta), `mt` (mercado) y `cap` en `buildAtt()` (colegios, metro).

## Contexto urbano: edificios de los municipios vecinos

`index.html` lleva otro bloque `/*CTX:BEGIN*/const CTX=…;/*CTX:END*/` con los edificios de Alboraya, Tavernes Blanques, Bonrepòs i Mirambell y Cases de Bàrcena en una franja de 600 m alrededor del término. Se dibujan como volúmenes simples, semitransparentes y cada vez más claros hacia fuera, para que destaquen los de Almàssera. Se activan o desactivan con «Edificios de municipios vecinos».

1. Exporta de Overpass Turbo (JSON):
   ```
   [out:json][timeout:120];
   rel["boundary"="administrative"]["admin_level"="8"]["name"~"Alm[aà]ssera"]->.r;
   way(around.r:600)["building"];
   out geom tags;
   ```
2. Incrústalo: `python3 tools/embed_context.py export_edificios.json index.html`
   Descarta los edificios cuyo centro cae dentro del término (esos salen del Catastro/LiDAR), los de menos de 14 m² y estima la altura (plantas × 3,1 m, o un valor por tipo de edificio; en OSM casi ninguno trae altura).

## Tráfico, aspecto y agua (v2)

- **Convivencia coche–peatón.** Cada coche circula por su carril derecho; los peatones caminan por la acera (a 3,4–4 m del eje) y cruzan en los nudos. Los coches guardan distancia con el de delante, frenan ante peatones que van delante o que van a cruzar, ceden el paso en los cruces (orden fijo, sin bloqueos) y esperan antes del nudo si el tramo siguiente está lleno o reservado. Cada tramo admite 1 coche cada 20 m (28 m en los accesos, 55 m en la Carretera de Barcelona). En las horas del mercado las calles del mercado se cierran al tráfico. Parámetros: `CS`, `capOf()`, `traffic()`, `xyAt()`.
- **Sentidos de circulación.** `embed_osm.py` conserva las etiquetas `oneway` y `junction=roundabout` de OSM. Los coches respetan los sentidos únicos (100 de los ~340 tramos de la red) y no giran en U en ellos; en calles de doble sentido circulan por el carril derecho según su dirección, y en las de sentido único algo más centrados.
- **Accesos en hora punta.** 28 coches como máximo repartidos por Avinguda del Mar, Camí de les Cases de Bàrcena y Carrer del Cardenal Benlloch. La Carretera de Barcelona (CV-3001 y CV-300) queda justo fuera del término municipal; se conserva en los datos (accesos hasta 1 km fuera del límite) y lleva coches, con un máximo de 1 cada 30 m.
- **Edificios.** Paleta cálida de ocres, arenas y barro (`WARM`, `UC`, `ROOFF`, `RT` en `decodeLV()`), con variación por edificio; cubiertas planas en tonos tierra y luz solar ligeramente cálida.
- **Agua.** Las acequias se dibujan como cauce de tierra fino; solo las de superficie llevan un hilo de agua tenue (los tramos entubados casi no se ven). El Barranc del Carraixet se dibuja con un lecho de grava de ~35 m y un hilo de agua en el centro, tomando su trazado de las teselas del mapa base (`carrUpdate()`).

## Interfaz (v3)

Pensada para divulgar, no para trabajo técnico: casi todo está activo por defecto y el panel solo ofrece lo que tiene sentido elegir.

- **Izquierda · Explora:** *Simulación* (día de la semana y tiempo meteorológico), *Ortofotos y mapas* (actual PNOA y las del ICV: 2023, 2019, 1956-57 y 1945-46; transparencia; portales; parcelas catastrales) y *Herramientas* (captura, GeoJSON, JSON-LD, medir). Las coordenadas del cursor aparecen siempre abajo a la izquierda.
- **Derecha:** *Puntos de interés* (con buscador) y *Fotos Vía Verde* (Mapillary, solo las del término de Almàssera).
- **Activas por defecto y sin casilla** (siguen en el HTML dentro de `#defs`, oculto): edificios 3D, sombras, lugares destacados en 3D, vida del pueblo, huerta, término, atenuar entorno, edificios vecinos, relieve, etiquetas, acequias, naturaleza y juegos, vuelos, trenes, incidencias DGT, metro y fotos/vídeos de Wikipedia. Para ofrecer de nuevo alguna casilla, muévela de `#defs` al panel.
- **La huerta** se oculta sola mientras hay una ortofoto elegida, para que la transparencia funcione.
- **Configuración fija en el código:** token de Mapillary (`MT0`), intermediario de Cloudflare (`PROXY_FIJO`) y alturas LiDAR (constante `LIDV` incrustada). Sustituye `MT0` y `PROXY_FIJO` por los tuyos al replicar.

## Configuración del municipio (`CFG`)

Todo lo que depende del pueblo está en un único bloque, `const CFG={…}`, al principio del script de `index.html`: nombre y centro, texto de «Descubre», calendario escolar, colegios y guarderías (expresión del nombre en OSM, horarios, peso), puntos que faltan en OSM, mercado (días, horas y calles), calles de acceso, carretera principal, horas punta, token de Mapillary y Worker de Cloudflare. Los horarios, el panel «Descubre», el título y los nombres de las consultas a Overpass salen de ahí.

## Línea de tiempo, comparador y modo incrustado

- **Línea de tiempo del día:** sobre el control de hora aparecen franjas de lo que ocurre ese día (entradas y salidas de colegios y guarderías, mercado, horas punta). Cambian con el día elegido y se pulsan para saltar a esa hora.
- **Ayer y hoy:** el botón «⏳ Ayer y hoy» abre una cortina deslizante entre una ortofoto del ICV (1945, 1956, 2019 o 2023) y el mapa actual.
- **Modo incrustado** (para `<iframe>`): `?embed` oculta los paneles, `?embed=solo` oculta también la barra inferior. `?dia=0..6` (0 = domingo) y `?hora=10.5` o `?hora=10:30` fijan el día y la hora; la cámara va en el `#` de la dirección.
  ```html
  <iframe src="https://TU_USUARIO.github.io/almassera-3d/?embed&dia=3&hora=10:30#16/39.5128/-0.3547/20/60" width="100%" height="520" style="border:0" allowfullscreen></iframe>
  ```

## Barranco (Carraixet)

`index.html` lleva el trazado del Barranc de Carraixet en `/*CARR:BEGIN*/…/*CARR:END*/`; se dibuja con un lecho verde (cañas y matorral, ~35 m) y un hilo de agua en el centro, porque es un cauce intermitente. Para otro municipio, exporta su cauce principal (`waterway=river`) de Overpass y ejecuta `python3 tools/embed_river.py export_rio.json index.html`.

## Crear el atlas de otro municipio

Un solo comando descarga los datos abiertos de OpenStreetMap, los incrusta en una copia de `index.html` y genera el fichero listo para publicar.

```bash
cp municipios/ejemplo.json municipios/mi_pueblo.json      # 1. copia la configuración y edítala (nombre, slug, relación de OSM…)
python3 tools/crear_municipio.py municipios/mi_pueblo.json # 2. descarga, incrusta y genera salida/mi_pueblo/index.html
python3 -m http.server 8000                                # 3. abre http://localhost:8000/salida/mi_pueblo/ (no con file://)
```

Solo hace falta Python 3 y conexión a Internet. Los datos descargados se guardan en `datos/<slug>/` (no se repite la descarga salvo con `--refrescar`) y `salida/<slug>/informe.md` resume lo que se ha encontrado y lo que conviene completar. Si el servidor público de Overpass va lento, usa otro: `--endpoint https://overpass.kumi.systems/api/interpreter`.

**Qué se obtiene automáticamente** (todo de OpenStreetMap): límite municipal, calles con sentidos únicos, lugares y paradas, acequias, edificios del término con sus alturas (plantas o estimadas por tipo), edificios de los municipios vecinos como contexto, el cauce principal (si indicas su nombre), árboles, pistas deportivas y piscinas. También detecta colegios y guarderías (con horario estimado) y las calles que cruzan el límite, que usa como accesos para el tráfico de hora punta.

**Qué conviene completar a mano** (en el JSON de configuración, y repetir el comando sin volver a descargar):

| Clave | Para qué sirve | Por defecto |
|---|---|---|
| `nombre`, `slug` | Nombre del municipio y nombre corto para carpetas y archivos | obligatorios |
| `osm.relacion` o `osm.nombre` | Relación administrativa de OSM (mejor el número; está en la ficha de la relación en openstreetmap.org) o expresión del nombre | busca por el nombre |
| `centro`, `subtitulo`, `acerca` | Centro del mapa `[lon, lat]`, subtítulo y texto de «Descubre» (HTML) | centro del término, texto genérico |
| `rio.nombre` | Barranco o río principal (se dibuja con lecho y un hilo de agua) | ninguno |
| `radio_contexto_m` | Anchura de la franja de edificios vecinos | 600 |
| `colegios`, `guarderias` | Lista con `re` (expresión del nombre en OSM), horas de entrada y salida, `viernes`, `intensiva`, `peso`, `horario`; o `"auto"` | auto, con horario estimado |
| `calendario` | `intensiva` (meses de jornada intensiva) y `sin_clase` (0 = enero) | `[5, 8]` y `[6, 7]` |
| `poi_extra` | Lugares que faltan en OSM: `name`, `kind`, `lat`, `lon`, `ds` | ninguno |
| `mercado` | `dias` (0 = domingo), `horas` y `calles` (expresión) | sin mercado |
| `accesos`, `carretera_principal` | Calles de entrada al núcleo (expresión) y carretera principal | auto |
| `hora_punta` | `salida`, `regreso`, `ancho` y `coches` máximos | 8:30, 18:30, 24 coches |
| `destacados`, `textosLocales`, `enlacesLocales` | Lugares con modelo 3D, descripciones y enlaces en las fichas | vacío |
| `ortofotos`, `comparador` | Ortofotos del selector y del «ayer y hoy» `[valor, texto, grupo]`. Los valores `icv:…` son solo de la Comunitat Valenciana | solo PNOA, sin comparador |
| `mapillary_token`, `proxy`, `contador` | Token de Mapillary (fotos de calle), Worker de Cloudflare (DGT, trenes, vuelos) y contador de visitas | vacíos |
| `conservar` | Datos que se mantienen de este repositorio (`LIDV`, `PARC`, `TREES`, `METRO_SIM`, `METRO_DATA`); solo para Almàssera | ninguno |

`municipios/almassera.json` es un ejemplo completo con todas las claves. Las expresiones se escriben como texto, sin barras (`"carraixet|palma"`).

**Datos opcionales que mejoran el resultado y todavía no están automatizados:** las alturas medidas con LiDAR (se usa un modelo de superficie en un `.tif` cuyo nombre se indica en `mdsne`), el Catastro (parcelas), los árboles del LiDAR y el metro o tren (GTFS convertido a `METRO_DATA` y `METRO_SIM`). Sin ellos el atlas funciona igual, con alturas de OSM y sin metro.

**Límites:** el servidor público de Overpass puede rechazar la descarga de edificios en municipios grandes (más de unas decenas de miles); en ese caso usa un servidor propio o limita el término. Las fotos de calle (Mapillary) necesitan tu propio token gratuito.

**Publicar la réplica:** copia `salida/<slug>/index.html` a un repositorio nuevo, con el flujo `.github/workflows/pages.yml` de este, y sigue los pasos de «Publicar (GitHub Pages)».

**Probar que todo funciona sin conexión:** `python3 tests/test_pipeline.py` crea un atlas completo desde un Overpass simulado y comprueba cada bloque.

### Cómo está organizado

| Archivo | Función |
|---|---|
| `tools/crear_municipio.py` | Orquesta todo el proceso |
| `tools/descargar.py` | Consultas a Overpass |
| `tools/embed_limite.py`, `embed_osm.py`, `embed_nat.py`, `embed_context.py`, `embed_river.py` | Incrustan cada bloque en `index.html` (también se pueden usar sueltos) |
| `municipios/*.json` | Configuración de cada municipio |
| `datos/`, `salida/` | Descargas y resultados (no se suben a Git) |

## Archivos opcionales que la página intenta cargar
`img/metrovalencia.png` (icono de la estación), `mdsne_almassera.tif` y `alturas_lidar.json` (alturas LiDAR). Si faltan, la página funciona igualmente con alternativas.

## Créditos y licencias de los datos
© OpenStreetMap contributors (ODbL) · OpenFreeMap · IGN/PNOA · AWS Terrarium · Open-Meteo · OpenSky · ICV (LiDAR-PNOA 2015, CC BY 4.0) · FGV (GTFS Metrovalencia) · D.G. del Catastro (CC BY 4.0).
Añade tú la licencia del código (`LICENSE`) antes de publicar.
