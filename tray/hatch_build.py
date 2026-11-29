"""Bundle the bridge (../host), the board's code (../device) and the device library (../lib)
into the wheel, without host tests or caches. `force-include` would copy them
whole: its paths ignore `exclude`.

The sdist carries them as host/, device/ and lib/ next to pyproject.toml, so a wheel built
from the sdist (what `uv build` does by default) is the same as one built from the repo.
"""

import pathlib

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

SOURCES = ("host", "device", "lib")


def skip(path):
    return ("__pycache__" in path.parts or path.name.startswith("test_")
            or path.name in ("conftest.py", "config.example.py", ".DS_Store"))


def source(root, name):
    """The folder in an unpacked sdist (root/name), else in the repo (root/../name)."""
    for base in (root / name, root.parent / name):
        if (base / "__init__.py").is_file() or any(base.glob("*.py")):
            return base.resolve()
    raise FileNotFoundError("{} not found next to {} or in the repo".format(name, root))


class BundleHook(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version, build_data):
        root = pathlib.Path(self.root)
        for name in SOURCES:
            base = source(root, name)
            dest = name if self.target_name == "sdist" else "agent_deck_tray/" + name
            for p in sorted(base.rglob("*")):
                if p.is_file() and not skip(p.relative_to(base)):
                    build_data["force_include"][str(p)] = "{}/{}".format(
                        dest, p.relative_to(base).as_posix())
