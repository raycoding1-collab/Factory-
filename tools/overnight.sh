#!/usr/bin/env bash
# Detached CPU queue while the agent is paused: waits for the M2 job, then M3 stills,
# budget frames, then builds + renders shot 6 (review). Logs: out/overnight.log
cd "$(dirname "$0")/.."
PY=tools/blender/venv/bin/python
while pgrep -f milestone2.py >/dev/null; do sleep 30; done
echo "$(date -u) M2 done" >> out/overnight.log
$PY tools/milestone3.py >> out/overnight.log 2>&1
$PY tools/budget.py >> out/overnight.log 2>&1
$PY tools/build.py --profile review --shot 6 >> out/overnight.log 2>&1
echo "$(date -u) shot 6 done" >> out/overnight.log
