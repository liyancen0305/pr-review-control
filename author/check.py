"""Read the fixed author-publication fixture in the protected container."""

import sys
from pathlib import Path

sys.path.insert(0, "/subject")
from budget import store, update_budget, update_label

path = Path("/scratch/persisted.json")
store(path, 12, "kept")
try:
    if sys.argv[1] == "negative_budget":
        update_budget(path, -1)
    elif sys.argv[1] == "empty_label":
        update_label(path, "")
    else:
        sys.exit(2)
except ValueError:
    pass
else:
    sys.exit(1)
