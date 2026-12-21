#!/usr/bin/env python3
"""Incrusta en index.html los edificios de los municipios vecinos (contexto urbano alrededor del término).

Uso:  python3 tools/embed_context.py export_edificios.json index.html

- export_edificios.json: Overpass `way(around.r:600)["building"]; out geom tags;` (ver README).
- Se descartan los edificios cuyo centro cae dentro del término de Almàssera (esos ya salen del Catastro/LiDAR).
- Altura: building:levels*3,1 m; si no hay, una estimación por tipo, con una pequeña variación determinista.
- Cada edificio guarda su distancia al límite (0-100 %) para difuminarlo hacia fuera.
Reescribe el bloque /*CTX:BEGIN*/ ... /*CTX:END*/ de index.html.
"""
import json, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from embed_osm import pip, load_bound, dist_boundary_m, enc

FADE_M = 600          # distancia a la que el edificio queda más difuminado
MIN_AREA_M2 = 14      # se omiten casetas y cobertizos
TYPE_H = {'house': 6.5, 'detached': 6.5, 'semidetached_house': 6.5, 'terrace': 7, 'residential': 9, 'apartments': 13,
          'industrial': 8, 'warehouse': 7, 'retail': 7, 'commercial': 8, 'greenhouse': 3.5, 'school': 9,
          'church': 14, 'chapel': 7, 'public': 9, 'civic': 9, 'hospital': 14, 'farm': 5, 'farm_auxiliary': 4,
          'garage': 3, 'garages': 3, 'shed': 3, 'roof': 4, 'hut': 3, 'service': 4, 'yes': 7}


def altura(t, eid):
    try:
        if 'height' in t:
            return float(str(t['height']).split()[0].replace(',', '.'))
        if 'building:levels' in t:
            return max(3.0, float(t['building:levels']) * 3.1)
    except ValueError:
        pass
    return TYPE_H.get(t.get('building'), 7) + ((eid % 7) - 3) * .4


def area_m2(pts):
    k = 111320 * math.cos(math.radians(39.5))
    a = 0
    for i in range(len(pts)):
        x1, y1 = pts[i][0] * k, pts[i][1] * 110570
        x2, y2 = pts[(i + 1) % len(pts)][0] * k, pts[(i + 1) % len(pts)][1] * 110570
        a += x1 * y2 - x2 * y1
    return abs(a) / 2


def main(exp, html_path):
    html = open(html_path, encoding='utf-8').read()
    rings = load_bound(html)
    els = json.load(open(exp, encoding='utf-8'))['elements']
    out, drop = [], {'dentro_del_termino': 0, 'pequeños': 0, 'sin_geometria': 0}
    for e in els:
        t = e.get('tags') or {}
        g = e.get('geometry')
        if e.get('type') != 'way' or 'building' not in t or not g or len(g) < 4:
            drop['sin_geometria'] += 1
            continue
        pts = [(p['lon'], p['lat']) for p in g]
        if pts[0] == pts[-1]:
            pts = pts[:-1]
        c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        if pip(c, rings):
            drop['dentro_del_termino'] += 1
            continue
        if area_m2(pts) < MIN_AREA_M2:
            drop['pequeños'] += 1
            continue
        f = min(100, round(100 * dist_boundary_m(c, rings) / FADE_M))
        out.append([round(altura(t, e['id']) * 10), f] + enc(pts))
    blob = json.dumps({'v': 1, 'b': out}, separators=(',', ':'))
    new, n = re.subn(r'/\*CTX:BEGIN\*/.*?/\*CTX:END\*/', lambda m: '/*CTX:BEGIN*/const CTX=' + blob + ';/*CTX:END*/', html, count=1, flags=re.S)
    if n != 1:
        sys.exit('No encuentro los marcadores /*CTX:BEGIN*/ ... /*CTX:END*/ en index.html')
    open(html_path, 'w', encoding='utf-8').write(new)
    hs = sorted(o[0] / 10 for o in out)
    print(f'Incrustado: {len(out)} edificios de municipios vecinos ({len(blob)/1024:.0f} KB). Descartados: {drop}')
    print(f'  alturas: mín {hs[0]:.1f} m · mediana {hs[len(hs)//2]:.1f} m · máx {hs[-1]:.1f} m')
    return {'edificios': len(out)}


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
