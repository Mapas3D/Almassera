#!/usr/bin/env python3
"""Crea el atlas 3D de un municipio con un solo comando.

Uso:  python3 tools/crear_municipio.py municipios/mi_pueblo.json [--sin-descarga] [--refrescar] [--endpoint URL]

Pasos: descarga los datos de OpenStreetMap (si no están ya en datos/<slug>/), parte de index.html vaciando los datos propios
de Almàssera, incrusta límite, calles, lugares, edificios, contexto, cauce y naturaleza, genera el bloque CFG y escribe
salida/<slug>/index.html junto con un informe de lo que se ha detectado y de lo que conviene completar a mano.
"""
import json, math, os, re, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import descargar as D, embed_limite as EL, embed_osm as EO, embed_context as EC, embed_river as ER, embed_nat as EN

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NUNCA = '(?!)'
IMPORTANCIA = {'trunk': 4, 'primary': 3, 'secondary': 2, 'tertiary': 1, 'unclassified': .5, 'residential': .3}


class Rx(str):
    """Marca una cadena como expresión regular de JavaScript."""


def esc(texto):
    return re.sub(r'([.*+?^${}()|\[\]\\/])', r'\\\1', texto)


def js(v, nivel=0):
    pad = ' ' * (nivel + 1)
    if isinstance(v, Rx):
        return '/' + str(v).replace('/', '\\/') + '/i'
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if v is None:
        return 'null'
    if isinstance(v, (int, float)):
        return json.dumps(v)
    if isinstance(v, (list, tuple)):
        return '[' + ','.join(js(x, nivel) for x in v) + ']'
    if isinstance(v, dict):
        return '{' + ','.join((k if re.fullmatch(r'[A-Za-z_]\w*', k) else json.dumps(k)) + ':' + js(x, nivel) for k, x in v.items()) + '}'
    raise TypeError(type(v))


# ---------- valores por defecto y detección automática ----------
DEFECTOS = {
    'calendario': {'intensiva': [5, 8], 'sin_clase': [6, 7]},
    'horarios_defecto': {
        'colegio': {'entrada': [8.75, 9.08], 'salida': [16.25, 16.75], 'intensiva': [12.75, 13.25], 'peso': 1.6},
        'guarderia': {'entrada': [8, 9.5], 'salidas': [[12.75, 13.5], [16.5, 17.5]], 'cierra': [7]}},
    'hora_punta': {'salida': 8.5, 'regreso': 18.5, 'ancho': .55, 'coches': 24},
    'mercado': {'dias': [], 'horas': [8, 14], 'calles': None},
}


def detectar_accesos(ruta_accesos, anillos):
    """Calles con nombre que cruzan el límite municipal, ordenadas por importancia."""
    if not os.path.exists(ruta_accesos):
        return []
    puntos = {}
    for e in json.load(open(ruta_accesos, encoding='utf-8'))['elements']:
        t = e.get('tags') or {}
        g = e.get('geometry')
        if e.get('type') != 'way' or not g or not t.get('name'):
            continue
        dentro = [EO.pip((p['lon'], p['lat']), anillos) for p in g]
        if any(dentro) and not all(dentro):
            n = t['name']
            puntos[n] = puntos.get(n, 0) + IMPORTANCIA.get(t.get('highway'), 0)
    return sorted(puntos.items(), key=lambda kv: -kv[1])


