#!/usr/bin/env python3
"""Incrusta en index.html el trazado del barranco/río principal (p. ej. el Barranc de Carraixet).

Uso:  python3 tools/embed_river.py export_rio.json index.html

- export_rio.json: Overpass con `waterway=river` (o stream) del barranco; las vías se unen por sus extremos.
- Reescribe el bloque /*CARR:BEGIN*/ ... /*CARR:END*/ de index.html.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from embed_osm import enc


def unir(vias):
    """Une polilíneas por extremos coincidentes en una o más cadenas."""
    cad = [list(v) for v in vias]
    cambiado = True
    while cambiado:
        cambiado = False
        for i in range(len(cad)):
            for j in range(len(cad)):
                if i == j:
                    continue
                a, b = cad[i], cad[j]
                if a[-1] == b[0]:
                    cad[i] = a + b[1:]
                elif a[-1] == b[-1]:
                    cad[i] = a + b[::-1][1:]
                elif a[0] == b[-1]:
                    cad[i] = b + a[1:]
                elif a[0] == b[0]:
                    cad[i] = b[::-1] + a[1:]
                else:
                    continue
                del cad[j]
                cambiado = True
                break
            if cambiado:
                break
    return cad


def main(exp, html_path):
    els = json.load(open(exp, encoding='utf-8'))['elements']
    vias, nombres = [], set()
    for e in els:
        t = e.get('tags') or {}
        if e.get('type') == 'way' and e.get('geometry') and t.get('waterway') in ('river', 'stream', 'canal'):
            vias.append([(p['lon'], p['lat']) for p in e['geometry']])
            nombres.add(t.get('name', ''))
    if not vias:
        sys.exit('No hay ningún waterway=river/stream/canal con geometría en el fichero')
    cad = unir(vias)
    blob = json.dumps({'v': 1, 'l': [enc(c) for c in cad]}, separators=(',', ':'))
    html = open(html_path, encoding='utf-8').read()
    new, n = re.subn(r'/\*CARR:BEGIN\*/.*?/\*CARR:END\*/', lambda m: '/*CARR:BEGIN*/const CARR=' + blob + ';/*CARR:END*/', html, count=1, flags=re.S)
    if n != 1:
        sys.exit('No encuentro los marcadores /*CARR:BEGIN*/ ... /*CARR:END*/ en index.html')
    open(html_path, 'w', encoding='utf-8').write(new)
    print(f'Incrustado: {len(vias)} vías → {len(cad)} cadena(s) {sorted(nombres)} ({len(blob)} bytes)')
    return {'vias': len(vias)}


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
