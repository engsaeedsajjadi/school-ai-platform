#!/usr/bin/env python3
"""License gate for production dependencies (docs/security/LICENSE_POLICY.md).

Usage:
  pip-licenses --from=mixed --format=json > py.json
  pnpm licenses list --prod --json > node.json   # whole workspace: web, mobile, desktop, packages
  python3 scripts/check_licenses.py --python py.json --node node.json
Exits non-zero if any production dependency has a license that is neither allowed nor an
explicitly reviewed exception.
"""

import argparse
import json
import re
import sys

ALLOWED = {
    "MIT", "MIT-0", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "PSF-2.0",
    "Python-2.0", "Unlicense", "0BSD", "CC0-1.0", "BlueOak-1.0.0",
    "OFL-1.1",     # fonts
    "CC-BY-4.0",   # caniuse-lite data
}
# Reviewed copyleft exceptions: used unmodified, dynamically linked/imported, license text shipped.
REVIEWED = {
    "psycopg": "LGPL-3.0-only",
    "psycopg-binary": "LGPL-3.0-only",
    "@img/sharp-libvips-linux-x64": "LGPL-3.0-or-later",
    "@img/sharp-libvips-linuxmusl-x64": "LGPL-3.0-or-later",
    "@img/sharp-libvips-linux-arm64": "LGPL-3.0-or-later",
    "@img/sharp-libvips-linuxmusl-arm64": "LGPL-3.0-or-later",
    "@img/sharp-libvips-darwin-arm64": "LGPL-3.0-or-later",
    # Not copyleft: dual Apache-2.0 / BSD-3-Clause, but its classifiers add "Dual License".
    "python-dateutil": "Apache Software License",
}
# Reviewed copyleft exceptions by package-name prefix (platform-specific binaries of one tool).
REVIEWED_PREFIX = {
    # MPL-2.0 (file-level copyleft): the CSS compiler inside Expo's bundler (@expo/metro-config).
    # It runs on the build machine only; nothing of it is in the Android or iOS app (D-89).
    "lightningcss": "MPL-2.0",
}
IGNORED_PACKAGES = {"school-api", "pip-licenses", "prettytable", "wcwidth"}
ALIASES = {
    "MIT License": "MIT", "Apache Software License": "Apache-2.0",
    "Apache License 2.0": "Apache-2.0", "Apache 2.0": "Apache-2.0", "BSD License": "BSD-3-Clause",
    "The Unlicense (Unlicense)": "Unlicense", "ISC License (ISCL)": "ISC",
    # defusedxml: the PSF License Agreement, an allowed permissive license.
    "PSFL": "PSF-2.0", "Python Software Foundation License": "PSF-2.0",
}


def _ids(expr: str) -> list[list[str]]:
    """Split 'A OR B' alternatives into lists of SPDX ids that must all be allowed: 'A AND B'
    terms and '; '-separated classifier lists (pip-licenses' mixed format)."""
    alternatives = re.split(r"\s+OR\s+", expr.strip("() "))
    return [[_id(p) for p in re.split(r";|\s+AND\s+", alt) if p.strip("() ")]
            for alt in alternatives]


def _id(term: str) -> str:
    term = term.strip()
    if term in ALIASES:
        return ALIASES[term]
    bare = term.strip("() ")
    return ALIASES.get(bare, bare)


def ok(name: str, expr: str) -> bool:
    if name in REVIEWED:
        return REVIEWED[name] in expr
    for prefix, lic in REVIEWED_PREFIX.items():
        if (name == prefix or name.startswith(prefix + "-")) and expr == lic:
            return True
    return any(all(i in ALLOWED for i in alt) for alt in _ids(expr))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--python")
    ap.add_argument("--node")
    args = ap.parse_args()
    problems: list[str] = []
    if args.python:
        with open(args.python) as f:
            for pkg in json.load(f):
                if pkg["Name"] not in IGNORED_PACKAGES and not ok(pkg["Name"], pkg["License"]):
                    problems.append(f"python {pkg['Name']}=={pkg['Version']}: {pkg['License']}")
    if args.node:
        with open(args.node) as f:
            for lic, pkgs in json.load(f).items():
                for pkg in pkgs:
                    if not ok(pkg["name"], lic):
                        problems.append(f"node {pkg['name']}: {lic}")
    for p in problems:
        print(f"NOT ALLOWED  {p}")
    print(f"license check: {'FAILED' if problems else 'ok'} ({len(problems)} problem(s))")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
