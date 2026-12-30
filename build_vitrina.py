#!/usr/bin/env python3
"""VITRINA de remates de Tramirapi (https://tramirapi.com/remates/), aprobada por Víctor el 20/12/2026.
Arma index.html con TODOS los remates que siguen abiertos (inscripción vigente en REMAJU) o por realizarse (SUNAT),
a partir de remates.json, del cronograma de cada edición (AAAA-MM-DD/index.html) y de otros/sunat.json.
- Plantilla: vitrina/plantilla.html (diseño de Claude Design, página «Remates»). Huecos: __DATOS__, __HOY__, __N__,
  __RADAR__ (edición más reciente) e __INDECOPI__.
- vitrina/curado.json guarda lo revisado a mano por remate (lugar, tipo, cargas resumidas, semáforo y motivo, convocatoria).
  Lo que no esté ahí se calcula con reglas. Si corriges a mano un remate, edítalo en curado.json: manda sobre las reglas.
- Desde el 29/12/2026 (decisión de Víctor) ya no se crean páginas diarias /AAAA-MM-DD/: los remates nuevos se agregan a
  datos/remaju.json (agrega_remaju.py) con su cronograma y solo se publican aquí. Las páginas diarias anteriores quedan
  como archivo (sus remates siguen entrando por remates.json y su cronograma).
Se ejecuta al final de build_indice.py (después de build_marca_tramirapi.py). Uso manual: python3 build_vitrina.py
"""
import re, json, html, glob, os, datetime
try:
    from zoneinfo import ZoneInfo
    HOY = datetime.datetime.now(ZoneInfo('America/Lima')).date()
except Exception:
    HOY = (datetime.datetime.utcnow() - datetime.timedelta(hours=5)).date()
if os.environ.get('VITRINA_HOY'):
    HOY = datetime.date.fromisoformat(os.environ['VITRINA_HOY'])
REMAJU_URL = 'https://remaju.pj.gob.pe/remaju/pages/publico/remateExterno.xhtml'
CUR = json.load(open('vitrina/curado.json', encoding='utf-8')) if os.path.isfile('vitrina/curado.json') else {}


def num(s):
    m = re.search(r'[\d,]+(?:\.\d+)?', s or '')
    return float(m.group(0).replace(',', '')) if m else 0.0


def fecha(ddmm, ref):
    d, m = int(ddmm[:2]), int(ddmm[3:5])
    y = ref.year + (1 if m < ref.month - 6 else 0) - (1 if m > ref.month + 6 else 0)
    return datetime.date(y, m, d)


def nums(txt):
    """«26375 al 26408» o «26496, 26497 y 26521» -> lista de números."""
    out = []
    for a, b in re.findall(r'(\d{5}) al (\d{5})', txt):
        out += [str(n) for n in range(int(a), int(b) + 1)]
    txt2 = re.sub(r'\d{5} al \d{5}', ' ', txt)
    out += re.findall(r'\d{5}', txt2)
    return out


def cronograma(ed):
    """{numero: (cierre_inscripcion, 'dd/mm al dd/mm' de ofertas)} de una edición."""
    s = open(os.path.join(ed, 'index.html'), encoding='utf-8').read()
    ref = datetime.date.fromisoformat(ed)
    res, ofe = {}, {}
    for de, tt in re.findall(r'<div class="tl"[^>]*data-e="([^"]+)"[^>]*><div class="tt">([^<]*)', s):
        et = [x.split(',') for x in de.split('|')]
        o = '%s al %s' % (et[2][0][8:10] + '/' + et[2][0][5:7], et[2][1][8:10] + '/' + et[2][1][5:7]) if len(et) > 2 else ''
        for n in nums(html.unescape(tt)):
            ofe[n] = o
            res[n] = datetime.date.fromisoformat(et[0][1])
    t = html.unescape(re.sub(r'<[^>]+>', ' | ', s))
    t = re.sub(r'(\s*\|\s*)+', ' | ', t)
    m = re.search(r'Inscripci[oó]n \| (\d\d/\d\d) al (\d\d/\d\d)(.*?)\| 2\. Validaci', t)
    gen_fin, o_gen = None, ''
    if m:
        gen_fin = fecha(m.group(2), ref)
        for grupo, a, b in re.findall(r'((?:\d{5}(?: al |, | y ))*\d{5}): (\d\d/\d\d) al (\d\d/\d\d)', m.group(3)):
            for n in nums(grupo):
                res.setdefault(n, fecha(b, ref))
    mo = re.search(r'Ofertas \| (\d\d/\d\d al \d\d/\d\d)', t)
    if mo: o_gen = mo.group(1)
    return res, ofe, gen_fin, o_gen


