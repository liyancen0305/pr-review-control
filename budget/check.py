"""Controller-owned checks run inside the sandbox."""

import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, "/subject")
from create import create
from update import update

path = Path("/scratch/persisted.json")
mode = sys.argv[1]
if mode == "generated":
    spec = importlib.util.spec_from_file_location("proposed", "/subject/test_update.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        module.test_update()
    except AssertionError:
        sys.exit(1)
elif mode == "baseline":
    create(path, 12)
    try:
        create(path, -1)
    except ValueError:
        pass
    else:
        sys.exit(1)
elif mode == "independent_update":
    create(path, 12)
    try:
        update(path, -1)
    except ValueError:
        pass
    else:
        sys.exit(1)
else:
    raise ValueError("unsupported control")
