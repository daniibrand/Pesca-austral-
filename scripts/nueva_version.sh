#!/bin/sh
# Sube el número de versión (index.html, version.json y caché del service worker).
# Usar antes de publicar cambios de la app para que aparezca el botón "Actualizar".
set -e
cd "$(dirname "$0")/.."
v=$(python3 -c "import json;print(int(json.load(open('version.json'))['v'])+1)")
sed -i "s/name=\"app-version\" content=\"[0-9]*\"/name=\"app-version\" content=\"$v\"/" index.html
sed -i "s/const V='pa-v[0-9]*'/const V='pa-v$v'/" sw.js
echo "{\"v\":\"$v\"}" > version.json
echo "Versión $v"
