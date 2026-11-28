#!/usr/bin/env bash
# T53 - Levanta el backend y lo expone con ngrok para la demo (plan seccion 5).
#
# Uso:  bash scripts/exponer.sh
#
# Imprime la URL publica que hay que poner en API_BASE_URL de la app Flutter y el
# comando `flutter run` completo. La URL CAMBIA en cada arranque (plan gratuito de
# ngrok), asi que esto se corre una sola vez el dia de la demo y recien ahi se fija
# en la app. Cloud Run queda solo si sobra tiempo.
set -uo pipefail
cd "$(dirname "$0")/.."

PUERTO=8000
LOGS="${TMPDIR:-/tmp}"
PY=".venv/Scripts/python.exe"
[ -f "$PY" ] || PY=".venv/bin/python"
[ -f "$PY" ] || { echo "No hay .venv. Correr: py -m venv .venv && .venv/Scripts/python.exe -m pip install -r requirements.txt"; exit 1; }
command -v ngrok >/dev/null 2>&1 || { echo "No esta ngrok en el PATH. Windows: winget install ngrok.ngrok ; luego: ngrok config add-authtoken <token>"; exit 1; }
[ -f .env ] || echo "   AVISO: no hay .env, el backend arranca con valores vacios (cp .env.example .env)"

# Lee una variable del .env sin ejecutarlo (puede tener valores con espacios).
leer_env() { [ -f .env ] && grep -E "^$1=" .env | tail -1 | cut -d= -f2- | tr -d '\r"' ; }
CLAVE="$(leer_env ARGOS_API_KEY)"
MOCK="$(leer_env ARGOS_MOCK)"

PID_BACK=""
PID_NGROK=""
limpiar() {
  # Git Bash no trae pkill: se matan los PID que se lanzaron aqui.
  [ -n "$PID_NGROK" ] && kill "$PID_NGROK" 2>/dev/null
  [ -n "$PID_BACK" ] && kill "$PID_BACK" 2>/dev/null
}
trap limpiar EXIT INT TERM

echo "== 1. Backend en el puerto $PUERTO =="
"$PY" -m uvicorn app.main:app --host 0.0.0.0 --port "$PUERTO" > "$LOGS/argos_backend.log" 2>&1 &
PID_BACK=$!

for _ in $(seq 1 30); do
  curl -fsS "http://127.0.0.1:$PUERTO/v1/health" >/dev/null 2>&1 && break
  sleep 1
done
SALUD=$(curl -fsS "http://127.0.0.1:$PUERTO/v1/health" 2>/dev/null) \
  || { echo "   el backend no arranco, ver $LOGS/argos_backend.log"; tail -20 "$LOGS/argos_backend.log"; exit 1; }
echo "   $SALUD"

# /v1/health tiene que decir que modelos estan en uso (T53). Vacio = .env incompleto.
echo "$SALUD" | grep -q '"flash":""' && echo "   AVISO: GEMINI_FLASH_MODEL vacio en el .env: el vigia y el diagnostico van a fallar"
echo "$SALUD" | grep -q '"live":""'  && echo "   AVISO: GEMINI_LIVE_MODEL vacio en el .env: la app no puede abrir el Modo en Vivo"
echo "$SALUD" | grep -q '"mock":true' && echo "   AVISO: ARGOS_MOCK=1, el backend responde con fixtures y no llama a Gemini"

echo
echo "== 2. Tunel de ngrok =="
ngrok http "$PUERTO" --log stdout > "$LOGS/argos_ngrok.log" 2>&1 &
PID_NGROK=$!

URL=""
for _ in $(seq 1 25); do
  # Se lee public_url de la API local de ngrok: el dominio gratuito cambio de
  # *.ngrok-free.app a *.ngrok-free.dev y no conviene amarrarse a uno.
  URL=$(curl -fsS http://127.0.0.1:4040/api/tunnels 2>/dev/null \
        | grep -oE '"public_url":"https://[^"]+"' | head -1 | cut -d'"' -f4)
  [ -n "$URL" ] && break
  sleep 1
done
if [ -z "$URL" ]; then
  echo "   ngrok no levanto, ver $LOGS/argos_ngrok.log"
  grep -iE "err|authtoken" "$LOGS/argos_ngrok.log" | tail -5
  exit 1
fi
echo "   $URL"

echo
echo "== 3. Comprobando el tunel de punta a punta =="
curl -fsS "$URL/v1/health" >/dev/null 2>&1 \
  && echo "   GET $URL/v1/health  ok" \
  || { echo "   el tunel no responde /v1/health"; exit 1; }

# Una ruta protegida confirma que la clave que va a mandar la app es la correcta.
CODIGO=$(curl -s -o /dev/null -w "%{http_code}" -H "X-Argos-Key: $CLAVE" "$URL/v1/maestros")
if [ "$CODIGO" = "200" ]; then
  echo "   GET $URL/v1/maestros con X-Argos-Key  ok"
else
  echo "   AVISO: /v1/maestros respondio $CODIGO con la clave del .env. Revisar ARGOS_API_KEY."
fi

cat <<FIN

============================================================
API_BASE_URL=$URL

La app agrega /v1 sola (lib/core/api/api_client.dart): va SIN /v1 al final.
Correr argos-application contra este backend:

    flutter run \\
      --dart-define=API_BASE_URL=$URL \\
      --dart-define=ARGOS_API_KEY=${CLAVE:-<ARGOS_API_KEY del .env>} \\
      --dart-define=USE_MOCK=false

Ojo: si no se pasa ARGOS_API_KEY, la app usa su valor por defecto
(argos-demo-key-2026), que no coincide con el de .env.example.
${MOCK:+ARGOS_MOCK=$MOCK en el .env.}
Panel de ngrok para ver el trafico: http://127.0.0.1:4040
Ctrl+C aqui cierra el backend y el tunel.
============================================================
FIN

wait "$PID_BACK"
