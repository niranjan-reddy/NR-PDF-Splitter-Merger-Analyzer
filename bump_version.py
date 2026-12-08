"""Increment the application semantic version stored in VERSION."""

import argparse
import re
from pathlib import Path


VERSION_FILE = Path(__file__).resolve().parent / "VERSION"
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def bump(part: str) -> str:
    match = SEMVER.fullmatch(VERSION_FILE.read_text(encoding="utf-8").strip())
    if not match:
        raise SystemExit("VERSION must contain a semantic version in MAJOR.MINOR.PATCH format.")

    major, minor, patch = (int(value) for value in match.groups())
    if part == "major":
        major, minor, patch = major + 1, 0, 0
    elif part == "minor":
        minor, patch = minor + 1, 0
    else:
        patch += 1

    version = f"{major}.{minor}.{patch}"
    VERSION_FILE.write_text(version + "\n", encoding="utf-8")
    return version


def main() -> None:
    parser = argparse.ArgumentParser(description="Increment NR PDF Workshop semantic version.")
    parser.add_argument("part", choices=("major", "minor", "patch"), nargs="?", default="patch")
    args = parser.parse_args()
    print(bump(args.part))


if __name__ == "__main__":
    main()
