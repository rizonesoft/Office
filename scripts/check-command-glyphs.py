#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Verify the Command Glyph Library Decision (D02 T02 §2) against inventories, pinned catalog, tokens, and notices."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import command_glyphs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate command glyph mapping, catalog, design doc, and notices.")
    parser.add_argument("--notices", type=Path, default=None, help="Optional override path to THIRD-PARTY-NOTICES.md.")
    args = parser.parse_args(argv)
    kwargs = {}
    if args.notices is not None:
        kwargs["notices_path"] = args.notices
    try:
        problems = command_glyphs.validate_command_glyphs(**kwargs)
    except (OSError, UnicodeDecodeError) as exc:
        target = args.notices if args.notices is not None else command_glyphs.DEFAULT_NOTICES
        print(f"{target}: unable to read input ({exc})", file=sys.stderr)
        return 1
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
