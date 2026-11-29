"""Run a trusted stimulus or a proposed test in the isolated subject."""

import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, "/subject")
from create import create
from update import update

case, mode = sys.argv[1].split(":")
path = Path("/scratch/persisted.json")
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
    update(path, 20 if case == "T43" else "usable")
elif mode == "target":
    create(path, 12)
    if case == "T43":
        if update(path, 20) != 200:
            sys.exit(2)
    else:
        try:
            update(path, "")
        except ValueError:
            pass
        else:
            sys.exit(1)
else:
    raise ValueError("unsupported observation")
