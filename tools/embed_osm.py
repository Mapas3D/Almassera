#!/usr/bin/env python3
"""Incrusta en index.html los datos OSM de un export.json de Overpass, filtrados al término municipal.

Uso:  python3 tools/embed_osm.py export.json index.html

- export.json: salida JSON de Overpass (lugares, paradas, calles y acequias; puede ir todo junto).
- El límite municipal se lee de la constante BOUND que ya lleva index.html (derivada del Catastro).
- Reescribe el bloque  /*OSM:BEGIN*/ ... /*OSM:END*/  de index.html. Se puede repetir las veces que haga falta.
"""
import json, re, sys

POI_CATS = ('historic', 'tourism', 'amenity', 'shop', 'leisure')
POI_KEEP = ['name', 'historic', 'tourism', 'amenity', 'shop', 'leisure', 'highway', 'railway', 'website',
            'contact:website', 'phone', 'contact:phone', 'opening_hours', 'description:es', 'description:ca',
            'image', 'wikimedia_commons']
HW_RE = re.compile(r'^(residential|service|unclassified|tertiary|secondary|primary|living_street|pedestrian|footway|path|cycleway|track)$')
HW_KEEP = ['highway', 'name', 'maxspeed', 'access', 'service', 'oneway', 'junction']
WW_RE = re.compile(r'^(canal|ditch|drain|stream)$')
WW_KEEP = ['waterway', 'name']

CHECKS = {  # lo que la simulación espera encontrar
    'colegios': (re.compile(r'carraixet|palma|yocris', re.I), ('school',)),
    'guarderías': (re.compile(r'pati[\s-]*pati|rondalles', re.I), ('kindergarten',)),
}
ACCESOS = {
    'Carretera de Barcelona': re.compile(r'carretera (de )?(val[eè]ncia a )?barcelona', re.I),
    'Avinguda del Mar': re.compile(r'av(inguda|enida|\.)? ?(del |de la )?mar\b', re.I),
    'Camí de les Cases de Bàrcena': re.compile(r'cases de b[aà]r?cena', re.I),
    'Carrer del Cardenal Benlloch': re.compile(r'cardenal benlloch', re.I),
}


