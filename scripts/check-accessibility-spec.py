#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""Verify the Accessibility Chapter (D02 T02 §13) against WCAG 2.2 AA, schema, tokens, and shortcuts."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import accessibility_spec


def main() -> int:
    problems = accessibility_spec.validate_accessibility_spec()
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
