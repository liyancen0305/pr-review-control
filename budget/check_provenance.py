"""Execute the controller's fixed budget or boundary input."""

import sys
import time
from pathlib import Path

sys.path.insert(0, "/subject")
from create import create
from update import update

path = Path("/scratch/persisted.json")
case = sys.argv[1]
if case == "failed_update":
    create(path, 12)
    try:
        update(path, -1)
    except ValueError:
        pass
    else:
        sys.exit(1)
elif case.startswith("boundary:"):
    boundary = int(case.split(":")[1])
    create(path, 12)
    update(path, boundary)
elif case == "skip":
    sys.exit(77)
elif case == "empty":
    sys.exit(4)
elif case == "timeout":
    time.sleep(60)
else:
    raise ValueError("unknown provenance control")
