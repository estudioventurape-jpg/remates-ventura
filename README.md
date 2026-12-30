# remates-ventura
Radar de remates de Tramirapi: https://tramirapi.com/remates/ (vitrina con todos los remates abiertos de REMAJU y SUNAT).

Desde el 29/12/2026 ya no se publica una página por día. Cada remate nuevo de REMAJU se agrega a `datos/remaju.json`
con `python3 agrega_remaju.py nuevos.json` y luego `python3 build_indice.py` regenera `remates.json`, la vitrina
(`index.html`), el buscador, Nano y los enlaces de las alertas (`/remates/?q=N.°#buscar`). Las páginas diarias
anteriores (`/AAAA-MM-DD/`) quedan como archivo.
