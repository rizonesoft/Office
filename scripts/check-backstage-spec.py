#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Validate design/SPEC.md Backstage chapter against shell/chrome.json, word/backstage*.json, options.json and tokens.json."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import backstage_spec as bs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Rizonesoft Office Backstage specification.")
    parser.add_argument("--spec", type=Path, default=bs.SPEC_PATH, help="Path to design/SPEC.md")
    parser.add_argument("--options", type=Path, default=bs.OPTIONS_PATH, help="Path to word/options.json")
    args = parser.parse_args(argv)

    try:
        spec_text = args.spec.read_text(encoding="utf-8")
        chrome = json.loads(bs.CHROME_PATH.read_text(encoding="utf-8"))
        backstage = json.loads(bs.BACKSTAGE_PATH.read_text(encoding="utf-8"))
        states = json.loads(bs.BACKSTAGE_STATES_PATH.read_text(encoding="utf-8"))
        options = json.loads(args.options.read_text(encoding="utf-8"))
        tokens = json.loads(bs.TOKENS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"check-backstage-spec: cannot read input: {exc}", file=sys.stderr)
        return 2

    problems = bs.validate_backstage_spec(spec_text, chrome, backstage, states, options, tokens)
    if problems:
        for line in problems:
            print(line)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
