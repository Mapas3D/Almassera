#!/usr/bin/env python3
"""Servidor Overpass de pruebas: responde con datos construidos a partir de los que ya lleva index.html.

Sirve para probar `crear_municipio.py` sin conexión ni cargar el servidor público.
"""
import http.server, json, math, random, re, threading, urllib.parse


def _dec(g):
    x, y = g[0], g[1]
    out = [{'lon': x / 1e6, 'lat': y / 1e6}]
    for i in range(2, len(g), 2):
        x += g[i]; y += g[i + 1]
        out.append({'lon': x / 1e6, 'lat': y / 1e6})
    return out


def _bloque(html, tag):
    m = re.search(rf'/\*{tag}:BEGIN\*/const \w+=(.*?);/\*{tag}:END\*/', html, re.S)
    return json.loads(m.group(1))


def fixtures(html):
    bound = _bloque(html, 'BOUND'); osm = _bloque(html, 'OSM'); ctx = _bloque(html, 'CTX'); carr = _bloque(html, 'CARR'); nat = _bloque(html, 'NAT')
    ring = bound[0]
    h = len(ring) // 2
    rel = {'type': 'relation', 'id': 1, 'tags': {'name': 'Almàssera', 'boundary': 'administrative', 'admin_level': '8'},
           'members': [{'type': 'way', 'ref': 10, 'role': 'outer', 'geometry': [{'lon': p[0], 'lat': p[1]} for p in ring[:h + 1]]},
                       {'type': 'way', 'ref': 11, 'role': 'outer', 'geometry': [{'lon': p[0], 'lat': p[1]} for p in ring[h:]]}]}
    els = []
    for i, (x, y, t) in enumerate(osm['poi']):
        els.append({'type': 'node', 'id': 1000 + i, 'lat': y / 1e6, 'lon': x / 1e6, 'tags': t})
    for i, (t, g) in enumerate(osm['hw']):
        els.append({'type': 'way', 'id': 5000 + i, 'tags': t, 'geometry': _dec(g)})
    for i, (t, g) in enumerate(osm['ww']):
        els.append({'type': 'way', 'id': 9000 + i, 'tags': t, 'geometry': _dec(g)})
    # edificios sintéticos dentro del término (en un pueblo real vendrían de OSM)
    rnd = random.Random(7)
    xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
    from_in = lambda x, y: _pip(x, y, ring)
    bld = []; k = 0
    while len(bld) < 150 and k < 20000:
        k += 1
        x = rnd.uniform(min(xs), max(xs)); y = rnd.uniform(min(ys), max(ys))
        if not from_in(x, y): continue
        dx, dy = 5e-5, 4e-5
        g = [{'lon': x, 'lat': y}, {'lon': x + dx, 'lat': y}, {'lon': x + dx, 'lat': y + dy}, {'lon': x, 'lat': y + dy}, {'lon': x, 'lat': y}]
        bld.append({'type': 'way', 'id': 700000 + len(bld), 'tags': {'building': rnd.choice(['house', 'residential', 'yes', 'industrial']), 'building:levels': str(rnd.randint(1, 4))}, 'geometry': g})
    cont = []
    for i, b in enumerate(ctx['b']):
        x, y = b[2], b[3]; g = [{'lon': x / 1e6, 'lat': y / 1e6}]
        for j in range(4, len(b), 2):
            x += b[j]; y += b[j + 1]; g.append({'lon': x / 1e6, 'lat': y / 1e6})
        g.append(g[0]); cont.append({'type': 'way', 'id': 300000 + i, 'tags': {'building': 'yes', 'building:levels': str(max(1, round(b[0] / 31)))}, 'geometry': g})
    rio = [{'type': 'way', 'id': 400000 + i, 'tags': {'waterway': 'river', 'name': 'Barranc de Carraixet'}, 'geometry': _dec(l)} for i, l in enumerate(carr['l'])]
    return {'limite': [rel], 'osm': els, 'accesos': [e for e in els if e['type'] == 'way' and e['tags'].get('name')],
            'edificios': bld, 'contexto': cont, 'rio': rio, 'nat': [{**e, 'type': 'way' if 'geometry' in e else 'node'} for e in nat]}


def _pip(x, y, ring):
    c = False; j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]; xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: c = not c
        j = i
    return c


def clasificar(q):
    if 'waterway' in q and 'river|stream|canal' in q: return 'rio'
    if 'leisure' in q and 'pitch' in q: return 'nat'
    if '"building"' in q and 'around.r' in q: return 'contexto'
    if '"building"' in q: return 'edificios'
    if 'around.r:1000' in q: return 'accesos'
    if 'out geom;' in q and 'map_to_area' not in q: return 'limite'
    return 'osm'


def servir(html):
    F = fixtures(html); pedidos = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get('Content-Length', 0))
            q = urllib.parse.parse_qs(self.rfile.read(n).decode())['data'][0]
            k = clasificar(q); pedidos.append(k)
            body = json.dumps({'version': .6, 'elements': F[k]}).encode()
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    srv = http.server.HTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f'http://127.0.0.1:{srv.server_port}/api/interpreter', pedidos
