---
trigger: always_on
---
# Design Contract Rule

## Contract
- Authoritative UI contract: `design/inventory/REFERENCE.md` and `docs/product-principles.md` (Rizonesoft Office is in planning and design).

## Tokens and icons
- Brand and app icon sources live in `design/icons/apps/write-32.svg` and `assets/icons/README.md` (verified by `python scripts/build-icons.py --check`).
- App-level UI tokens will be authored with the interface spec (`todo/02-interface/TODO-02-interface-spec.md`).

## Never
- Never add raw `#RRGGBB` or `0xRRGGBB`, hardcoded `rgb()` or `ColorF`, or literal spacing, radius, or font size where a token exists.
- Never add an inline unmanaged SVG, an emoji as an icon, or an unapproved backdrop.
- Never hand-edit generated icon assets under `assets/icons/` without regenerating via `scripts/build-icons.py`.

## Static lint
- Run `python scripts/design-lint.py` (`strict` mode, `.conclave/design-lint.json`) and `python scripts/build-icons.py --check`.

## Rendered check
- No built Rizonesoft Office app binary exists yet (`D02 T01 §3` captures Microsoft Office for parity inventory); each future surface section must build or name its own rendered check.
- Planned built-app render harness spec: `D02 T02 §15` in `todo/02-interface/TODO-02-interface-spec.md`.