def categoria(txt):
    t = txt.lower()
    if re.search(r'departamento|dpto|duplex|dúplex|flat', t): return 'Departamento'
    if re.search(r'estacionamiento|cochera|dep[oó]sito', t): return 'Estacionamiento'
    if re.search(r'local|tienda|oficina|stand|puesto', t): return 'Local'
    if re.search(r'casa|vivienda|inmueble|edificio|construcci', t): return 'Casa'
    if re.search(r'terreno|lote|parcela|predio|fundo|chacra|r[uú]stico', t): return 'Terreno'
    return 'Otro'


def semaforo_pj(cargas):
    c = (cargas or '').lower()
    if not c.strip() or re.search(r'no registra|sin cargas|ninguna', c):
        return 'verde', 'REMAJU no registra cargas inscritas.'
    if 'nulidad' in c: return 'rojo', 'Hay una demanda de nulidad anotada.'
    if re.search(r'no inscrit|sin inscribir', c): return 'rojo', 'El inmueble o la hipoteca no están inscritos.'
    if 'arqueol' in c: return 'rojo', 'Hay una afectación arqueológica.'
    if 'usufructo' in c: return 'rojo', 'Hay un usufructo: otra persona puede usar el inmueble.'
    if re.search(r'acciones y derechos|cuota ideal|% de|porcentaje', c): return 'rojo', 'Se remata solo una parte (acciones y derechos) del inmueble.'
    if re.search(r'copropietari', c): return 'amarillo', 'Las cargas recaen sobre derechos de copropietarios.'
    nh = len(re.findall(r'hipoteca', c)) + (2 if re.search(r'tres hipotecas', c) else 1 if re.search(r'dos hipotecas', c) else 0)
    if 'anticresis' in c: return 'amarillo', 'Hay una anticresis: un tercero podría tener la posesión.'
    if re.search(r'tchn|t[ií]tulo de cr[eé]dito hipotecario|t[ií]tulo negociable', c): return 'amarillo', 'La hipoteca respalda un título negociable: hay que ver quién lo tiene.'
    if re.search(r'cedid|cesi[oó]n|fideicomiso', c): return 'amarillo', 'La deuda fue cedida a otro acreedor.'
    if re.search(r'otro inmueble|tambi[eé]n grava|mismo expediente', c) and 'mismo expediente' not in c: return 'amarillo', 'La hipoteca también grava otro inmueble.'
    if re.search(r'verific|no indica|confirmar|sunarp', c): return 'amarillo', 'Hay datos por confirmar en SUNARP.'
    if nh >= 3: return 'amarillo', 'Hay varias hipotecas de distintos acreedores.'
    partes = [p for p in re.split(r';', c) if p.strip()]
    if len(partes) >= 2 and not re.search(r'mismo expediente', partes[-1]): return 'amarillo', 'Hay más de una carga inscrita.'
    return 'verde', 'Solo figura la carga de quien pide el remate.'


def semaforo_sunat(r):
    c = (r.get('cargas') or '').lower()
    if r.get('acciones') or 'acciones y derechos' in (r.get('titulo') or '').lower():
        return 'rojo', 'Se remata solo una parte (acciones y derechos) del inmueble.'
    if re.search(r'hipoteca|otros acreedores|embargos? de terceros', c): return 'amarillo', 'Hay cargas de otros acreedores.'
    if 'no se indican' in c or not c.strip(): return 'amarillo', 'Hay datos por confirmar en SUNARP.'
    return 'verde', 'Solo figura el embargo de SUNAT.'


def conv_pj(base, tas):
    if not tas: return 0
    q = base / tas
    for n, v in ((1, 2 / 3), (2, 2 / 3 * 0.85), (3, 2 / 3 * 0.85 * 0.85)):
        if abs(q - v) < 0.012: return n
    return 0


def lugar_sunat(r):
    m = re.search(r'distrito de ([a-záéíóúñ .]+?)(?:,| con| -|–|$| provincia| departamento)', (r.get('titulo') or '').lower())
    reg = r.get('region') or ''
    if m: return m.group(1).strip().title().replace(' De ', ' de ').replace(' Del ', ' del ') + ', ' + reg
    return (r.get('dependencia') or reg) + ', ' + reg


def sol(n, mon):
    return '%s %s' % (mon, f'{n:,.2f}')


datos = []
idx = json.load(open('remates.json', encoding='utf-8'))
eds = sorted({r[4] for r in idx['remates']}, reverse=True)
recientes = [e for e in eds if (HOY - datetime.date.fromisoformat(e)).days <= 25 and os.path.isfile(os.path.join(e, 'index.html'))]
crono = {e: cronograma(e) for e in recientes}
# Remates publicados sin página diaria (desde el 29/12/2026): su cronograma está en datos/remaju.json.
DAT = {}
if os.path.isfile('datos/remaju.json'):
    for x in json.load(open('datos/remaju.json', encoding='utf-8')).get('remates', []):
        oi, of = x['ofertas_ini'], x['ofertas_fin']
        DAT[x['id']] = (datetime.date.fromisoformat(x['ins_fin']), oi[8:10] + '/' + oi[5:7] + ' al ' + of[8:10] + '/' + of[5:7])
