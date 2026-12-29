#!/usr/bin/env bash
# One-time setup: a private Python environment in ~/.cache/voxkit. Safe to run again; takes about a minute the first time.
set -euo pipefail
V="${VOXKIT_VENV:-$HOME/.cache/voxkit/venv}"
need() { command -v "$1" >/dev/null 2>&1; }

if [ "$(uname)" = Linux ] && need apt-get; then
  miss=""
  need ffmpeg || miss="$miss ffmpeg"
  # skia needs these even when it draws in memory
  for l in libEGL.so.1:libegl1 libGL.so.1:libgl1 libGLESv2.so.2:libgles2 libfontconfig.so.1:libfontconfig1; do
    ldconfig -p | grep -q "${l%%:*}" || miss="$miss ${l##*:}"
  done
  if [ -n "$miss" ]; then
    S=""; [ "$(id -u)" = 0 ] || S="sudo"
    $S apt-get update -qq || true
    $S env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $miss >/dev/null
  fi
fi
need ffmpeg || { echo "ffmpeg is missing. On a Mac: brew install ffmpeg"; exit 1; }

PK="skia-python==144.1 opencv-python-headless==5.1.0.95 numpy==2.6.0 scipy==1.18.1 soundfile==0.14.0 uharfbuzz==0.57.0 onnxruntime==1.32.0 pypdfium2==5.16.1 pyshp==3.2.0 shapely==2.2.0 pillow==13.0.0"
if ! "$V/bin/python" -c "import skia,cv2,numpy,scipy,soundfile,uharfbuzz,onnxruntime,pypdfium2,shapefile,shapely,PIL" 2>/dev/null; then
  if need uv; then
    uv venv -q --allow-existing --python 3.12 "$V" && uv pip install -q --python "$V/bin/python" $PK
  else
    python3 -m venv "$V" && "$V/bin/python" -m pip install -q $PK
  fi
fi
"$V/bin/python" -c "import skia,cv2,uharfbuzz"
echo "voxkit is ready"