def pip(pt, rings):
    x, y = pt
    for r in rings:
        c = False
        j = len(r) - 1
        for i in range(len(r)):
            xi, yi = r[i]; xj, yj = r[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                c = not c
            j = i
        if c:
            return True
    return False


ACC_BUFFER_M = 1000   # los accesos al núcleo se conservan hasta 1 km fuera del término, para que los coches entren por ellos


def dist_boundary_m(pt, rings):
    import math
    kx, ky = 111320 * math.cos(math.radians(39.5)), 110570
    best = 1e18
    for r in rings:
        for i in range(len(r) - 1):
            ax, ay = r[i][0] * kx, r[i][1] * ky
            bx, by = r[i + 1][0] * kx, r[i + 1][1] * ky
            px, py = pt[0] * kx, pt[1] * ky
            dx, dy = bx - ax, by - ay
            u = 0 if dx == dy == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
            best = min(best, math.hypot(px - ax - u * dx, py - ay - u * dy))
    return best


def load_bound(html):
    m = re.search(r'const BOUND=(\[.*?\]);\n', html, re.S)
    if not m:
        sys.exit('No encuentro la constante BOUND en index.html')
    return json.loads(m.group(1))


def trim(tags, keep):
    return {k: tags[k] for k in keep if k in tags}


def enc(pts):
    """[(lon,lat),...] -> [x0,y0,dx,dy,...] en micrograados."""
    out, px, py = [], 0, 0
    for i, (lo, la) in enumerate(pts):
        x, y = round(lo * 1e6), round(la * 1e6)
        out += [x, y] if i == 0 else [x - px, y - py]
        px, py = x, y
    return out


def main(exp, html_path):
    html = open(html_path, encoding='utf-8').read()
    rings = load_bound(html)
    data = json.load(open(exp, encoding='utf-8'))
    els = data['elements'] if isinstance(data, dict) else data
    nodes = {e['id']: (e['lon'], e['lat']) for e in els if e.get('type') == 'node' and 'lon' in e}

    def geom(e):
        g = e.get('geometry')
        if g:
            return [(p['lon'], p['lat']) for p in g if p]
        if e.get('type') == 'way' and e.get('nodes') and all(n in nodes for n in e['nodes']):
            return [nodes[n] for n in e['nodes']]
        return None

    def centre(e):
        if 'lon' in e and 'lat' in e:
            return (e['lon'], e['lat'])
        c = e.get('center')
        if c:
            return (c['lon'], c['lat'])
        g = geom(e)
        if g:
            return (sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g))
        b = e.get('bounds')
        if b:
            return ((b['minlon'] + b['maxlon']) / 2, (b['minlat'] + b['maxlat']) / 2)
        return None

    poi, hw, ww, seen = [], [], [], set()
    drop = {'poi_fuera': 0, 'poi_sin_posicion': 0, 'vias_fuera': 0}
    for e in els:
        t = e.get('tags') or {}
        key = (e.get('type'), e.get('id'))
        if not t or key in seen:
            continue
        seen.add(key)
        # lugares y paradas
        cat = next((k for k in ('historic', 'tourism', 'amenity', 'shop', 'leisure') if k in t), None)
        es_poi = (cat and t.get('name')) or t.get('highway') == 'bus_stop' or t.get('railway') in ('tram_stop', 'station')
        if es_poi and not (e.get('type') == 'way' and (HW_RE.match(t.get('highway', '')) or WW_RE.match(t.get('waterway', '')))):
            c = centre(e)
            if not c:
                drop['poi_sin_posicion'] += 1
            elif not pip(c, rings):
                drop['poi_fuera'] += 1
            else:
                poi.append([round(c[0] * 1e6), round(c[1] * 1e6), trim(t, POI_KEEP)])
            continue
        # calles y acequias
        if e.get('type') != 'way':
            continue
        isw = WW_RE.match(t.get('waterway', '') or '')
        ish = HW_RE.match(t.get('highway', '') or '')
        if not (isw or ish):
            continue
        g = geom(e)
        if not g or len(g) < 2:
            continue
        dentro = sum(pip(p, rings) for p in g) / len(g)
        if dentro < .5:
            acceso = ish and any(rx.search(t.get('name', '')) for rx in ACCESOS.values())
            if not (acceso and min(dist_boundary_m(p, rings) for p in g) <= ACC_BUFFER_M):
                drop['vias_fuera'] += 1
                continue
        (ww if isw else hw).append([trim(t, WW_KEEP if isw else HW_KEEP), enc(g)])

    blob = json.dumps({'v': 1, 'poi': poi, 'hw': hw, 'ww': ww}, ensure_ascii=False, separators=(',', ':'))
    new, n = re.subn(r'/\*OSM:BEGIN\*/.*?/\*OSM:END\*/', lambda m: '/*OSM:BEGIN*/const OSM=' + blob + ';/*OSM:END*/', html, count=1, flags=re.S)
    if n != 1:
        sys.exit('No encuentro los marcadores /*OSM:BEGIN*/ ... /*OSM:END*/ en index.html')
    open(html_path, 'w', encoding='utf-8').write(new)

    print(f'Incrustado: {len(poi)} lugares/paradas · {len(hw)} calles y caminos · {len(ww)} acequias/canales ({len(blob)/1024:.0f} KB)')
    print('Descartados:', drop)
    names = [(p[2].get('name', ''), p[2].get('amenity', '')) for p in poi]
    for etq, (rx, kinds) in CHECKS.items():
        hits = [n_ for n_, k in names if k in kinds and rx.search(n_)]
        print(f'  {etq}: {hits or "NO ENCONTRADO"}')
    otros = [n_ for n_, k in names if k in ('school', 'kindergarten') and not any(rx.search(n_) for rx, _ in CHECKS.values())]
    if otros:
        print('  AVISO, otros colegios/guarderías en OSM que la simulación ignora:', otros)
    for etq, rx in ACCESOS.items():
        v = {w[0].get('name'): w[0].get('highway') for w in hw if rx.search(w[0].get('name', ''))}
        print(f'  acceso {etq}: {len([w for w in hw if rx.search(w[0].get("name",""))])} tramos {v or "NO ENCONTRADO: revisa el nombre en OSM y el regex ACC de index.html"}')
    print('  mercado (calles):', sorted({w[0].get('name') for w in hw if re.search(r'carraixet|abriat|vicent ferrer|^carrer (de )?val[eè]ncia$', w[0].get('name', ''), re.I)}))
    print('  metro:', [n_ for n_, _ in names if re.search(r'alm[aà]ssera', n_, re.I)])


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