vistos = set()
for r in idx['remates']:
    numero, ubic, inm, base, ed = r[0], r[1], r[2], r[3], r[4]
    if numero in vistos: continue
    if ed in crono:
        res, ofe, gen_fin, o_gen = crono[ed]
        cierre = res.get(numero) or gen_fin
    elif numero in DAT and not os.path.isfile(os.path.join(ed, 'index.html')):
        cierre, o_gen = DAT[numero]; ofe = {}
    else:
        continue
    if not cierre or cierre < HOY: continue
    vistos.add(numero)
    tas, inc, obl, aran, part, exp, resol, cargas, dire = (r[6:15] + [''] * 9)[:9]
    mon = 'US$' if base.strip().startswith('US') else 'S/'
    sem, mot = semaforo_pj(cargas)
    reg = ubic.split(',')[-1].strip() if ',' in ubic else ubic
    x = {'id': numero, 'lugar': ubic, 'region': reg, 'tipo': inm, 'cat': categoria(inm), 'dir': dire or ubic, 'mon': mon,
         'base': base, 'tas': tas, 'oblaje': obl, 'arancel': aran, 'baseN': num(base), 'oblN': num(obl), 'aranN': num(aran),
         'partida': part, 'exp': exp, 'cargas': cargas or 'REMAJU no registra cargas inscritas', 'sem': sem, 'motivo': mot,
         'cierre': cierre.isoformat(), 'ofertas': ofe.get(numero) or o_gen, 'conv': conv_pj(num(base), num(tas)), 'edicion': ed,
         'fuente': 'REMAJU', 'url': REMAJU_URL}
    x.update(CUR.get(numero, {}))
    datos.append(x)

if os.path.isfile('otros/sunat.json'):
    for r in json.load(open('otros/sunat.json', encoding='utf-8')).get('remates', []):
        try: f = datetime.date.fromisoformat(r.get('fecha', ''))
        except ValueError: continue
        if f < HOY: continue
        sid = 'S-' + str(r['id'])
        sem, mot = semaforo_sunat(r)
        tit = (r.get('titulo') or r.get('tipo') or '').strip()
        tit = tit[0].upper() + tit[1:].lower() if tit else ''
        conv = {'1.ª': 1, '2.ª': 2, '3.ª': 3}.get(r.get('convocatoria') or '', 0)
        x = {'id': sid, 'lugar': lugar_sunat(r), 'region': r.get('region') or '', 'tipo': (tit[:150] + '…') if len(tit) > 150 else tit,
             'cat': categoria((r.get('tipo') or '') + ' ' + tit), 'dir': tit, 'mon': 'S/', 'base': sol(r.get('base') or 0, 'S/'),
             'tas': sol(r.get('tasacion') or 0, 'S/'), 'oblaje': '', 'arancel': '', 'baseN': float(r.get('base') or 0), 'oblN': 0, 'aranN': 0,
             'partida': r.get('partida') or 'no indicada', 'exp': '', 'cargas': r.get('cargas') or 'No se indican en el aviso',
             'sem': sem, 'motivo': mot, 'cierre': f.isoformat(), 'hora': r.get('hora') or '', 'ofertas': r.get('sistema') or 'ver aviso',
             'conv': conv, 'edicion': '', 'fuente': 'SUNAT', 'local': r.get('local') or '', 'igv': r.get('igv') or '', 'url': r.get('url') or ''}
        x.update(CUR.get(sid, {}))
        datos.append(x)

datos.sort(key=lambda x: (x['cierre'], x.get('hora') or '', x['id']))
indecopi = 0
if os.path.isfile('otros/indecopi.json'):
    indecopi = len(json.load(open('otros/indecopi.json', encoding='utf-8')).get('proximos') or [])
t = open('vitrina/plantilla.html', encoding='utf-8').read()
eds_pag = [e for e in eds if os.path.isfile(os.path.join(e, 'index.html'))]
radar = '/remates/%s/' % eds_pag[0] if eds_pag else '/remates/buscar/'
t = (t.replace('__DATOS__', json.dumps(datos, ensure_ascii=False, separators=(',', ':')))
      .replace('__HOY__', HOY.isoformat()).replace('__N__', str(len(datos))).replace('__RADAR__', radar)
      .replace('__INDECOPI__', str(indecopi)))
open('index.html', 'w', encoding='utf-8').write(t)
c = {}
for x in datos: c[x['fuente']] = c.get(x['fuente'], 0) + 1
print('vitrina:', len(datos), 'remates', c, '· hoy', HOY.isoformat(), '· radar', radar)
