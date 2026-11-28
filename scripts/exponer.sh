#!/usr/bin/env bash
# T53 - Levanta el backend y lo expone con ngrok para la demo.
#
# Uso:  bash scripts/exponer.sh
#
# Imprime la URL publica que hay que poner en API_BASE_URL de la app Flutter.
# La URL CAMBIA en cada arranque (plan gratuito de ngrok), asi que esto se corre
# una sola vez el dia de la demo y recien ahi se fija en la app.
set -uo pipefail
cd "$(dirname "$0")/.."

PUERTO=8000
PY=".venv/Scripts/python.exe"
[ -f "$PY" ] || PY=".venv/bin/python"
[ -f "$PY" ] || { echo "No hay .venv. Correr: py -m venv .venv && .venv/Scripts/python.exe -m pip install -r requirements.txt"; exit 1; }

echo "== 1. Backend en el puerto $PUERTO =="
"$PY" -m uvicorn app.main:app --host 0.0.0.0 --port "$PUERTO" > /tmp/argos_backend.log 2>&1 &
PID_BACK=$!
trap 'kill $PID_BACK 2>/dev/null; pkill -f "ngrok http" 2>/dev/null' EXIT

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:$PUERTO/v1/health" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS "http://127.0.0.1:$PUERTO/v1/health" >/dev/null 2>&1 \
  && echo "   /v1/health responde" \
  || { echo "   el backend no arranco, ver /tmp/argos_backend.log"; tail -20 /tmp/argos_backend.log; exit 1; }

echo
echo "== 2. Tunel de ngrok =="
ngrok http "$PUERTO" --log stdout > /tmp/argos_ngrok.log 2>&1 &
sleep 5

URL=""
for _ in $(seq 1 20); do
  URL=$(curl -fsS http://127.0.0.1:4040/api/tunnels 2>/dev/null \
        | grep -oE 'https://[a-zA-Z0-9.-]+\.ngrok[a-z.-]*\.app' | head -1)
  [ -n "$URL" ] && break
  sleep 1
done
[ -z "$URL" ] && { echo "   ngrok no levanto, ver /tmp/argos_ngrok.log"; tail -20 /tmp/argos_ngrok.log; exit 1; }

echo "   $URL"
echo
echo "== 3. Comprobando el tunel de punta a punta =="
curl -fsS "$URL/v1/health" | head -c 200; echo

cat <<FIN2

============================================================
En argos-application, poner:

    API_BASE_URL=$URL

La app manda el header X-Argos-Key con el valor de ARGOS_API_KEY del .env.
Panel de ngrok para ver el trafico: http://127.0.0.1:4040
Ctrl+C aqui cierra el backend y el tunel.
============================================================
FIN2

wait $PID_BACK
