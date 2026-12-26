#!/usr/bin/env python3
"""Validate VOTUSTEL package lists against the Ubuntu 24.04 LTS (noble) archive.

Every package named in packages/lists/*.list must exist in noble
main, universe or multiverse for amd64. The lists are also checked for
duplicates across files and for malformed package names.

Usage:
  scripts/validate-package-lists.py [--mirror URL] [--index-dir DIR]

By default the Packages.gz indexes are downloaded from the mirror into a
temporary directory. With --index-dir, the script reads local files named
Packages-main.gz, Packages-universe.gz and Packages-multiverse.gz instead,
which lets you validate offline.
"""
from __future__ import annotations

import argparse
import gzip
import pathlib
import re
import sys
import tempfile
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
LISTS_DIR = ROOT / "packages" / "lists"
COMPONENTS = ("main", "universe", "multiverse")
DEFAULT_MIRROR = "http://archive.ubuntu.com/ubuntu"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9+.-]+$")


def read_list(path: pathlib.Path) -> list[str]:
    packages: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            packages.append(line)
    return packages


def load_indexes(mirror: str, index_dir: str | None) -> dict[str, set[str]]:
    indexes: dict[str, set[str]] = {}
    with tempfile.TemporaryDirectory(prefix="votustel-index-") as tmp:
        for component in COMPONENTS:
            if index_dir:
                path = pathlib.Path(index_dir) / f"Packages-{component}.gz"
                if not path.is_file():
                    raise FileNotFoundError(
                        f"missing index {path}; expected Packages-{component}.gz in --index-dir"
                    )
            else:
                url = f"{mirror}/dists/noble/{component}/binary-amd64/Packages.gz"
                path = pathlib.Path(tmp) / f"Packages-{component}.gz"
                print(f"Downloading {url} ...", file=sys.stderr)
                try:
                    with urllib.request.urlopen(url, timeout=60) as response:
                        path.write_bytes(response.read())
                except (urllib.error.URLError, OSError) as exc:
                    raise RuntimeError(f"could not download {url}: {exc}") from exc

            names: set[str] = set()
            with gzip.open(path, "rt", encoding="utf-8", errors="replace") as handle:
                for line in handle:
                    if line.startswith("Package: "):
                        names.add(line[len("Package: "):].strip())
            indexes[component] = names
            print(f"  noble/{component}: {len(names)} binary packages", file=sys.stderr)
    return indexes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mirror", default=DEFAULT_MIRROR, help="Ubuntu archive mirror")
    parser.add_argument(
        "--index-dir",
        help="directory containing local Packages-main.gz, Packages-universe.gz, Packages-multiverse.gz",
    )
    args = parser.parse_args()

    list_files = sorted(LISTS_DIR.glob("*.list"))
    if not list_files:
        print(f"validate-package-lists: no .list files in {LISTS_DIR}", file=sys.stderr)
        return 1

    try:
        indexes = load_indexes(args.mirror, args.index_dir)
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"validate-package-lists: {exc}", file=sys.stderr)
        return 1

    known = set().union(*indexes.values())
    all_packages: list[str] = []
    missing_any = False

    for path in list_files:
        packages = read_list(path)
        all_packages.extend(packages)
        bad_format = [p for p in packages if not NAME_RE.match(p)]
        missing = [p for p in packages if p not in known]
        status = "OK"
        if bad_format or missing:
            status = "FAIL"
            missing_any = True
        print(f"{path.name}: {len(packages)} packages, {status}")
        if bad_format:
            print(f"  malformed names: {', '.join(bad_format)}")
        if missing:
            print(f"  not found in noble amd64 main/universe/multiverse: {', '.join(missing)}")

    duplicates = sorted({p for p in all_packages if all_packages.count(p) > 1})
    optional_overlaps: list[str] = []
    if duplicates:
        # The optional 90-* lists extend the default image and may repeat a
        # package that is already installed by default (for example python3).
        default_names: list[str] = []
        optional_names: list[str] = []
        for path in list_files:
            target = optional_names if path.name.startswith("90-") else default_names
            target.extend(read_list(path))
        optional_overlaps = [p for p in duplicates if p in optional_names]
        bad_duplicates = [p for p in duplicates if default_names.count(p) > 1]
        if bad_duplicates:
            missing_any = True
            print(f"duplicate packages across default lists: {', '.join(bad_duplicates)}")
        if optional_overlaps:
            print(f"shared with optional 90-* list (allowed): {', '.join(optional_overlaps)}")

    print(f"Total: {len(all_packages)} entries across {len(list_files)} lists.")
    if missing_any:
        print("Package list validation FAILED.")
        return 1
    print("Package list validation PASSED (Ubuntu 24.04 LTS noble, amd64).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
