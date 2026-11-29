#!/usr/bin/env bash
# Reproducible Blender install into tools/blender (git-ignored).
# download.blender.org is blocked by this environment's network policy, so we use the
# official Blender-as-a-Python-module build (bpy) that the Blender Foundation publishes
# on PyPI. Same Cycles/OIDN/compositor code as the portable build. See ASSUMPTIONS.md.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$HERE/blender"
BPY_VERSION="${BPY_VERSION:-5.2.5}"
PY="${PYTHON:-python3}"
mkdir -p "$DEST"
if [ ! -x "$DEST/venv/bin/python" ]; then
  "$PY" -m venv "$DEST/venv"
fi
"$DEST/venv/bin/pip" install -q --upgrade pip
"$DEST/venv/bin/pip" install -q -r "$HERE/../requirements.txt"   # pinned (bpy, numpy, scipy, pillow, pyyaml, pytest)
cp "$HERE/blender_wrapper.py" "$DEST/blender_wrapper.py"
cat > "$DEST/blender" <<'WRAP'
#!/usr/bin/env bash
# Emulates `blender -b [file.blend] -P script.py -- args` on top of the bpy module.
HERE="$(cd "$(dirname "$0")" && pwd)"
exec "$HERE/venv/bin/python" "$HERE/blender_wrapper.py" "$@"
WRAP
chmod +x "$DEST/blender"
"$DEST/blender" --version
