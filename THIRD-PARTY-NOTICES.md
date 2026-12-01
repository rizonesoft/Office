# Third-Party Notices

Rizonesoft Office is licensed under GPL-3.0-or-later. This file lists the third-party material the repository carries, with the licence each one requires us to reproduce. D00 T02 owns this file and adds the bundled components.

## Fonts

### Plus Jakarta Sans

- What: the Plus Jakarta Sans variable font, `design/fonts/plus-jakarta-sans/PlusJakartaSans[wght].ttf`, the suite's brand and interface typeface, bundled unmodified.
- Version: 2.071 (the font's own version string, `Version 2.071;gftools[0.9.30]`).
- Upstream: https://github.com/tokotype/PlusJakartaSans.
- Copyright: Copyright 2020 The Plus Jakarta Sans Project Authors (https://github.com/tokotype/PlusJakartaSans).
- Licence: OFL-1.1. The full licence text ships beside the font as `design/fonts/plus-jakarta-sans/OFL.txt` (also `LICENSES/OFL-1.1.txt`).
- Obligations (OFL-1.1 conditions 1 to 5): the font is never sold on its own; every copy, in the repository and in each installer and MSIX package, carries the copyright line above and the OFL text; a modified version may keep the name, because the font declares no Reserved Font Name; the authors' and copyright holders' names are never used to promote, endorse or advertise a modified version, except to acknowledge their contribution or with their written permission; and the font, modified or not, is distributed only under OFL-1.1, never under the suite's GPL.

### Selawik

- What: the Selawik Regular font, `design/fonts/selawik/selawk.ttf`, the suite's metric-compatible UI typeface (D02 T02 §1), bundled unmodified from release 1.01.
- Version: 1.01 (`Selawik_Release.zip`).
- Upstream: https://github.com/microsoft/Selawik.
- Copyright: Copyright 2015, Microsoft Corporation (www.microsoft.com), with Reserved Font Name Selawik.
- Licence: OFL-1.1. The full licence text ships beside the font as `design/fonts/selawik/OFL.txt` (also `LICENSES/OFL-1.1.txt`).
- Obligations (OFL-1.1 conditions 1 to 5): the font is never sold on its own; every copy carries the copyright line above and the OFL text; any modified version must not use the Reserved Font Name Selawik without written permission; the copyright holder's name is never used to endorse or promote a modified version; and the font is distributed only under OFL-1.1, never under the suite's GPL.

## Legal texts

### Project Harmony contributor agreements

- What: the Harmony Individual and Entity Contributor License Agreements, version 1.0, kept as published in `docs/legal/harmony/ha-cla-i-v1.txt` and `docs/legal/harmony/ha-cla-e-v1.txt` (the text of the published `.odt` files, one paragraph per block), and the two agreements `scripts/build-contributor-agreements.py` builds from them, `docs/legal/rizonesoft-cla.md` and `docs/legal/rizonesoft-cla-entity.md`.
- Changed: in the built agreements only, the placeholders are filled in (recipient, instructions, governing law), the chosen outbound licence option is kept and the other four left out, the optional Media clause is left out, and headings and a Review section are added. The templates themselves are unmodified.
- Upstream: the Project Harmony community, harmonyagreements.org, fetched 2026-11-13.
- Licence: CC-BY-3.0 (Creative Commons Attribution 3.0 Unported), as each template states; the full text is `LICENSES/CC-BY-3.0.txt`. The attribution it requires is this entry and the line at the end of each agreement.

## Data sources

### Office control identifier baseline

- What: the control identifier lists for Word, Excel, PowerPoint, Visio, Project and Outlook (Current Channel), converted by `scripts/import-office-ids.py` into `design/inventory/<app>/baseline.json`.
- Kept: identifiers, control types, positions (placement, tab set, tab, group, parents, row order) and policy ids. No labels or descriptions exist in the source, and none were added.
- Upstream: the OfficeDev `office-fluent-ui-command-identifiers` repository on GitHub, pinned at commit `b230a0df45036b2d5e8b49ebf368b3f90ada8d63` (committed 2024-03-18), imported 2026-10-20.
- Licence: MIT. The notice below is the pinned commit's `LICENSE` file, reproduced exactly (its four-space indent included, line endings as LF), as the licence requires.

```text
    MIT License

    Copyright (c) Microsoft Corporation. All rights reserved.

    Permission is hereby granted, free of charge, to any person obtaining a copy
    of this software and associated documentation files (the "Software"), to deal
    in the Software without restriction, including without limitation the rights
    to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is
    furnished to do so, subject to the following conditions:

    The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software.

    THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
    IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
    FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
    AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
    LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
    OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
    SOFTWARE
```

## Icons

### Fluent UI System Icons

- What: command glyph library for ribbon, toolbar, Backstage, pane and context-menu commands, pinned by catalog manifest `design/icons/fluent-catalog-1.1.347.json` and mapped in `design/icons/command-glyphs.json` (D02 T02 §2).
- Version: 1.1.347 (`@fluentui/svg-icons`), commit `a3de63245b4fa49c30e20d9838593a105affe774` (2026-11-22).
- Upstream: https://github.com/microsoft/fluentui-system-icons.
- Copyright: Copyright (c) 2020 Microsoft Corporation.
- Licence: MIT. The notice below is the pinned commit's `LICENSE` file, reproduced verbatim as the licence requires.

```text
MIT License

Copyright (c) 2020 Microsoft Corporation

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## How this file is maintained

- Every component the repository carries or the product redistributes has one entry here before it lands, with what it is, its pinned version or commit, upstream, copyright, licence (as an SPDX identifier on a `- Licence:` line, which `scripts/check-spdx.py --allow` reads) and obligations.
- The gate for a new entry is the dependency licence policy D03 T01 §11 writes in `docs/specs/<date>-licensing-design.md`: a component whose licence that policy does not allow does not land.
- The MSVC runtime and C++ library entries arrive with D00 T02 §6, once each is pinned and redistributed.