def construir_cfg(c, centro, centros, accesos):
    h = {**DEFECTOS['horarios_defecto'], **c.get('horarios_defecto', {})}
    cal = {**DEFECTOS['calendario'], **c.get('calendario', {})}
    aviso = []
    # colegios y guarderías
    colegios = c.get('colegios', 'auto')
    if colegios == 'auto':
        colegios = []
        for nombre, tipo, *_ in centros:
            if tipo == 'school':
                colegios.append({'re': esc(nombre), **h['colegio'], 'horario': 'Horario estimado (jornada partida con comedor; junio y septiembre, jornada intensiva)'})
        aviso.append(f'{len(colegios)} colegio(s) detectados en OSM con horario ESTIMADO: revisa «colegios» en la configuración')
    guard = c.get('guarderias', 'auto')
    if guard == 'auto':
        guard = []
        for nombre, tipo, *_ in centros:
            if tipo == 'kindergarten':
                guard.append({'re': esc(nombre), **h['guarderia'], 'horario': 'Horario estimado'})
        aviso.append(f'{len(guard)} guardería(s) detectadas en OSM con horario ESTIMADO')
    for lista in (colegios, guard):
        for x in lista:
            x['re'] = Rx(x['re'])
    # mercado
    m = {**DEFECTOS['mercado'], **c.get('mercado', {})}
    mercado = {'dias': m['dias'], 'h': m.get('h', m.get('horas')), 'calles': Rx(m['calles'] or NUNCA)}
    # accesos y carretera principal
    acc = c.get('accesos', 'auto')
    cp = c.get('carretera_principal', 'auto')
    if acc == 'auto':
        nombres = [n for n, _ in accesos[:4]]
        acc = '|'.join(esc(n) for n in nombres) or NUNCA
        aviso.append('calles de acceso detectadas: ' + (', '.join(nombres) or 'ninguna (sin tráfico de hora punta)'))
    if cp == 'auto':
        cp = esc(accesos[0][0]) if accesos else NUNCA
    hp = {**DEFECTOS['hora_punta'], **c.get('hora_punta', {})}
    nombre = c['nombre']
    cfg = {
        'nombre': nombre, 'nombreOSM': (c.get('osm') or {}).get('nombre') or nombre,
        'centro': c.get('centro') or centro,
        'subtitulo': c.get('subtitulo', 'Atlas 3D · datos abiertos'),
        'acerca': c.get('acerca', f'<small>{nombre}: atlas 3D abierto construido con datos de OpenStreetMap y otras fuentes abiertas. Edita el texto «acerca» de la configuración.</small>'),
        'slug': c['slug'], 'contador': c.get('contador', ''), 'mdsne': c.get('mdsne', 'mdsne.tif'),
        'creditos': c.get('creditos', '© OpenStreetMap contributors · OpenFreeMap · IGN (PNOA) · AWS Terrarium · Open-Meteo · OpenSky'),
        'ortofotos': c.get('ortofotos', [['pnoa', 'Actual · PNOA (IGN)']]),
        'comparador': c.get('comparador', []),
        'destacados': [[Rx(x[0]), *x[1:]] for x in c.get('destacados', [])],
        'textosLocales': [[Rx(x[0]), *x[1:]] for x in c.get('textosLocales', [])],
        'enlacesLocales': [[Rx(x[0]), *x[1:]] for x in c.get('enlacesLocales', [])],
        'intensiva': cal['intensiva'], 'sinClase': cal['sin_clase'],
        'colegios': [{k: v for k, v in x.items()} for x in colegios],
        'guarderias': guard,
        'poiExtra': c.get('poi_extra', []),
        'mercado': mercado,
        'accesos': Rx(acc), 'carreteraPrincipal': Rx(cp),
        'horaPunta': {'salida': hp['salida'], 'regreso': hp['regreso'], 'ancho': hp['ancho'], 'coches': hp['coches']},
        'mapillary': c.get('mapillary_token', ''), 'proxy': c.get('proxy', ''),
    }
    return cfg, aviso


COMENTARIOS = {'nombre': 'Nombre', 'centro': 'Centro del mapa [lon, lat]', 'colegios': 'Colegios (horarios en horas decimales)',
               'mercado': 'Mercado ambulante (días: 0 = domingo … 6 = sábado)', 'accesos': 'Calles de entrada al núcleo (tráfico de hora punta)',
               'mapillary': 'Servicios externos'}


def cfg_a_js(cfg):
    lineas = ['const CFG={']
    for k, v in cfg.items():
        if k in COMENTARIOS:
            lineas.append(f' // --- {COMENTARIOS[k]}')
        lineas.append(f' {k}:{js(v)},')
    lineas[-1] = lineas[-1].rstrip(',')
    lineas.append('};')
    return '\n'.join(lineas) + '\n'


# ---------- plantilla: index.html sin los datos propios de Almàssera ----------
VACIOS = [  # (regex de la línea, sustituto)
    (r'^const LIDV=.*$', 'const LIDV=null;'),
    (r'^const PARC=.*$', 'const PARC={"o":[0,0],"p":[]};'),
    (r'^const TREES=.*$', 'const TREES={"o":[0,0],"t":[]};'),
    (r'^const METRO_SIM=.*$', 'const METRO_SIM=null;'),
    (r'^const METRO_DATA=.*$', 'const METRO_DATA=null;'),
]


def plantilla(html, conservar=()):
    for pat, vacio in VACIOS:
        nombre = re.match(r'\^const (\w+)', pat).group(1)
        if nombre in conservar:
            continue
        html, n = re.subn(pat, vacio, html, count=1, flags=re.M)
        if n != 1:
            raise SystemExit(f'No encuentro la constante {nombre} en index.html')
    for tag, vacio in (('OSM', 'const OSM=null;'), ('CTX', 'const CTX=null;'), ('CARR', 'const CARR=null;'), ('NAT', 'const NAT=[];')):
        html = re.sub(rf'/\*{tag}:BEGIN\*/.*?/\*{tag}:END\*/', lambda m, v=vacio, t=tag: f'/*{t}:BEGIN*/{v}/*{t}:END*/', html, count=1, flags=re.S)
    return html


