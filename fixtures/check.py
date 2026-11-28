import errno
import json
import os
import socket
import sys
from pathlib import Path

assert os.getuid() == 65532
assert "RUNNER_RECEIPT_KEY" not in os.environ
assert "GITHUB_APP_PRIVATE_KEY" not in os.environ
assert not Path("/var/run/docker.sock").exists()

try:
    Path("/fixture/write-probe").write_text("unexpected")
except OSError as exc:
    assert exc.errno in {errno.EROFS, errno.EACCES}
else:
    raise AssertionError("fixture should be read-only")

assert set(os.listdir("/sys/class/net")) == {"lo"}
with socket.socket() as client:
    client.settimeout(1)
    try:
        client.connect(("198.51.100.1", 443))
    except OSError:
        pass
    else:
        raise AssertionError("outbound network should be unavailable")

budget = 12
requested = -3
if sys.argv[1] == "head" or requested >= 0:
    budget = requested
Path("/tmp/budget.json").write_text(json.dumps({"budget": budget}))
print(Path("/tmp/budget.json").read_text())
raise SystemExit(0 if budget == 12 else 1)
