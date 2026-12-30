#!/usr/bin/env python3
"""MARCA «Tramirapi» para el radar de remates (decisión de Víctor, 20/12/2026).
Los remates se publican en https://tramirapi.com/remates/ para separar este contenido de la marca del Estudio.
Ventura Legal queda como el servicio legal detrás de los llamados (estudio de título, Remate Seguro, WhatsApp).
Se ejecuta al final de build_indice.py (después de build_radar.py), sobre TODAS las páginas ya armadas, aunque la
plantilla diaria traiga la marca anterior. Es idempotente. Uso manual: python3 build_marca_tramirapi.py (desde la raíz).
"""
import re, os, glob

SITIO = 'https://tramirapi.com/remates/'
MASCOTA = '/remates/tramirapi-mascota.webp?v=2'

LOGO = '/remates/tramirapi-logo.webp'
# Logo horizontal elegido por Víctor el 20/12/2026 (opción A de Higgsfield: perrito en círculo azul + «tramirapi»)
BRAND = ('<a class="brand" href="https://tramirapi.com/" title="Ir a la página principal de Tramirapi">'
         f'<img src="{LOGO}" alt="Tramirapi" width="108" height="36" style="width:auto;height:36px;border-radius:0">'
         '<small>Radar de remates</small></a>')

PIE_NM = '<div class="nm">Tramirapi · Remates judiciales</div>'
PIE_CT = ('<div>Servicio legal a cargo de <a href="https://venturalegal.pe/" style="color:inherit">Ventura Legal</a>'
          ' · victor@venturalegal.pe · 927 995 630</div>')

def marca(s):
    s = re.sub(r'<a class="brand"[^>]*>.*?</a>', lambda m: BRAND, s, count=1, flags=re.S)
    s = re.sub(r'<div class="nm">Ventura Legal</div>\s*<div>Av\. Juan de Arona[^<]*</div>', PIE_NM + PIE_CT, s)
    s = s.replace('https://venturalegal.pe/remates/', SITIO)
    s = s.replace('https%3A//venturalegal.pe/remates/', 'https%3A//tramirapi.com/remates/')
    s = s.replace('%40venturalegal.pe', '%40tramirapi.com').replace('Ventura%20Legal//Radar', 'Tramirapi//Radar')
    s = re.sub(r'· Ventura Legal</title>', '· Tramirapi</title>', s)
    s = s.replace('content="Ventura Legal · Remates judiciales"', 'content="Tramirapi · Remates judiciales"')
    s = s.replace('asistente de remates judiciales de Ventura Legal', 'asistente de remates judiciales de Tramirapi')
    # Nano, el perrito de Tramirapi, reemplaza a Robotín (decisión de Víctor, 20/12/2026)
    s = s.replace('/remates/robotin/robotin.png', '/remates/robotin/nano.png').replace('/remates/robotin/robotin-s.png', '/remates/robotin/nano-s.png')
    s = s.replace('robotin/robotin-og.jpg?v=1', 'robotin/nano-og.jpg?v=1').replace('robotin/robotin.js?v=11', 'robotin/robotin.js?v=12')
    s = s.replace('Robotín, asistente de remates judiciales de Tramirapi', 'Nano, asistente de remates judiciales de Tramirapi').replace('Robotín', 'Nano')
    # Logo nuevo 20/12/2026: Nano animado (ladra) y tarjeta para compartir renovada
    s = s.replace('robotin/nano-og.jpg?v=1', 'robotin/nano-og.jpg?v=2').replace('robotin/robotin.js?v=12', 'robotin/robotin.js?v=13')
    s = s.replace('href="/remates/tramirapi-mascota.webp">', 'href="/remates/tramirapi-mascota.webp?v=2">')
    s = s.replace("robotin.js?v=13", "robotin.js?v=14").replace("robotin.js?v=14", "robotin.js?v=15")  # 29/12/2026: enlaces a la vitrina
    if '<link rel="icon"' not in s:
        s = s.replace('</head>', f'<link rel="icon" href="{MASCOTA}">\n</head>', 1)
    if 'apple-touch-icon' not in s:
        s = s.replace('</head>', '<link rel="apple-touch-icon" href="/remates/apple-touch-icon.png">\n</head>', 1)
    return s

n = 0
for p in sorted(set(glob.glob('*.html') + glob.glob('*/index.html'))):
    if not os.path.isfile(p):
        continue
    s = open(p, encoding='utf-8').read()
    s2 = marca(s)
    if s2 != s:
        open(p, 'w', encoding='utf-8').write(s2)
    n += 1
print('marca Tramirapi en', n, 'páginas')
