#!/usr/bin/env python3
"""Prueba de punta a punta de tools/crear_municipio.py con un Overpass simulado (sin red).

Uso:  python3 tests/test_pipeline.py
Crea el atlas de «Almàssera» desde cero en una carpeta temporal y comprueba que cada bloque queda incrustado y que el JavaScript es válido.
"""
import json, os, re, shutil, subprocess, sys, tempfile
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, 'tests')); sys.path.insert(0, os.path.join(RAIZ, 'tools'))
import mock_overpass, crear_municipio as CM

html = open(os.path.join(RAIZ, 'index.html'), encoding='utf-8').read()
srv, endpoint, pedidos = mock_overpass.servir(html)
tmp = tempfile.mkdtemp()
shutil.copy(os.path.join(RAIZ, 'index.html'), tmp)
os.makedirs(os.path.join(tmp, 'municipios'))
cfg = {'nombre': 'Almàssera', 'slug': 'prueba', 'osm': {'nombre': 'Alm[aà]ssera'}, 'rio': {'nombre': 'Carraixet'},
       'subtitulo': 'Prueba de replicación', 'mercado': {'dias': [3], 'horas': [7, 14], 'calles': 'carraixet'}}
ruta = os.path.join(tmp, 'municipios', 'prueba.json'); json.dump(cfg, open(ruta, 'w'))
destino = CM.principal(ruta, endpoint=endpoint, raiz=tmp)
out = open(destino, encoding='utf-8').read()
js = re.findall(r'<script>(.*?)</script>', out, re.S)[-1]
open(os.path.join(tmp, 'main.js'), 'w', encoding='utf-8').write(js)
ok = True
def check(nombre, cond):
    global ok; ok &= bool(cond); print(('  OK  ' if cond else '  FALLA ') + nombre)
print('\nComprobaciones')
check('consultas a Overpass: ' + ', '.join(sorted(set(pedidos))), set(pedidos) >= {'limite', 'osm', 'accesos', 'edificios', 'contexto', 'rio', 'nat'})
check('JavaScript válido (node --check)', subprocess.run(['node', '--check', os.path.join(tmp, 'main.js')], capture_output=True).returncode == 0)
check('sin datos de Almàssera en el código (LIDV nulo)', 'const LIDV=null;' in out and 'const METRO_DATA=null;' in out)
for tag, q in [('OSM', r'"hw":\[\['), ('CTX', r'"b":\[\['), ('CARR', r'"l":\[\['), ('NAT', r'"leisure"'), ('BOUND', r'\[\[\[')]:
    check(f'bloque {tag} con datos', re.search(rf'/\*{tag}:BEGIN\*/.*?{q}.*?/\*{tag}:END\*/', out, re.S))
check('edificios del término desde OSM', '"bld":[[' in out)
check('colegios y guarderías detectados', 'Pati-Pati' in out and 'Yocris' in out)
check('subtítulo y nombre', 'Prueba de replicación' in out and '<title>Almàssera · Atlas 3D</title>' in out)
print('\nInforme generado:\n' + open(os.path.join(os.path.dirname(destino), 'informe.md'), encoding='utf-8').read())
shutil.copy(destino, '/tmp/replica_index.html')
print('Copia para probar en el navegador: /tmp/replica_index.html')
sys.exit(0 if ok else 1)
