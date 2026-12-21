#!/usr/bin/env python3
"""Descarga de Overpass (OpenStreetMap) los datos de un municipio, según su fichero de configuración.

Uso:  python3 tools/descargar.py municipios/mi_pueblo.json [--endpoint URL] [--refrescar]

Guarda en datos/<slug>/ : limite.json, osm.json, accesos.json, edificios.json, contexto.json, nat.json y, si la
configuración indica un río o barranco, rio.json. Si un fichero ya existe no se vuelve a descargar (usa --refrescar).
"""
import json, os, sys, time, urllib.parse, urllib.request, urllib.error

ENDPOINT = 'https://overpass-api.de/api/interpreter'
HW = 'residential|service|unclassified|tertiary|secondary|primary|living_street|pedestrian|footway|path|cycleway|track'


def seleccion(cfg):
    """Instrucción Overpass que selecciona la relación del municipio y la guarda en .r"""
    o = cfg.get('osm', {})
    if o.get('relacion'):
        return f'rel({int(o["relacion"])})->.r;'
    nombre = o.get('nombre') or cfg['nombre']
    nivel = o.get('admin_level', 8)
    return f'rel["boundary"="administrative"]["admin_level"="{nivel}"]["name"~"{nombre}",i]->.r;'


def consultas(cfg):
    sel = seleccion(cfg)
    area = sel + '.r map_to_area->.a;'
    radio = int(cfg.get('radio_contexto_m', 600))
    q = {
        'limite': f'[out:json][timeout:60];{sel}.r out geom;',
        'osm': f'''[out:json][timeout:180];{area}
(
  nwr(area.a)[~"^(tourism|amenity|shop|leisure|historic)$"~"."][name];
  nwr(area.a)[highway=bus_stop];
  nwr(area.a)[railway~"^(tram_stop|station)$"];
  way(area.a)["highway"~"^({HW})$"];
  way(area.a)["waterway"~"^(canal|ditch|drain|stream)$"];
);
out geom tags;''',
        'accesos': f'[out:json][timeout:120];{sel}way(around.r:1000)["highway"~"^(trunk|primary|secondary|tertiary|unclassified|residential)$"]["name"];out geom tags;',
        'edificios': f'[out:json][timeout:240][maxsize:536870912];{area}way(area.a)["building"];out geom tags;',
        'contexto': f'[out:json][timeout:240][maxsize:536870912];{sel}way(around.r:{radio})["building"];out geom tags;',
        'nat': f'''[out:json][timeout:120];{area}
(
  nwr(area.a)["leisure"~"^(pitch|swimming_pool|playground|park|garden|sports_centre)$"];
  nwr(area.a)["natural"~"^(tree|scrub|tree_row|wood)$"];
);
out geom tags;''',
    }
    rio = (cfg.get('rio') or {}).get('nombre')
    if rio:
        q['rio'] = f'[out:json][timeout:90];{sel}way(around.r:1500)["waterway"~"^(river|stream|canal)$"]["name"~"{rio}",i];out geom tags;'
    return q


def pedir(q, endpoint, intentos=4):
    datos = urllib.parse.urlencode({'data': q}).encode()
    for i in range(intentos):
        try:
            req = urllib.request.Request(endpoint, data=datos, headers={'User-Agent': 'atlas3d-replicar/1.0'})
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and i < intentos - 1:
                espera = 15 * (i + 1)
                print(f'    Overpass respondió {e.code}; reintento en {espera} s…')
                time.sleep(espera)
                continue
            raise
        except urllib.error.URLError:
            if i < intentos - 1:
                time.sleep(5)
                continue
            raise


def descargar(cfg, carpeta, endpoint=ENDPOINT, refrescar=False):
    os.makedirs(carpeta, exist_ok=True)
    rutas = {}
    for nombre, q in consultas(cfg).items():
        ruta = os.path.join(carpeta, nombre + '.json')
        rutas[nombre] = ruta
        if os.path.exists(ruta) and not refrescar:
            print(f'  {nombre:10s} ya descargado ({os.path.getsize(ruta)//1024} KB)')
            continue
        print(f'  {nombre:10s} descargando…', flush=True)
        cuerpo = pedir(q, endpoint)
        d = json.loads(cuerpo)
        if not d.get('elements'):
            print(f'    aviso: «{nombre}» no devolvió elementos', file=sys.stderr)
        open(ruta, 'wb').write(cuerpo)
        print(f'    {len(d.get("elements", []))} elementos, {len(cuerpo)//1024} KB')
        time.sleep(1)   # cortesía con el servidor público
    return rutas


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    ep = ENDPOINT
    if '--endpoint' in a:
        i = a.index('--endpoint'); ep = a[i + 1]; del a[i:i + 2]
    ref = '--refrescar' in a
    a = [x for x in a if x != '--refrescar']
    cfg = json.load(open(a[0], encoding='utf-8'))
    descargar(cfg, os.path.join('datos', cfg['slug']), ep, ref)
