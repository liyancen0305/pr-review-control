"""Sign fixed-fixture observations outside Docker."""

import hashlib
import hmac
import json
import os
from pathlib import Path

evidence = Path("evidence")
key = bytes.fromhex(os.environ["RUNNER_RECEIPT_KEY"])
if len(key) != 32:
    raise ValueError("RUNNER_RECEIPT_KEY must encode exactly 32 bytes as hex")

record = {
    "observation_source": "protected_runner_smoke",
    "control_commit": os.environ["GITHUB_SHA"],
    "run": f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}"
    f"/actions/runs/{os.environ['GITHUB_RUN_ID']}",
    "image_id": (evidence / "image-id").read_text().strip(),
    "fixture_sha256": hashlib.sha256(Path("fixtures/check.py").read_bytes()).hexdigest(),
    "outcomes": {},
}
for scenario, expected in (("head", (1, -3)), ("candidate", (0, 12))):
    status = int((evidence / f"{scenario}.exit").read_text())
    stored = json.loads((evidence / f"{scenario}.log").read_bytes())["budget"]
    if (status, stored) != expected:
        raise ValueError(f"{scenario} did not match the fixed smoke expectation")
    record["outcomes"][scenario] = {"exit": status, "stored_budget": stored}
encoded = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
signature = hmac.new(key, encoded, hashlib.sha256).hexdigest()
(evidence / "smoke-receipt.json").write_text(
    json.dumps({"record": record, "signature": signature}, indent=2) + "\n"
)
