#!/usr/bin/env python3
"""«Radar financiero de remates» (decisión de Víctor, 16/12/2026).
Convierte cada edición de remates (raíz y carpetas AAAA-MM-DD/) en un radar financiero:
  - título «Radar financiero de remates» y marca «Radar financiero» en la cabecera;
  - panel del día con indicadores agregados (bases, ejecución de garantías, cartera cedida, acreedores, antigüedad);
  - en cada ficha: etiquetas y los indicadores «garantía por cada 100 de hipoteca», «recupero a precio base»,
    duración del proceso y acreedor principal;
  - llamados por público (deudor, acreedor, inversionista) y aviso de información referencial.
Es idempotente: todo va entre marcadores <!--rx-->, <!--radar-panel--> y <!--radar-cta--> y se regenera en cada ejecución.
Lo ejecuta build_indice.py al final (no hace falta llamarlo aparte). Uso manual: python3 build_radar.py (desde la raíz del repo).
Las cifras se calculan SOLO con los datos publicados en REMAJU; cuando no son comparables (otra moneda, hipoteca compartida
o prorrateada, remate de derechos y acciones, montos ambiguos) se muestra «no calculable» en lugar de inventar.
"""
import re, os, glob, html
from collections import Counter

WA = 'https://wa.me/51927995630?text='
def q(t):
    from urllib.parse import quote
    return WA + quote(t)

def cl(t):
    return html.unescape(re.sub(r'<.*?>', '', t or '')).strip()

MONEY = re.compile(r'(US\$|S/)\s*([\d,]+(?:\.\d+)?)')
def money(t):
    m = MONEY.search(t or '')
    return (m.group(1), float(m.group(2).replace(',', ''))) if m else (None, None)

def fmt(cur, v):
    return f'{cur} {v:,.0f}'

