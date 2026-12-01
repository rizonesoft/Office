#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Validate design/SPEC.md Shell chapter and design/spec/shell-regions.svg against shell/chrome.json and tokens.json."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import shell_layout as sl


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Rizonesoft Office Shell Layout specification and diagram.")
    parser.add_argument("--spec", type=Path, default=sl.SPEC_PATH, help="Path to design/SPEC.md")
    parser.add_argument("--svg", type=Path, default=sl.SVG_PATH, help="Path to design/spec/shell-regions.svg")
    args = parser.parse_args(argv)

    try:
        spec_text = args.spec.read_text(encoding="utf-8")
        svg_text = args.svg.read_text(encoding="utf-8")
        chrome = json.loads(sl.CHROME_PATH.read_text(encoding="utf-8"))
        tokens = json.loads(sl.TOKENS_PATH.read_text(encoding="utf-8"))
        panes = json.loads(sl.PANES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"check-shell-spec: cannot read input: {exc}", file=sys.stderr)
        return 2

    problems = sl.validate_shell_spec(spec_text, svg_text, chrome, tokens, panes)
    if problems:
        for line in problems:
            print(line)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
