#!/usr/bin/env bash
set -euo pipefail
mkdir -p evidence
image=$(docker image inspect --format '{{.Id}}' pr-review-control:smoke)
printf '%s\n' "$image" > evidence/image-id
for scenario in head candidate; do
  code=0
  timeout --kill-after=2s 20s docker run --rm --init \
    --name "p04-control-${GITHUB_RUN_ID:-local}-$scenario" \
    --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
    --user 65532:65532 --memory 128m --cpus 1 --pids-limit 32 \
    --tmpfs /tmp:size=2m,mode=1777,noexec,nosuid,nodev \
    --mount "type=bind,source=$PWD/fixtures,target=/fixture,readonly" \
    "$image" "$scenario" 2>&1 | head -c 16384 > "evidence/$scenario.log" || code=$?
  docker rm -f "p04-control-${GITHUB_RUN_ID:-local}-$scenario" >/dev/null 2>&1 || true
  printf '%s\n' "$code" > "evidence/$scenario.exit"
done
python3 - <<'PY'
import json
from pathlib import Path

evidence = Path("evidence")
for scenario, expected in (("head", (1, -3)), ("candidate", (0, 12))):
    exit_code = int((evidence / f"{scenario}.exit").read_text())
    budget = json.loads((evidence / f"{scenario}.log").read_text())["budget"]
    assert (exit_code, budget) == expected, (scenario, exit_code, budget)
PY
