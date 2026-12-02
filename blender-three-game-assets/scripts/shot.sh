#!/usr/bin/env bash
# three.js 多视角截图：把 viewer + 模型拷进临时目录 → 起服务 → headless Chrome 截图
#
# 用法：
#   ./shot.sh --model models/chest.glb --out renders/chest.png \
#             --views three_quarter,front,right,top --tile 760 --cols 2 \
#             [--focus 0,1,0] [--dist 6] [--warm 0.2,0.55,0.3] [--bg dark|light]
#
# 依赖：python3、Google Chrome 或 Chromium
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL=""; OUT="renders/shot.png"; VIEWS="three_quarter,front,right,top"; TILE=760; COLS=2
FOCUS=""; DIST=""; WARM=""; BG="dark"; EXTRA=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --model) MODEL="$2"; shift 2;;
    --out) OUT="$2"; shift 2;;
    --views) VIEWS="$2"; shift 2;;
    --tile) TILE="$2"; shift 2;;
    --cols) COLS="$2"; shift 2;;
    --focus) FOCUS="$2"; shift 2;;
    --dist) DIST="$2"; shift 2;;
    --warm) WARM="$2"; shift 2;;
    --bg) BG="$2"; shift 2;;
    --extra) EXTRA="$2"; shift 2;;
    *) echo "unknown arg: $1" >&2; exit 2;;
  esac
done

[[ -n "$MODEL" ]] || { echo "need --model" >&2; exit 2; }
[[ -f "$MODEL" ]] || { echo "model not found: $MODEL" >&2; exit 2; }

CHROME=""
for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
         "/Applications/Chromium.app/Contents/MacOS/Chromium" \
         "$(command -v google-chrome || true)" "$(command -v chromium || true)"; do
  [[ -x "$c" ]] && CHROME="$c" && break
done
[[ -n "$CHROME" ]] || { echo "no Chrome/Chromium found" >&2; exit 3; }

TMP="$(mktemp -d)"
cp "$ROOT/scripts/viewer.html" "$ROOT/scripts/viewer.js" "$TMP/"
cp "$MODEL" "$TMP/model.glb"

PORT=$(( 8300 + RANDOM % 400 ))
(cd "$TMP" && python3 -m http.server "$PORT" --bind 127.0.0.1 >/dev/null 2>&1) &
SERVER=$!
cleanup() { kill $SERVER 2>/dev/null || true; rm -rf "$TMP"; }
trap cleanup EXIT
sleep 0.8

N=$(awk -F',' '{print NF}' <<< "$VIEWS")
ROWS=$(( (N + COLS - 1) / COLS ))
W=$(( TILE * COLS )); H=$(( TILE * ROWS ))

URL="http://127.0.0.1:${PORT}/viewer.html?model=./model.glb&views=${VIEWS}&tile=${TILE}&cols=${COLS}&bg=${BG}"
[[ -n "$FOCUS" ]] && URL="${URL}&focus=${FOCUS}"
[[ -n "$DIST" ]] && URL="${URL}&dist=${DIST}"
[[ -n "$WARM" ]] && URL="${URL}&warm=${WARM}"
[[ -n "$EXTRA" ]] && URL="${URL}&${EXTRA}"

mkdir -p "$(dirname "$OUT")"

shoot() {
  local budget="$1" dest="$2"
  "$CHROME" --headless=new --disable-gpu-sandbox --no-first-run --no-default-browser-check \
    --use-angle=swiftshader --enable-unsafe-swiftshader \
    --window-size="${W},${H}" --hide-scrollbars --virtual-time-budget="$budget" \
    --screenshot="$dest" "$URL" 2>&1 | grep -E 'bytes written' || true
}

# 空白图自检：贴图较多时，首次截图可能落在贴图解码前
is_blank() {
  python3 - "$1" <<'PY'
import sys
try:
    from PIL import Image, ImageStat
except ImportError:
    sys.exit(0)          # 没 Pillow 就不判，交给人工
im = Image.open(sys.argv[1]).convert("L")
sd = ImageStat.Stat(im).stddev[0]
sys.exit(0 if sd < 1.5 else 1)   # 0 = 空白
PY
}

shoot 15000 "$OUT"
if is_blank "$OUT"; then
  echo "blank frame, retrying with longer budget" >&2
  shoot 30000 "$OUT"
fi

[[ -s "$OUT" ]] || { echo "screenshot failed" >&2; exit 4; }
if is_blank "$OUT"; then echo "WARN: 截图仍是空白（贴图解码太慢或模型不在相机内）" >&2; fi
echo "SHOT_OK $OUT ${W}x${H}"
