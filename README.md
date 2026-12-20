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

## Replicar el atlas en otro municipio

1. **Centro, nombre y horarios**: edita el bloque `CFG` (ver arriba).
2. **Límite municipal** (`BOUND`): anillos `[lon,lat]` del término, p. ej. desde Catastro INSPIRE (cadastral zoning) o desde la relación administrativa de OSM. Todo lo demás se filtra con él.
3. **OSM**: sección anterior.
4. **Edificios** (`LIDV`): volúmenes del Catastro con altura medida en el LiDAR (ICV/PNOA, 1 m). Sin `LIDV`, la página usa los edificios de OSM con alturas estimadas y permite cargar un MDSnE (`mdsne_almassera.tif`) en ⚙️ Avanzado.
5. **Parcelas** (`PARC`) y **árboles** (`TREES`): también de Catastro y LiDAR; son opcionales.
6. **Metro** (`METRO_DATA`, `METRO_SIM`): salen del GTFS oficial de FGV (parada, calendario y trazado). Adáptalo a tu red o desactiva la capa.
7. **Servicios en vivo**: DGT y Renfe pasan por un Worker de Cloudflare (`PROXY_FIJO`). Crea el tuyo y sustituye la URL; sin proxy esas capas pueden fallar por CORS.
8. **Colegios, mercado y accesos**: están en `CFG` (`colegios`, `guarderias`, `poiExtra`, `mercado`, `accesos`).
9. **Scripts**: `tools/embed_osm.py` (calles, lugares y acequias), `tools/embed_context.py` (edificios vecinos) y `tools/embed_river.py` (cauce).

> Los scripts que generaron `LIDV`, `PARC`, `TREES` y `METRO_*` no están en este repositorio; solo está `tools/embed_osm.py`.

## Archivos opcionales que la página intenta cargar
`img/metrovalencia.png` (icono de la estación), `mdsne_almassera.tif` y `alturas_lidar.json` (alturas LiDAR). Si faltan, la página funciona igualmente con alternativas.

## Créditos y licencias de los datos
© OpenStreetMap contributors (ODbL) · OpenFreeMap · IGN/PNOA · AWS Terrarium · Open-Meteo · OpenSky · ICV (LiDAR-PNOA 2015, CC BY 4.0) · FGV (GTFS Metrovalencia) · D.G. del Catastro (CC BY 4.0).
Añade tú la licencia del código (`LICENSE`) antes de publicar.
