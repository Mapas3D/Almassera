#!/usr/bin/env python3
"""Incrusta en index.html el límite municipal (constante BOUND) a partir de la relación administrativa de OSM.

Uso:  python3 tools/embed_limite.py limite.json index.html

- limite.json: Overpass `rel[...]; out geom;` (relación boundary=administrative con sus miembros y geometría).
- Si dispones del límite del Catastro u otra fuente oficial más precisa, puedes escribir tú mismo la constante BOUND
  (lista de anillos [[lon,lat],...] cerrados) entre /*BOUND:BEGIN*/ y /*BOUND:END*/.
"""
import json, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from embed_river import unir


def anillos(rel):
    vias = [[(p['lon'], p['lat']) for p in m['geometry']] for m in rel.get('members', [])
            if m.get('type') == 'way' and m.get('role') in ('outer', '') and m.get('geometry')]
    if not vias:
        raise SystemExit('La relación no trae miembros «outer» con geometría (¿falta `out geom;`?)')
    out = []
    for c in unir(vias):
        if c[0] != c[-1]:
            print('  aviso: un anillo del límite no cierra; se cierra con una línea recta', file=sys.stderr)
            c = c + [c[0]]
        out.append(c)
    return out


def embed(path, html_path, verbose=True):
    els = json.load(open(path, encoding='utf-8'))['elements']
    rels = [e for e in els if e.get('type') == 'relation']
    if not rels:
        raise SystemExit('No hay ninguna relación en el fichero del límite')
    rel = max(rels, key=lambda r: len(r.get('members', [])))
    R = anillos(rel)
    xs = [p[0] for r in R for p in r]; ys = [p[1] for r in R for p in r]
    k = math.cos(math.radians(sum(ys) / len(ys)))
    area = sum(abs(sum(r[i][0] * k * 111.32 * r[(i + 1) % len(r)][1] * 110.57 - r[(i + 1) % len(r)][0] * k * 111.32 * r[i][1] * 110.57 for i in range(len(r)))) / 2 for r in R)
    blob = json.dumps([[[round(x, 6), round(y, 6)] for x, y in r] for r in R], separators=(',', ':'))
    html = open(html_path, encoding='utf-8').read()
    new, n = re.subn(r'/\*BOUND:BEGIN\*/.*?/\*BOUND:END\*/', lambda m: '/*BOUND:BEGIN*/const BOUND=' + blob + ';/*BOUND:END*/', html, count=1, flags=re.S)
    if n != 1:
        raise SystemExit('No encuentro los marcadores /*BOUND:BEGIN*/ ... /*BOUND:END*/ en index.html')
    open(html_path, 'w', encoding='utf-8').write(new)
    res = {'nombre': (rel.get('tags') or {}).get('name', ''), 'anillos': len(R), 'puntos': sum(len(r) for r in R), 'area_km2': round(area, 2),
           'bbox': [min(xs), min(ys), max(xs), max(ys)], 'centro': [round((min(xs) + max(xs)) / 2, 5), round((min(ys) + max(ys)) / 2, 5)]}
    if verbose:
        print(f"Incrustado límite «{res['nombre']}»: {res['anillos']} anillo(s), {res['puntos']} puntos, {res['area_km2']} km²")
    return res


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    embed(sys.argv[1], sys.argv[2])
