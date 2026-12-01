#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Validate design/SPEC.md Status bar chapter against word/statusbar.json, shell/chrome.json and tokens.json."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import statusbar_spec as sb


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Rizonesoft Office Status Bar specification.")
    parser.add_argument("--spec", type=Path, default=sb.SPEC_PATH, help="Path to design/SPEC.md")
    args = parser.parse_args(argv)

    try:
        spec_text = args.spec.read_text(encoding="utf-8")
        statusbar_records = json.loads(sb.STATUSBAR_PATH.read_text(encoding="utf-8"))
        chrome_records = json.loads(sb.CHROME_PATH.read_text(encoding="utf-8"))
        tokens_data = json.loads(sb.TOKENS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"check-statusbar-spec: cannot read input: {exc}", file=sys.stderr)
        return 2

    problems = sb.validate_statusbar_spec(spec_text, statusbar_records, chrome_records, tokens_data)
    if problems:
        for line in problems:
            print(line)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
