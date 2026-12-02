#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Validate design/SPEC.md ## Word, ## Mockup review, ## Sign-off, and design/mockups/write.svg (D02 T02 §7)."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import word_surface_spec


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Word Surface Chapter and Write mockup (D02 T02 §7).")
    parser.add_argument("--allow-pending-signoff", action="store_true", help="Allow pending sign-off prior to Round 1.")
    args = parser.parse_args(argv)
    problems = word_surface_spec.validate_word_surface_spec(
        require_approved_signoff=not args.allow_pending_signoff
    )
    if problems:
        for p in problems:
            print(p, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