NUM = {'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5}

def hipotecas(cargas, cur_tas):
    """Suma de los topes de hipoteca en la moneda de la tasación; None si no es comparable."""
    low = cargas.lower()
    if 'ipoteca' not in low or any(k in low for k in ('la misma', 'prorrat', 'porcentaje', 'junto con', 'también grava', 'conjuntamente', 'en conjunto')):
        return None
    total, found = 0.0, False
    for seg in re.split(r';', cargas):
        sl = seg.lower()
        if 'ipoteca' not in sl or sl.strip().startswith('anotación'):
            continue
        # solo la parte de la hipoteca (antes de «embargo», si lo hubiera en el mismo segmento)
        seg_h = re.split(r'embargo', seg, flags=re.I)[0]
        ams = MONEY.findall(seg_h)
        if not ams:
            continue
        curs = {c for c, _ in ams}
        if curs != {cur_tas}:
            return None
        vals = [float(v.replace(',', '')) for _, v in ams]
        if 'ampliad' in sl:
            if len(vals) > 2:
                return None
            total += vals[-1]
        elif 'cada una' in sl:
            m = re.search(r'\b(dos|tres|cuatro|cinco)\s+hipotecas', sl)
            if not m or len(vals) != 1:
                return None
            total += vals[0] * NUM[m.group(1)]
        else:
            total += sum(vals)
        found = True
    return total if found and total > 0 else None

ACREEDORES = [
    (r'BBVA', 'BBVA'), (r'Banco de Cr[eé]dito|\bBCP\b', 'BCP'), (r'Interbank', 'Interbank'), (r'Scotiabank', 'Scotiabank'),
    (r'BanBif|Interamericano', 'BanBif'), (r'Pichincha', 'Banco Pichincha'), (r'Mibanco', 'Mibanco'), (r'GNB', 'Banco GNB'),
    (r'Hipotecaria Sura', 'Hipotecaria Sura'), (r'Edpyme\s+([A-ZÁÉÍÓÚ][\wáéíóú]+)', None), (r'Banco de Comercio', 'Banco de Comercio'), (r'\bSAT\b', 'SAT'), (r'Banco de Materiales', 'Banco de Materiales'),
    (r'Caja\s+(?:Municipal\s+(?:de\s+)?)?([A-ZÁÉÍÓÚ][\wáéíóú]+)', None), (r'Financiera\s+([A-ZÁÉÍÓÚ][\wáéíóú]+)', None),
    (r'[Cc]ooperativa|COOPAC|Coopac', 'Cooperativa'), (r'SUNAT', 'SUNAT'), (r'fideicomiso', 'Fideicomiso'),
    (r'particular', 'Particulares'), (r'caja municipal', 'Caja municipal'), (r'otro banco|una financiera|una empresa', None),
]
def acreedores(cargas):
    hits = []
    for rx, name in ACREEDORES:
        for m in re.finditer(rx, cargas):
            if name is None:
                if rx.startswith('Caja'):
                    nm = 'Caja ' + m.group(1)
                elif rx.startswith('Financiera'):
                    nm = 'Financiera ' + m.group(1)
                elif rx.startswith('Edpyme'):
                    nm = 'Edpyme ' + m.group(1)
                else:
                    nm = m.group(0).capitalize()
            else:
                nm = name
            hits.append((m.start(), nm))
    seen, out = set(), []
    for _, nm in sorted(hits):
        if nm not in seen:
            seen.add(nm); out.append(nm)
    return out

def principal(acr):
    # el acreedor principal es el primero que no es un vehículo de cesión
    for a in acr:
        if a not in ('Fideicomiso',):
            return a
    return acr[0] if acr else ''

def analiza(art, year_ed):
    num = cl((re.search(r'<span class="cn">(.*?)</span>', art) or [None, ''])[1])
    tipo = cl((re.search(r'<h3>(.*?)</h3>', art, re.S) or [None, ''])[1])
    tas_t = cl((re.search(r'<span>(Tasación[^<]*)</span>', art) or [None, ''])[1])
    base_t = cl((re.search(r'<b>(Base[^<]*)</b>', art) or [None, ''])[1])
    cx = cl((re.search(r'<p class="cx">(.*?)</p>', art, re.S) or [None, ''])[1])
    cargas = cl((re.search(r'<p class="cg">(.*?)</p>', art, re.S) or [None, ''])[1]).replace('Cargas:', '').strip()
    cur, tas = money(tas_t); curb, base = money(base_t)
    exp = re.search(r'Exp\.\s+\d+-(\d{4})-', cx)
    anio = int(exp.group(1)) if exp else None
    materia = cx.split('·')[-1].strip() if '·' in cx else ''
    ejec = 'garant' in materia.lower()
    parcial = '%' in tipo or 'derechos y acciones' in (tipo + cargas).lower()
    hip = hipotecas(cargas, cur) if (cur and tas and not parcial) else None
    acr = acreedores(cargas)
    d = dict(num=num, cur=cur, tas=tas, base=base, anio=anio, dur=(year_ed - anio) if anio else None, ejec=ejec,
             parcial=parcial, hip=hip, acr=acr, princ=principal(acr), cedida='cedid' in cargas.lower(),
             sin_cargas=(not cargas) or bool(re.search(r'sin cargas|no registra', cargas, re.I)),
             n_embargos=len(re.findall(r'embargo', cargas, re.I)))
    d['cob'] = round(tas / hip * 100) if hip and tas else None
    d['rec'] = round(base / hip * 100) if hip and base and curb == cur else None
    d['hip_mayor'] = bool(hip and tas and hip > tas)
    d['varios'] = len([a for a in acr if a != 'Fideicomiso']) >= 3
    return d

RX_CSS = ('<style>.rx{margin:12px 0 10px;padding:12px 14px;background:#F2F5FB;border:1px solid #DFE3EA;border-left:3px solid #2A4A9C}'
          '.rx .tg{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:9px}.rx .tg span{font:600 11.5px Inter,system-ui,sans-serif;padding:3px 9px;border-radius:12px;background:#fff;border:1px solid #C9D3EC;color:#20397A}'
          '.rx .tg .r{background:#FDECEC;border-color:#F3B6B6;color:#9B1C1C}.rx .tg .a{background:#FFF4E0;border-color:#F5CD8A;color:#8A4B00}.rx .tg .v{background:#E7F6EC;border-color:#A9DDB9;color:#17643A}'
          '.rx .kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}.rx .kp div{min-width:0}.rx .kp small{display:block;font:600 10.5px Inter,system-ui,sans-serif;letter-spacing:.6px;text-transform:uppercase;color:#5A6470}'
          '.rx .kp b{display:block;font:500 22px Newsreader,Georgia,serif;color:#0E1216;line-height:1.15}.rx .kp i{font-style:normal;font:500 12px Inter,system-ui,sans-serif;color:#5A6470}'
          '.rx .bar{height:6px;background:#DFE3EA;border-radius:3px;margin-top:4px;overflow:hidden}.rx .bar u{display:block;height:100%;background:#2A4A9C}.rx .bar u.lo{background:#C0392B}.rx .bar u.md{background:#E08A00}'
          '.rx .nt{margin:8px 0 0;font:12px Inter,system-ui,sans-serif;color:#5A6470}@media print{.rx{break-inside:avoid}}</style>')

def bar(v):
    w = max(2, min(100, v)); c = 'lo' if v < 40 else 'md' if v < 75 else ''
    return f'<div class="bar"><u class="{c}" style="width:{w}%"></u></div>'

def ficha(d):
    tags = []
    if d['ejec']: tags.append(('', 'Ejecución de garantías'))
    if d['princ']: tags.append(('', 'Acreedor: ' + d['princ']))
    if d['cedida']: tags.append(('a', 'Cartera cedida'))
    if d['hip_mayor']: tags.append(('r', 'Hipoteca mayor que la tasación'))
    if d['dur'] is not None and d['dur'] >= 5: tags.append(('a', f'Proceso de {d["dur"]} años'))
    if d['varios']: tags.append(('r', 'Varios acreedores'))
    if d['n_embargos'] and not d['varios']: tags.append(('a', 'Con embargo' + ('s' if d['n_embargos'] > 1 else '')))
    if d['parcial']: tags.append(('a', 'Solo derechos y acciones'))
    if d['sin_cargas']: tags.append(('v', 'Sin cargas declaradas'))
    kp = []
    if d['cob'] is not None:
        kp.append(f'<div><small>Garantía por cada 100 de hipoteca</small><b>{d["cob"]}<i> / 100</i></b>{bar(d["cob"])}</div>')
        kp.append(f'<div><small>Recupero a precio base</small><b>{d["rec"]}<i> de cada 100</i></b>{bar(d["rec"])}</div>')
    else:
        kp.append('<div><small>Garantía por cada 100 de hipoteca</small><b style="font-size:15px">No calculable</b><i>revisa las cargas</i></div>')
    if d['tas'] and d['base']:
        kp.append(f'<div><small>Castigo del remate</small><b>{fmt(d["cur"], d["tas"] - d["base"])}</b><i>tasación menos base</i></div>')
    if d['dur'] is not None:
        kp.append(f'<div><small>Duración del proceso</small><b>{d["dur"]}<i> {"año" if d["dur"] == 1 else "años"}</i></b><i>expediente de {d["anio"]}</i></div>')
    nota = ''
    if d['cob'] is not None:
        nota = '<p class="nt">La hipoteca «hasta» es el tope del gravamen, no necesariamente la deuda. Indicadores calculados con datos de REMAJU.</p>'
    return ('<!--rx--><div class="rx"><div class="tg">' + ''.join(f'<span class="{c}">{html.escape(t)}</span>' for c, t in tags) +
            '</div><div class="kp">' + ''.join(kp) + '</div>' + nota + '</div><!--/rx-->')

PANEL_CSS = ('<style>.rdp{margin:26px 0 6px;padding:22px 24px;background:#0E1216;color:#F4F5F7;border-radius:4px}.rdp .k{font:600 11px Inter,system-ui,sans-serif;letter-spacing:1.4px;text-transform:uppercase;color:#8FA4D8}'
             '.rdp h2{font:500 clamp(24px,3.6vw,32px)/1.1 Newsreader,Georgia,serif;margin:4px 0 4px;color:#fff;border:0;padding:0}.rdp>p{margin:0 0 16px;color:#C3C9D4;font-size:14.5px;max-width:720px}'
             '.rdp .g{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:#2A3340;border:1px solid #2A3340}.rdp .g div{background:#0E1216;padding:12px 14px}'
             '.rdp small{display:block;font:600 10.5px Inter,system-ui,sans-serif;letter-spacing:.7px;text-transform:uppercase;color:#8FA4D8}.rdp b{display:block;font:500 26px Newsreader,Georgia,serif;color:#fff;line-height:1.15;margin-top:2px}'
             '.rdp i{font-style:normal;font:12.5px Inter,system-ui,sans-serif;color:#AEB6C4}.rdp .ac{margin-top:14px;font:13.5px Inter,system-ui,sans-serif;color:#DCE1EA}.rdp .ac b{display:inline;font:600 13.5px Inter,system-ui,sans-serif;color:#fff}'
             '@media(max-width:860px){.rdp .g{grid-template-columns:repeat(2,1fr)}}@media(max-width:520px){.rdp{padding:18px 16px}.rdp b{font-size:22px}.rdp .g{grid-template-columns:1fr}}@media print{.rdp{background:#fff;color:#000;border:1px solid #000}.rdp h2,.rdp b{color:#000}}</style>')

def panel(ds, fecha_txt):
    n = len(ds)
    bases = Counter()
    for d in ds:
        if d['cur'] and d['base']: bases[d['cur']] += d['base']
    ejec = sum(d['ejec'] for d in ds); ced = sum(d['cedida'] for d in ds); hm = sum(d['hip_mayor'] for d in ds)
    durs = [d['dur'] for d in ds if d['dur'] is not None]
    cobs = [d['cob'] for d in ds if d['cob'] is not None]
    acr = Counter(d['princ'] for d in ds if d['princ'])
    bt = '<br>'.join(fmt(c, v) for c, v in sorted(bases.items(), key=lambda x: x[0] != 'S/'))
    cel = [
        ('Inmuebles en el radar', str(n), fecha_txt),
        ('Bases que salen a remate', bt or '—', 'suma de precios base por moneda'),
        ('Ejecución de garantías', f'{ejec} de {n}', 'créditos con hipoteca que se cobran en remate'),
        ('Cartera cedida', str(ced), 'el acreedor original vendió o cedió la deuda'),
        ('Hipoteca mayor que la tasación', str(hm), 'la garantía ya no cubre el tope'),
        ('Duración promedio del proceso', f'{sum(durs) / len(durs):.0f} años' if durs else '—', f'el más antiguo: {max(durs)} años' if durs else ''),
    ]
    cel.append(('Procesos de 5 años o más', f'{sum(1 for x in durs if x >= 5)} de {n}', 'cobrar por la vía judicial toma tiempo'))
    cel.append(('Garantía mediana por cada 100', f'{sorted(cobs)[len(cobs) // 2]} / 100' if cobs else '—', f'en {len(cobs)} remates comparables' if cobs else 'sin remates comparables'))
    top = ' · '.join(f'<b>{html.escape(a)}</b> {c}' for a, c in acr.most_common(5))
    return ('<!--radar-panel-->' + PANEL_CSS + '<section class="rdp" aria-label="Panel del Radar financiero"><div class="k">Radar financiero · panel del día</div>'
            '<h2>Qué garantía respalda cada remate y cuánto recupera el acreedor</h2>'
            '<p>Leemos cada remate como una operación financiera: la hipoteca, la tasación, el precio base, el acreedor y el tiempo que tomó cobrar. Cada ficha trae sus propios indicadores.</p>'
            '<div class="g">' + ''.join(f'<div><small>{a}</small><b>{b}</b><i>{c}</i></div>' for a, b, c in cel) + '</div>'
            + (f'<div class="ac">Acreedores principales del día: {top}</div>' if top else '') + '</section><!--/radar-panel-->')

CTA_CSS = ('<style>.rdc{margin:34px 0 10px}.rdc h2{font:500 24px Newsreader,Georgia,serif;margin:0 0 12px;border-top:2px solid #0E1216;padding-top:12px}'
           '.rdc .g{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}.rdc .g div{border:1px solid #DFE3EA;border-top:3px solid #2A4A9C;padding:14px 16px;background:#fff}'
           '.rdc .g div:nth-child(2){border-top-color:#5C78C0}.rdc .g div:nth-child(3){border-top-color:#0E1216}.rdc h3{margin:0 0 6px;font:600 15px Inter,system-ui,sans-serif;color:#0E1216}'
           '.rdc p{margin:0 0 10px;font-size:14px;color:#444C55}.rdc a{font:600 13.5px Inter,system-ui,sans-serif;color:#2A4A9C;text-decoration:none}.rdc a:hover{text-decoration:underline}'
           '.rdc .av{margin-top:12px;font-size:12.5px;color:#5A6470}@media print{.rdc{display:none}}</style>')
CTA = ('<!--radar-cta-->' + CTA_CSS + '<section class="rdc"><h2>¿Qué decisión financiera te toca?</h2><div class="g">'
       f'<div><h3>Si te están ejecutando una hipoteca</h3><p>Esperar el remate suele ser la peor opción: el bien se vende con descuento y la deuda puede seguir. Negocia antes con el cálculo en la mano.</p><a href="{q("Hola Víctor, me están ejecutando una hipoteca y quiero evaluar opciones antes del remate")}">Escríbeme</a></div>'
       f'<div><h3>Si tienes cartera por recuperar</h3><p>Cajas, financieras, fintech y prestamistas: medimos la cobertura de tus garantías y evaluamos acuerdo, venta de cartera o ejecución.</p><a href="{q("Hola Víctor, tengo cartera por recuperar y quiero evaluarla")}">Escríbeme</a></div>'
       f'<div><h3>Si vas a ofertar en un remate</h3><p>Antes de depositar el oblaje revisamos expediente, partida, cargas y ocupación con Remate Seguro.</p><a href="{q("Hola Víctor, quiero revisar un remate antes de ofertar (Remate Seguro)")}">Escríbeme</a></div>'
       '</div><p class="av">Indicadores calculados con los datos publicados en REMAJU. Información referencial: no constituye recomendación de inversión. Verifica siempre la partida, la posesión y las bases del remate.</p></section><!--/radar-cta-->')

# ---------- PANEL GRÁFICO del Radar financiero (aprobado por Víctor el 17/12/2026): reemplaza la grilla de 8 cifras por
# 4 cifras clave + 4 gráficos (cobertura de la garantía, años de proceso, origen de la deuda y acreedores). Cada número enlaza a su ficha.

PG_CSS = ('<style>'
 '.pg{margin:26px 0 0;color:#F4F5F7;font-family:Inter,system-ui,sans-serif}'
 '.pg .k{font:600 11px Inter,system-ui,sans-serif;letter-spacing:1.4px;text-transform:uppercase;color:#8FA4D8}'
 '.pg h2{font:500 clamp(20px,2.6vw,24px)/1.15 Newsreader,Georgia,serif;margin:4px 0 14px;color:#fff;border:0;padding:0}'
 '.pg .top{display:flex;flex-wrap:wrap;align-items:flex-end;gap:10px 34px;margin-bottom:18px}'
 '.pg .hero b{font:500 64px/0.9 Newsreader,Georgia,serif;color:#fff}.pg .hero span{font-size:14px;color:#AEB6C4;margin-left:6px}'
 '.pg .mini{display:flex;flex-wrap:wrap;gap:22px}.pg .mini div{min-width:0}.pg .mini small{display:block;font:600 10.5px Inter,system-ui,sans-serif;letter-spacing:.7px;text-transform:uppercase;color:#8FA4D8}'
 '.pg .mini b{font:500 22px Newsreader,Georgia,serif;color:#fff;line-height:1.2}'
 '.pg .gr{display:grid;grid-template-columns:1.15fr 1fr;gap:14px}.pg .bx{background:#141A22;border:1px solid #26303C;padding:16px 18px;min-width:0}'
 '.pg .bx h3{font:600 14px Inter,system-ui,sans-serif;color:#fff;margin:0 0 2px}.pg .bx p.s{font-size:12.5px;color:#AEB6C4;margin:0 0 10px}'
 '.pg svg{display:block;width:100%;height:auto}.pg svg a text{fill:#F4F5F7}.pg svg a:hover text{text-decoration:underline}'
 '.pg .lg{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:12px;color:#AEB6C4;margin-top:8px}.pg .lg span{display:flex;align-items:center;gap:6px}.pg .lg i{width:10px;height:10px;border-radius:2px;display:inline-block}'
 '.pg .du{position:relative}.pg .du .r{display:grid;grid-template-columns:62px 1fr;align-items:center;gap:8px;margin:5px 0;font-size:12.5px}'
 '.pg .du .y{text-align:right;color:#AEB6C4}.pg .du .y b{color:#fff;font-weight:600}.pg .du .bar{display:flex;align-items:center;gap:8px;min-width:0}'
 '.pg .du .bar u{display:block;height:12px;border-radius:3px;flex:none;background:#3A4452}.pg .du .bar u.l{background:#F2A600}'
 '.pg .du .bar span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#C3C9D4}.pg .du a,.pg .og a{color:inherit;text-decoration:none}.pg .du a:hover{text-decoration:underline;color:#fff}'
 '.pg .og{display:flex;height:30px;gap:2px;font-size:12.5px;font-weight:600}.pg .og div{display:flex;align-items:center;padding:0 10px;white-space:nowrap;min-width:max-content}'
 '.pg .ch{display:flex;flex-wrap:wrap;gap:6px}.pg .ch span{font-size:12.5px;padding:4px 10px;background:#232B36;color:#E4E8EF}.pg .ch span.t{background:#2A4A9C;color:#fff;font-weight:600}'
 '.pg .ft{font-size:12px;color:#8C95A3;margin:12px 0 0}'
 '.pg svg.mb{display:none}@media(max-width:520px){.pg svg.dk{display:none}.pg svg.mb{display:block}}@media(max-width:860px){.pg .gr{grid-template-columns:1fr}}'
 '@media(max-width:520px){.pg .og{flex-wrap:wrap;height:auto}.pg .og div{height:30px;flex-grow:1}.pg .hero b{font-size:52px}.pg .mini{gap:14px 20px}.pg .mini b{font-size:19px}.pg .bx{padding:14px 12px}}'
 '</style>')

def _fmt(cur, v):
    return f'{cur} {v/1e6:.2f} millones' if v >= 1e6 else f'{cur} {v/1e3:,.0f} mil'

def _cob_svg(ds, W, gap, cls):
    pts = sorted([(d['cob'], d['num']) for d in ds if d['cob'] is not None])
    L, R = 18, W - 18
    mx = max(260, min(400, max(c for c, _ in pts) + 20))
    x = lambda v: L + (min(v, mx) / mx) * (R - L)
    last, items = [-999, -999, -999], []
    for c, n in pts:
        cx = x(c)
        row = next((i for i in range(3) if cx - last[i] >= gap), 2)
        last[row] = cx; items.append((c, n, cx, row))
    H = 100 + 28 * max(r for *_, r in items)
    out = [f'<svg class="{cls}" viewBox="0 0 {W} {H}" role="img" aria-label="Tasación por cada 100 de hipoteca en cada remate">',
           f'<rect x="{L}" y="58" width="{R-L}" height="6" rx="3" fill="#2A3340"/>',
           f'<line x1="{x(100):.0f}" y1="34" x2="{x(100):.0f}" y2="70" stroke="#8C95A3" stroke-width="1.5" stroke-dasharray="6 4"/>',
           f'<text x="{max(x(100), 120):.0f}" y="24" text-anchor="middle" font-size="12" fill="#AEB6C4">100: la tasación iguala la hipoteca</text>']
    for c, n, cx, row in items:
        col = '#EC6263' if c < 100 else '#5C8DF0'; y1 = 86 + row * 28
        out.append(f'<circle cx="{cx:.0f}" cy="61" r="8" fill="{col}" stroke="#141A22" stroke-width="2"/>')
        if row:
            out.append(f'<line x1="{cx:.0f}" y1="70" x2="{cx:.0f}" y2="{y1-12}" stroke="#3A4452"/>')
        out.append(f'<a href="#r{n}"><text x="{cx:.0f}" y="{y1}" text-anchor="middle" font-size="12" font-weight="600">{n}</text></a>'
                   f'<text x="{cx:.0f}" y="{y1+13}" text-anchor="middle" font-size="11.5" fill="#AEB6C4">{c}</text>')
    out.append('</svg>')
    return ''.join(out)

def cobertura_svg(ds):
    pts = [d['cob'] for d in ds if d['cob'] is not None]
    if not pts:
        return '<p class="s">Hoy ningún remate permite comparar hipoteca y tasación (otra moneda, hipoteca compartida o sin hipoteca).</p>'
    lo = sum(1 for c in pts if c < 100)
    return (_cob_svg(ds, 480, 46, 'dk') + _cob_svg(ds, 330, 42, 'mb') +
            f'<div class="lg"><span><i style="background:#EC6263"></i>Garantía insuficiente: el acreedor no recupera todo ({lo})</span>'
            f'<span><i style="background:#5C8DF0"></i>Garantía suficiente ({len(pts)-lo})</span></div>')

def duracion_html(ds):
    g = {}
    for d in ds:
        if d['dur'] is not None:
            g.setdefault(d['dur'], []).append(d['num'])
    if not g:
        return ''
    mx = max(g)
    rows = []
    for y in sorted(g, reverse=True):
        w = max(4, round(y / mx * 70))
        lk = ' · '.join(f'<a href="#r{n}">{n}</a>' for n in g[y])
        rows.append(f'<div class="r"><div class="y"><b>{y}</b> {"año" if y == 1 else "años"}</div>'
                    f'<div class="bar"><u class="{"l" if y >= 5 else ""}" style="width:{w}%"></u><span>{lk}</span></div></div>')
    durs = [d['dur'] for d in ds if d['dur'] is not None]
    largos = sum(1 for v in durs if v >= 5)
    return ('<div class="du">' + ''.join(rows) + '</div>'
            f'<div class="lg"><span><i style="background:#F2A600"></i>5 años o más ({largos} de {len(ds)})</span>'
            f'<span>Promedio: {sum(durs)/len(durs):.0f} años</span></div>')

def origen_html(ds):
    n = len(ds); ced = sum(1 for d in ds if d['ejec'] and d['cedida']); ej = sum(1 for d in ds if d['ejec']) - ced; ot = n - ced - ej
    segs = [(ced, '#20397A', '#fff', f'Cartera cedida {ced}'), (ej, '#5C8DF0', '#0E1216', f'Ejecución de garantía {ej}'), (ot, '#2A3340', '#E4E8EF', f'Otras deudas {ot}')]
    return ('<div class="og">' + ''.join(f'<div style="flex:{v};background:{b};color:{c}" title="{t}">{t}</div>' for v, b, c, t in segs if v) + '</div>'
            f'<div class="lg"><span>{ced+ej} de {n} son créditos con hipoteca' + (f'; en {ced} el acreedor original ya vendió o cedió la deuda' if ced else '') + '</span></div>')

def acreedores_html(ds):
    c = Counter(d['princ'] for d in ds if d['princ'])
    if not c:
        return ''
    top = c.most_common()
    mx = top[0][1]
    return '<div class="ch">' + ''.join(f'<span class="{"t" if v == mx and mx > 1 else ""}">{html.escape(a)} · {v}</span>' for a, v in top) + '</div>'

def panel_grafico(ds, fecha_txt):
    n = len(ds)
    bases = Counter()
    for d in ds:
        if d['cur'] and d['base']:
            bases[d['cur']] += d['base']
    bt = ' + '.join(_fmt(c, v) for c, v in sorted(bases.items(), key=lambda x: x[0] != 'S/'))
    hm = sum(d['hip_mayor'] for d in ds); ej = sum(d['ejec'] for d in ds)
    mini = [('Bases en juego', bt or '—'), ('Ejecución de garantías', f'{ej} de {n}'), ('Hipoteca mayor que la tasación', str(hm))]
    return ('<!--radar-panel-->' + PG_CSS + '<section class="pg" aria-label="Panel del Radar financiero">'
            '<div class="k">Radar financiero · panel del día</div><h2>Cómo leer los remates de hoy</h2>'
            f'<div class="top"><div class="hero"><b>{n}</b><span>inmuebles en remate</span></div><div class="mini">'
            + ''.join(f'<div><small>{a}</small><b>{b}</b></div>' for a, b in mini) + '</div></div>'
            '<div class="gr">'
            f'<div class="bx"><h3>¿Alcanza la garantía para cubrir la hipoteca?</h3><p class="s">Tasación por cada 100 de hipoteca, en los remates comparables. Toca un número para ver su ficha.</p>{cobertura_svg(ds)}</div>'
            f'<div class="bx"><h3>¿Cuánto tardó el acreedor en llegar al remate?</h3><p class="s">Años desde el inicio del expediente.</p>{duracion_html(ds)}</div>'
            f'<div class="bx"><h3>¿De dónde sale el remate?</h3><p class="s">Tipo de deuda que se cobra.</p>{origen_html(ds)}</div>'
            f'<div class="bx"><h3>¿Quién cobra?</h3><p class="s">Acreedor principal de cada remate.</p>{acreedores_html(ds)}</div>'
            '</div><p class="ft">Calculado con lo publicado en REMAJU. La hipoteca «hasta» es un tope, no necesariamente la deuda.</p>'
            '</section><!--/radar-panel-->')

panel = panel_grafico

# ---------- DISEÑO «Radar financiero» (17/12/2026): cabecera oscura con título, botones y panel; cronograma compacto;
# Robotín en banda clara; fichas con los indicadores arriba. Solo reordena y da estilo: no quita información.
TEMA_CSS = ('<style>'
  'main.w{padding-bottom:10px}'
  '.rdh{background:#0E1216;color:#F4F5F7;box-shadow:0 0 0 100vmax #0E1216;clip-path:inset(0 -100vmax);padding:30px 0 26px;margin-bottom:22px}'
  '.rdh .lab{color:#8FA4D8;margin-top:0}.rdh h1{color:#fff;margin:6px 0 4px}.rdh .sub{color:#AEB6C4}'
  '.rdh .cta{margin:18px 0 0}.rdh .btn{border-color:#3A4452;color:#fff;background:transparent}.rdh .btn.p{background:#fff;color:#0E1216;border-color:#fff}.rdh .btn.g{background:#25a244;border-color:#25a244;color:#fff}'
  '.rdh .rdp{background:transparent;padding:0;margin:26px 0 0;border-radius:0}.rdh .rdp h2{font-size:clamp(20px,2.6vw,24px)}'
  '.rdh .rdp .g{background:#26303C;border-color:#26303C}.rdh .rdp .g div{background:#121820}'
  '.rdcr{margin:0 0 6px}.rdcr .k{font:600 11px Inter,system-ui,sans-serif;letter-spacing:1.4px;text-transform:uppercase;color:#2A4A9C;margin:0 0 8px}'
  '.rdcr .cr{margin-top:0}.rdcr .crc{background:#fff;border:1px solid #DFE3EA;border-left:3px solid #2A4A9C}'
  'main section.rbh{background:#F2F5FB;color:#0E1216;border:1px solid #DFE3EA;border-radius:0;padding:16px 22px;margin:26px 0 8px;gap:18px}'
  'main section.rbh:before{display:none}main section.rbh img{width:110px;height:110px}main section.rbh .k{color:#2A4A9C}'
  'main section.rbh h2{color:#0E1216;font-size:clamp(22px,3vw,28px)}main section.rbh p{color:#444C55;font-size:14.5px}'
  'main section.rbh .ej button{background:#fff;border-color:#C9D3EC;color:#20397A}main section.rbh .ej button:hover{background:#E5EAF6}'
  '.grid{gap:16px}.card{border:1px solid #DFE3EA;border-top:3px solid #0E1216;background:#fff;box-shadow:0 1px 2px rgba(14,18,22,.05)}'
  '.card .rx{margin:10px 0 8px}.card dl{margin-top:8px}.card .base b{font-size:22px}'
  'h2.s span{color:#2A4A9C}'
  '@media(max-width:520px){.rdh .rdp .g{grid-template-columns:1fr 1fr}.rdh .rdp .g div{padding:10px 10px}.rdh .rdp b{font-size:19px}.rdh .rdp small{font-size:9.5px;letter-spacing:.4px}.rdh .rdp i{font-size:11.5px}.rdh .cta .btn{display:block;text-align:center;margin:0 0 8px}}'
  '@media(max-width:640px){.rdh{padding:22px 0 20px}main section.rbh{padding:14px 16px}main section.rbh img{width:96px;height:96px}}'
  '@media print{.rdh{background:#fff;color:#000;box-shadow:none;clip-path:none}.rdh h1,.rdh .sub,.rdh .lab{color:#000}}'
  '</style>')
H_INI = '<!--rdh--><section class="rdh" aria-label="Radar financiero de remates">'
H_FIN = '</section><!--/rdh-->'
CR_INI = '<!--rdcr--><section class="rdcr"><div class="k">Cronograma del remate</div>'
CR_FIN = '</section><!--/rdcr-->'

def tema(s, panel_html):
    # deshacer la versión anterior (idempotente)
    for t in (H_INI, H_FIN, CR_INI, CR_FIN):
        s = s.replace(t, '')
    s = re.sub(r'<!--rdcss-->.*?<!--/rdcss-->\n?', '', s, flags=re.S)
    # cabecera oscura: etiqueta, título, subtítulo, botones y panel del día
    m = re.search(r'<div class="lab">.*?<div class="cta">.*?</div>', s, flags=re.S)
    if m:
        s = s[:m.start()] + H_INI + m.group(0) + panel_html + H_FIN + s[m.end():]
    # cronograma compacto con su rótulo
    m = re.search(r'<div class="cr">.*?</div></div>(?=\s*<)', s, flags=re.S)
    if m and CR_INI not in s:
        s = s[:m.start()] + CR_INI + m.group(0) + CR_FIN + s[m.end():]
    s = s.replace('</head>', '<!--rdcss-->' + TEMA_CSS + '<!--/rdcss-->\n</head>', 1)
    return s

def procesa(p, year_ed, fecha_txt):
    s = open(p, encoding='utf-8').read(); s0 = s
    s = re.sub(r'<!--rx-->.*?<!--/rx-->', '', s, flags=re.S)
    s = re.sub(r'<!--radar-panel-->.*?<!--/radar-panel-->', '', s, flags=re.S)
    s = re.sub(r'<!--radar-cta-->.*?<!--/radar-cta-->', '', s, flags=re.S)
    s = re.sub(r'<!--rxcss-->.*?<!--/rxcss-->\n?', '', s, flags=re.S)
    ds = []
    def rep(m):
        art = m.group(0); d = analiza(art, year_ed); ds.append(d)
        # indicadores arriba, justo después del precio (diseño del 17/12/2026)
        return art.replace('<dl>', ficha(d) + '<dl>', 1) if '<dl>' in art else art.replace('<p class="cx">', ficha(d) + '<p class="cx">', 1)
    s = re.sub(r'<article class="card" id="r\w+".*?</article>', rep, s, flags=re.S)
    if not ds:
        return 0
    s = s.replace('</head>', '<!--rxcss-->' + RX_CSS + '<!--/rxcss-->\n</head>', 1)
    s = s.replace('<h1>Remates del día</h1>', '<h1>Radar financiero de remates</h1>', 1)
    s = re.sub(r'<title>[^<]*</title>', '<title>Radar financiero de remates · Ventura Legal</title>', s, count=1)
    # panel del día dentro de la cabecera oscura (diseño del 17/12/2026); si la página no tiene cabecera, antes de Robotín
    if re.search(r'<div class="lab">.*?<div class="cta">', s, flags=re.S):
        s = tema(s, panel(ds, fecha_txt))
    elif '<!--rb-hero-->' in s:
        s = s.replace('<!--rb-hero-->', panel(ds, fecha_txt) + '<!--rb-hero-->', 1)
    else:
        s = s.replace('<h2 class="s">', panel(ds, fecha_txt) + '<h2 class="s">', 1)
    s = s.replace('</main>', CTA + '</main>', 1)
    if s != s0:
        open(p, 'w', encoding='utf-8').write(s)
    return len(ds)

def run():
    MES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']
    eds = sorted(glob.glob('20??-??-??'))
    tot = 0
    for d in eds + ['.']:
        p = os.path.join(d, 'index.html')
        if not os.path.isfile(p):
            continue
        fecha = eds[-1] if d == '.' else d
        y, m, dd = fecha.split('-')
        tot += procesa(p, int(y), f'datos del {int(dd)} de {MES[int(m) - 1]} de {y}')
    # marca de la cabecera en todas las páginas
    pags = ['index.html'] + [os.path.join(e, 'index.html') for e in eds] + [os.path.join(x, 'index.html') for x in ('buscar', 'alertas', 'sunat', 'indecopi')]
    for p in pags:
        if not os.path.isfile(p):
            continue
        s = open(p, encoding='utf-8').read()
        s2 = s.replace('<span>Ventura Legal</span><small>Remates</small>', '<span>Ventura Legal</span><small>Radar financiero</small>')
        if s2 != s:
            open(p, 'w', encoding='utf-8').write(s2)
    print('radar financiero en', len(eds) + 1, 'páginas;', tot, 'fichas con indicadores')

if __name__ == '__main__' or os.environ.get('RADAR_FROM_INDICE'):
    run()
