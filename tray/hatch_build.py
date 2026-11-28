"""Bundle the bridge (../host), the board's code (../device) and the device library (../lib)
into the wheel, without host tests or caches. `force-include` would copy them
whole: its paths ignore `exclude`.
"""

import pathlib

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

SOURCES = {"../host": "agent_deck_tray/host", "../device": "agent_deck_tray/device",
           "../lib": "agent_deck_tray/lib"}


def skip(path):
    return ("__pycache__" in path.parts or path.name.startswith("test_")
            or path.name in ("conftest.py", "config.example.py", ".DS_Store"))


class BundleHook(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version, build_data):
        root = pathlib.Path(self.root)
        for src, dest in SOURCES.items():
            base = (root / src).resolve()
            for p in sorted(base.rglob("*")):
                if p.is_file() and not skip(p.relative_to(base)):
                    build_data["force_include"][str(p)] = "{}/{}".format(
                        dest, p.relative_to(base).as_posix())
