#!/usr/bin/env python3
"""Incrusta en index.html los datos OSM de uno o varios export.json de Overpass, filtrados al término municipal.

Uso:  python3 tools/embed_osm.py export.json [otro.json ...] index.html [--accesos REGEX]

- Entradas: salida JSON de Overpass (`out geom tags`): lugares, paradas, calles, acequias y, opcionalmente, edificios.
  Se pueden pasar varios ficheros (se unen y se quitan duplicados).
- El límite municipal se lee de la constante BOUND de index.html.
- --accesos: expresión (sin barras) con los nombres de las calles de entrada al pueblo; si no se indica, se lee de CFG.accesos.
  Esas calles se conservan hasta 1 km fuera del límite, para que los coches puedan entrar por ellas.
- Reescribe el bloque  /*OSM:BEGIN*/ ... /*OSM:END*/  de index.html. Se puede repetir las veces que haga falta.
"""
import json, math, re, sys

POI_KEEP = ['name', 'historic', 'tourism', 'amenity', 'shop', 'leisure', 'highway', 'railway', 'website',
            'contact:website', 'phone', 'contact:phone', 'opening_hours', 'description:es', 'description:ca',
            'image', 'wikimedia_commons']
HW_RE = re.compile(r'^(residential|service|unclassified|tertiary|secondary|primary|living_street|pedestrian|footway|path|cycleway|track)$')
HW_KEEP = ['highway', 'name', 'maxspeed', 'access', 'service', 'oneway', 'junction']
WW_RE = re.compile(r'^(canal|ditch|drain|stream)$')
WW_KEEP = ['waterway', 'name']
BLD_KEEP = ['building', 'building:levels', 'height', 'min_height', 'building:colour', 'roof:shape', 'name']
ACC_BUFFER_M = 1000   # los accesos al núcleo se conservan hasta 1 km fuera del término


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


def dist_boundary_m(pt, rings):
    lat0 = rings[0][0][1]
    kx, ky = 111320 * math.cos(math.radians(lat0)), 110570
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
    m = re.search(r'const BOUND=(\[.*?\]);', html, re.S)
    if not m:
        sys.exit('No encuentro la constante BOUND en index.html (¿has ejecutado antes embed_limite.py?)')
    return json.loads(m.group(1))


def accesos_de_html(html):
    m = re.search(r'accesos:/(.*?)/i\s*,', html)
    return m.group(1) if m else None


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


def embed(exports, html_path, accesos=None, verbose=True):
    html = open(html_path, encoding='utf-8').read()
    rings = load_bound(html)
    acc_src = accesos if accesos is not None else accesos_de_html(html)
    acc_re = re.compile(acc_src, re.I) if acc_src else None
    els = []
    for f in exports:
        d = json.load(open(f, encoding='utf-8'))
        els += d['elements'] if isinstance(d, dict) else d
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

    poi, hw, ww, bld, seen = [], [], [], [], set()
    drop = {'poi_fuera': 0, 'poi_sin_posicion': 0, 'vias_fuera': 0, 'edificios_fuera': 0}
    for e in els:
        t = e.get('tags') or {}
        key = (e.get('type'), e.get('id'))
        if not t or key in seen:
            continue
        seen.add(key)
        # edificios del término (opcional): se usan cuando no hay datos del Catastro/LiDAR
        if e.get('type') == 'way' and 'building' in t:
            g = geom(e)
            if g and len(g) >= 4 and g[0] == g[-1]:
                c = (sum(p[0] for p in g[:-1]) / (len(g) - 1), sum(p[1] for p in g[:-1]) / (len(g) - 1))
                if pip(c, rings):
                    bld.append([e['id'], trim(t, BLD_KEEP), enc(g)])
                else:
                    drop['edificios_fuera'] += 1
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
            acceso = ish and acc_re and acc_re.search(t.get('name', ''))
            if not (acceso and min(dist_boundary_m(p, rings) for p in g) <= ACC_BUFFER_M):
                drop['vias_fuera'] += 1
                continue
        (ww if isw else hw).append([trim(t, WW_KEEP if isw else HW_KEEP), enc(g)])

    data = {'v': 1, 'poi': poi, 'hw': hw, 'ww': ww}
    if bld:
        data['bld'] = bld
    blob = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    new, n = re.subn(r'/\*OSM:BEGIN\*/.*?/\*OSM:END\*/', lambda m: '/*OSM:BEGIN*/const OSM=' + blob + ';/*OSM:END*/', html, count=1, flags=re.S)
    if n != 1:
        sys.exit('No encuentro los marcadores /*OSM:BEGIN*/ ... /*OSM:END*/ en index.html')
    open(html_path, 'w', encoding='utf-8').write(new)

    centros = [(p[2].get('name', ''), p[2].get('amenity', ''), p[0] / 1e6, p[1] / 1e6) for p in poi if p[2].get('amenity') in ('school', 'kindergarten')]
    acc_names = sorted({w[0].get('name') for w in hw if acc_re and acc_re.search(w[0].get('name', ''))})
    res = {'poi': len(poi), 'calles': len(hw), 'acequias': len(ww), 'edificios': len(bld), 'kb': len(blob) // 1024,
           'descartados': drop, 'centros': centros, 'accesos': acc_names}
    if verbose:
        print(f'Incrustado OSM: {len(poi)} lugares/paradas · {len(hw)} calles y caminos · {len(ww)} acequias/canales'
              + (f' · {len(bld)} edificios' if bld else '') + f' ({len(blob)/1024:.0f} KB)')
        print('  descartados:', drop)
        print('  colegios y guarderías en OSM:', [f'{n} ({k})' for n, k, _, _ in centros] or 'ninguno')
        print('  calles de acceso encontradas:', acc_names or 'ninguna (revisa CFG.accesos o los nombres en OSM)')
    return res


if __name__ == '__main__':
    a = sys.argv[1:]
    acc = None
    if '--accesos' in a:
        i = a.index('--accesos'); acc = a[i + 1]; del a[i:i + 2]
    if len(a) < 2:
        sys.exit(__doc__)
    embed(a[:-1], a[-1], acc)
