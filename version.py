"""Application release version loaded from the repository VERSION file."""

import sys
from pathlib import Path


def get_version() -> str:
    if getattr(sys, "frozen", False):
        version_file = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "VERSION"
    else:
        version_file = Path(__file__).resolve().parent / "VERSION"
    version = version_file.read_text(encoding="utf-8").strip()
    if not version:
        raise RuntimeError("VERSION file is empty.")
    return version


__version__ = get_version()