def principal(ruta_cfg, sin_descarga=False, refrescar=False, endpoint=D.ENDPOINT, raiz=RAIZ):
    c = json.load(open(ruta_cfg, encoding='utf-8'))
    slug = c['slug']
    datos = os.path.join(raiz, 'datos', slug)
    print(f'== {c["nombre"]} ({slug}) ==')
    if not sin_descarga:
        print('1. Descarga de datos de OpenStreetMap')
        D.descargar(c, datos, endpoint, refrescar)
    else:
        print('1. Descarga omitida (se usan los ficheros de', datos + ')')
    f = lambda n: os.path.join(datos, n + '.json')
    if not os.path.exists(f('limite')):
        sys.exit(f'Falta {f("limite")}; no se puede continuar')
    html = plantilla(open(os.path.join(raiz, 'index.html'), encoding='utf-8').read(), c.get('conservar', []))
    sal = os.path.join(raiz, 'salida', slug)
    os.makedirs(sal, exist_ok=True)
    destino = os.path.join(sal, 'index.html')
    open(destino, 'w', encoding='utf-8').write(html)

    print('2. Límite municipal')
    lim = EL.embed(f('limite'), destino)
    anillos = EO.load_bound(open(destino, encoding='utf-8').read())

    print('3. Detección automática')
    accesos = detectar_accesos(f('accesos'), anillos)
    # los lugares se leen antes de generar CFG para detectar colegios
    tmp = EO.embed([f('osm')] + ([f('edificios')] if os.path.exists(f('edificios')) else []), destino, accesos=None if not accesos else '|'.join(esc(n) for n, _ in accesos[:4]), verbose=False)
    cfg, aviso = construir_cfg(c, lim['centro'], tmp['centros'], accesos)
    for a in aviso:
        print('  ·', a)
    txt = open(destino, encoding='utf-8').read()
    txt, n = re.subn(r'/\*CFG:BEGIN\*/.*?/\*CFG:END\*/', lambda m: '/*CFG:BEGIN*/\n' + cfg_a_js(cfg) + '/*CFG:END*/', txt, count=1, flags=re.S)
    if n != 1:
        sys.exit('No encuentro los marcadores /*CFG:BEGIN*/ ... /*CFG:END*/')
    nombre = c['nombre']
    txt = re.sub(r'<title>.*?</title>', f'<title>{nombre} · Atlas 3D</title>', txt, count=1)
    txt = re.sub(r'(<meta name="description" content=")[^"]*(")', rf'\g<1>Atlas 3D abierto de {nombre}: edificios, calles, sol real, meteorología y simulación de la vida del municipio con datos abiertos.\g<2>', txt, count=1)
    open(destino, 'w', encoding='utf-8').write(txt)

    print('4. Datos de OpenStreetMap')
    acc_re = cfg['accesos']
    res = EO.embed([f('osm')] + ([f('accesos')] if os.path.exists(f('accesos')) else []) + ([f('edificios')] if os.path.exists(f('edificios')) else []), destino, accesos=str(acc_re))
    res_ctx = res_rio = res_nat = None
    if os.path.exists(f('contexto')):
        print('5. Edificios de los municipios vecinos')
        res_ctx = EC.main(f('contexto'), destino)
    if os.path.exists(f('rio')):
        print('6. Cauce principal')
        ER.main(f('rio'), destino)
        res_rio = True
    if os.path.exists(f('nat')):
        print('7. Naturaleza e instalaciones deportivas')
        res_nat = EN.embed(f('nat'), destino)
    informe(sal, c, lim, res, res_ctx, res_rio, res_nat, aviso, cfg)
    print(f'\nListo: {destino}  ({os.path.getsize(destino)//1024} KB)')
    return destino


def informe(sal, c, lim, res, ctx, rio, nat, aviso, cfg):
    L = [f'# Informe de {c["nombre"]}', '',
         f'- Límite: {lim["area_km2"]} km² · centro {cfg["centro"]}',
         f'- Calles y caminos: {res["calles"]} · lugares y paradas: {res["poi"]} · acequias: {res["acequias"]} · edificios OSM del término: {res["edificios"]}',
         f'- Edificios de municipios vecinos: {"sí" if ctx else "no"} · cauce principal: {"sí" if rio else "no"} · naturaleza: {nat["elementos"] if nat else 0} elementos', '',
         '## Detectado automáticamente (revísalo)', *[f'- {a}' for a in aviso], '',
         '## Conviene completar a mano (en el fichero de configuración)',
         '- `acerca`: el texto de presentación y los enlaces de interés.',
         '- `colegios` y `guarderias`: horarios reales (los detectados llevan horario estimado).',
         '- `mercado`: días, horas y calles (por defecto no hay mercado).',
         '- `destacados`, `textosLocales`, `enlacesLocales`: lugares con modelo 3D, descripciones y enlaces.',
         '- `mapillary_token` (fotos de calle) y `proxy` (incidencias DGT, trenes y vuelos).', '',
         '## Datos opcionales que mejoran el resultado',
         '- **Alturas reales de los edificios**: sin LiDAR ni Catastro se usan las alturas de OSM o estimadas por tipo. Con un LiDAR (MDSNE) coloca el archivo y pon su nombre en `mdsne`.',
         '- **Metro/tren**: necesita GTFS convertido a `METRO_DATA` y `METRO_SIM` (no automatizado todavía).',
         '- **Parcelas catastrales** (`PARC`) y **árboles** (`TREES`) a partir del Catastro y del LiDAR (no automatizado todavía).']
    open(os.path.join(sal, 'informe.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    ep = D.ENDPOINT
    if '--endpoint' in a:
        i = a.index('--endpoint'); ep = a[i + 1]; del a[i:i + 2]
    principal(a[0], '--sin-descarga' in a, '--refrescar' in a, ep)
