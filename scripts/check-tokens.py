#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Validate design/tokens/tokens.json against WCAG contrast, canonical palette, inventory bounds and design/SPEC.md."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import design_tokens as dt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Rizonesoft Office design tokens and SPEC.md Tokens chapter.")
    parser.add_argument("--tokens", type=Path, default=dt.TOKENS_PATH, help="Path to tokens.json")
    parser.add_argument("--spec", type=Path, default=dt.SPEC_PATH, help="Path to design/SPEC.md")
    args = parser.parse_args(argv)

    try:
        tokens_data = json.loads(args.tokens.read_text(encoding="utf-8"))
        palette_data = json.loads(dt.PALETTE_PATH.read_text(encoding="utf-8"))
        options_records = json.loads(dt.OPTIONS_PATH.read_text(encoding="utf-8"))
        spec_text = args.spec.read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError) as exc:
        print(f"check-tokens: cannot read input: {exc}", file=sys.stderr)
        return 2

    problems = dt.validate_tokens(
        tokens_data,
        palette_data=palette_data,
        options_records=options_records,
        inventory_root=ROOT,
        spec_text=spec_text,
    )
    if problems:
        for line in problems:
            print(line)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
