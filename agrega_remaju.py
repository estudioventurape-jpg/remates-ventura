#!/usr/bin/env python3
"""Agrega a datos/remaju.json los remates nuevos de REMAJU (decisión de Víctor del 29/12/2026: ya no hay página diaria
/AAAA-MM-DD/; todo lo nuevo se publica solo en la vitrina https://tramirapi.com/remates/).
Uso: python3 agrega_remaju.py nuevos.json   (una lista de objetos; ver CAMPOS)
Después: python3 build_indice.py (regenera remates.json, la vitrina, el buscador y Nano). Si un N.° ya existe se actualiza.
Montos con su moneda tal como los publica REMAJU («S/ 1,234.56» o «US$ 1,234.56»). Fechas AAAA-MM-DD.
Sin nombres de jueces, especialistas ni partes (los acreedores que son bancos o cajas sí; las personas, «un particular»)."""
import json, sys, re, datetime
CAMPOS = ['id', 'lugar', 'tipo', 'dir', 'base', 'tasacion', 'incremento', 'oblaje', 'arancel', 'partida', 'exp', 'res', 'cargas',
          'publicado', 'ins_ini', 'ins_fin', 'ofertas_ini', 'ofertas_fin']
OBLIG = ['id', 'lugar', 'tipo', 'base', 'tasacion', 'publicado', 'ins_ini', 'ins_fin', 'ofertas_ini', 'ofertas_fin']
P = 'datos/remaju.json'
nuevos = json.load(open(sys.argv[1], encoding='utf-8'))
d = json.load(open(P, encoding='utf-8'))
idx = {r['id']: i for i, r in enumerate(d['remates'])}
err = []
for r in nuevos:
    r = {k: (str(r.get(k) or '').strip()) for k in CAMPOS}
    for k in OBLIG:
        if not r[k]: err.append(f"{r['id'] or '?'}: falta {k}")
    for k in ('publicado', 'ins_ini', 'ins_fin', 'ofertas_ini', 'ofertas_fin'):
        try: datetime.date.fromisoformat(r[k])
        except ValueError: err.append(f"{r['id']}: {k} no es AAAA-MM-DD ({r[k]!r})")
    for k in ('base', 'tasacion'):
        if not re.match(r'^(S/|US\$) [\d,]+\.\d\d$', r[k]): err.append(f"{r['id']}: {k} debe ser «S/ 1,234.56» o «US$ 1,234.56» ({r[k]!r})")
    if not re.fullmatch(r'\d{4,6}', r['id']): err.append(f"{r['id']}: N.° inválido")
    if err: continue
    if r['id'] in idx: d['remates'][idx[r['id']]] = r
    else: idx[r['id']] = len(d['remates']); d['remates'].append(r)
if err:
    sys.exit('No se agregó nada:\n' + '\n'.join(err))
d['remates'].sort(key=lambda r: (r['publicado'], int(r['id'])), reverse=True)
json.dump(d, open(P, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print(len(nuevos), 'remates agregados o actualizados;', len(d['remates']), 'en', P)
