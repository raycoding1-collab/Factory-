#!/usr/bin/env bash
# Time-limited finish: macro/medium cuts at 3 spp, wide cuts at 2 spp (already-rendered cuts keep theirs).
cd "$(dirname "$0")/.."
PY=tools/blender/venv/bin/python
$PY render/parallel.py --profile review --segments s06d,s03a,s03b,s02c,s04b,s04c,s08b --samples 3
$PY render/parallel.py --profile review --segments s06e,s06f,s02a,s04a,s05a,s07a,s07b,s08a,s08c,s09a,s10a,s10b,s01a --samples 2
