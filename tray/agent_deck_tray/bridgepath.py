"""Make the bundled bridge importable. host/ is a flat set of modules (bridge, tabs, settings,
...) that import each other by plain name, as when run from the repo. Importing this module
puts that folder on sys.path. In a repo checkout (editable install) it uses the repo's
host/, device/ and lib/.
"""

import pathlib
import sys

PACKAGE = pathlib.Path(__file__).resolve().parent
_bundled = PACKAGE / "host"
REPO = PACKAGE.parents[1]  # tray/agent_deck_tray -> repo root, in a checkout
HOST = _bundled if _bundled.is_dir() else REPO / "host"
DEVICE = PACKAGE / "device" if (PACKAGE / "device").is_dir() else REPO / "device"
LIB = PACKAGE / "lib" if (PACKAGE / "lib").is_dir() else REPO / "lib"
OPENCODE = PACKAGE / "opencode" if (PACKAGE / "opencode").is_dir() else REPO / "opencode"

if str(HOST) not in sys.path:
    sys.path.insert(0, str(HOST))
