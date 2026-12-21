#!/usr/bin/env python3
"""Incrusta en index.html la naturaleza y las instalaciones deportivas (árboles, pistas, piscinas, parques, juegos).

Uso:  python3 tools/embed_nat.py nat.json index.html

- nat.json: Overpass con leisure=pitch|swimming_pool|playground|park|garden|sports_centre y natural=tree|scrub|tree_row|wood (`out geom tags`).
- Reescribe el bloque /*NAT:BEGIN*/ ... /*NAT:END*/ de index.html (solo se guardan los elementos dentro del término).
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from embed_osm import pip, load_bound

KEEP = ['leisure', 'natural', 'sport', 'landuse']


def embed(path, html_path, verbose=True):
    html = open(html_path, encoding='utf-8').read()
    rings = load_bound(html)
    els = json.load(open(path, encoding='utf-8'))['elements']
    out, fuera = [], 0
    for e in els:
        t = {k: e['tags'][k] for k in KEEP if k in (e.get('tags') or {})}
        if not t:
            continue
        if e.get('type') == 'way' and e.get('geometry'):
            g = [{'lon': round(p['lon'], 6), 'lat': round(p['lat'], 6)} for p in e['geometry']]
            c = (sum(p['lon'] for p in g) / len(g), sum(p['lat'] for p in g) / len(g))
            item = {'id': e['id'], 'tags': t, 'geometry': g}
        elif e.get('type') == 'node' and 'lon' in e:
            c = (e['lon'], e['lat'])
            item = {'id': e['id'], 'tags': t, 'lon': round(e['lon'], 6), 'lat': round(e['lat'], 6)}
        else:
            continue
        if pip(c, rings):
            out.append(item)
        else:
            fuera += 1
    blob = json.dumps(out, separators=(',', ':'))
    new, n = re.subn(r'/\*NAT:BEGIN\*/.*?/\*NAT:END\*/', lambda m: '/*NAT:BEGIN*/const NAT=' + blob + ';/*NAT:END*/', html, count=1, flags=re.S)
    if n != 1:
        raise SystemExit('No encuentro los marcadores /*NAT:BEGIN*/ ... /*NAT:END*/ en index.html')
    open(html_path, 'w', encoding='utf-8').write(new)
    if verbose:
        print(f'Incrustado naturaleza: {len(out)} elementos dentro del término ({fuera} fuera, {len(blob)//1024} KB)')
    return {'elementos': len(out)}


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    embed(sys.argv[1], sys.argv[2])
