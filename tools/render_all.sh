#!/usr/bin/env bash
# Build every review segment, then render them all (resumable). Re-run to continue.
cd "$(dirname "$0")/.."
PY=tools/blender/venv/bin/python
ORDER="6 3 2 4 5 7 8 9 10 1"
if [ "${SKIP_BUILD:-0}" != "1" ]; then
  for sh in $ORDER; do $PY tools/build.py --profile review --shot $sh --build-only || exit 1; done
fi
TAGS=$($PY -c "
import sys; sys.path.insert(0,'.')
from anim.spec import S
order=[int(x) for x in '$ORDER'.split()]
sh={s['id']:s for s in S()['shots']}
print(','.join(f\"s{i:02d}{g['name']}\" for i in order for g in sh[i]['segments']))")
$PY render/parallel.py --profile review --segments "$TAGS" --chunks 20
