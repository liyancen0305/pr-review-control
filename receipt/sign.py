"""Sign the controller's format observation outside the container."""

import hashlib
import hmac
import json
import os
from pathlib import Path

key = bytes.fromhex(os.environ["RUNNER_RECEIPT_KEY"])
if len(key) != 32:
    raise ValueError("invalid receipt key length")
directory = Path("receipt-output")
record = json.loads((directory / "record.json").read_bytes())
if record["control_commit"] != os.environ["GITHUB_SHA"] or record["run_id"] != os.environ["GITHUB_RUN_ID"]:
    raise ValueError("observation belongs to another controller run")
canonical = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
signature = hmac.new(key, canonical, hashlib.sha256).hexdigest()
(directory / "receipt.json").write_text(
    json.dumps({"record": record, "signature": signature}, indent=2) + "\n"
)
