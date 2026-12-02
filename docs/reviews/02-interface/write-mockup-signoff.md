## Round 1: none

- Writer: agy
- Run: 2026-12-02T02:02:11Z
- Candidate: d47e0d1b197257be1456c3981e4a94e2464bdb8e
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Skipped: astra (incomplete: no final round verdict line)
- Lines: 15
- Digest: 7a30e8a21daaa59c

Both requested validators passed for `6e8dbda9648e`. The SVG has a `1920 x 1080` viewport, a `1920 x 1032` application frame, and a `48 px` taskbar band. The nine Home ribbon groups, QAT, both ruler regions, and `816 x 1056` US Letter page are present. I saw no overlapping or clipped text in the saved mockup render.

1. **P1. The overlay contradicts the zero-delta coordinate table.** The mockup ribbon ends at `y=178`. The Word ribbon in the saved 1:1 overlay extends to approximately `y=270`, a discrepancy of about `92 px` against a `2 px` vertical tolerance. The table matches the inventory pinned to Word `16.0.20527.20150`, while the review identifies the live reference as `16.0.20625.20142`. Measure the five shell regions against a verified `fhd-100` capture of the stated build and record the actual deltas. [Mockup review](D:/GitHub/Office/design/SPEC.md:1073) · [Overlay](D:/scratch/mockup-overlay/write-overlay.png)
2. **P2. The Navigation pane and required SVG group contract are missing.** The document region draws the rulers, page, and scrollbar with no Navigation pane. All seven requested `chrome-*` IDs are absent. The status bar exposes 16 individual item groups without identifying the requested 11 zones. A consumer looking up the named regions cannot resolve them. [Document area](D:/GitHub/Office/design/mockups/write.svg:217) · [Status bar](D:/GitHub/Office/design/mockups/write.svg:260)
3. **P2. Visible controls are placeholders.** The Paragraph group's lower row contains six empty button boxes. Voice, Sensitivity, Editor, and Add-ins use the same empty circle. The vertical ruler has no graduations, and the taskbar contains a centered layout annotation. These are visible in the standalone render, independent of the overlay mismatch. [Paragraph controls](D:/GitHub/Office/design/mockups/write.svg:117) · [Ribbon commands](D:/GitHub/Office/design/mockups/write.svg:180) · [Mockup render](D:/scratch/mockup-overlay/write-mockup.png)
4. **P2. The SVG uses different colors and relies on host font availability.** Its primary accent, secondary accent, and base are `#1E4FC2`, `#163D99`, and `#F5F7FA`. The requested values are `#2563EB`, `#185ABD`, and `#F9FAFB`. The stylesheet names `Selawik, sans-serif` without loading the bundled face, so the standalone asset can render with different glyph metrics. [SVG stylesheet](D:/GitHub/Office/design/mockups/write.svg:7)

LENS adversarial: clean  
LENS integration: findings  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: clean  
HIGHEST: P1  
OVERALL: request-changes

## Round 2: none

- Writer: agy
- Run: 2026-12-02T02:12:24Z
- Candidate: 961df7aecf6a768532202be0b305f556c306b12a
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Skipped: astra (incomplete: no final round verdict line)
- Lines: 14
- Digest: bd2bd18a7adbda32

1. **P1. The reference capture exceeds the 2 px shell tolerance.** At `x=800`, the reference status bar begins around `y=1003` and ends at `y=1024`. Rows `1025..1031` are black. The mockup status bar occupies `1010..1031`, so both horizontal edges differ by about 7 px. The reference also has a roughly 7 px black inset at the left edge of the title bar. Recapture the Word client area at the specified logical size and measure its visible edges before recording the five deltas. [Reference PNG](D:/scratch/mockup-overlay/word-reference-1920x1080.png) · [Overlay](D:/scratch/mockup-overlay/write-overlay.png) · [Recorded measurements](D:/GitHub/Office/design/SPEC.md:1075)
2. **P2. Three SVG color declarations disagree with their named tokens.** `color.palette.accent.write` resolves to `#366edc`, while the SVG uses `#163d99`. `color.theme.colorful.selection.background` does not resolve, and `color.theme.colorful.border.focus` resolves to `#1a202c`, while the SVG declares `#1e4fc2`. The other annotated color values match, including the title-bar fill and base surface. Correct the bindings and regenerate the PNG. [SVG declarations](D:/GitHub/Office/design/mockups/write.svg:7) · [Token source](D:/GitHub/Office/design/tokens/tokens.json:589)
3. **P2. Visible ribbon controls still use placeholder glyphs.** All six upper-row Paragraph buttons repeat the same pair of horizontal strokes. The Paste glyph is an empty rounded rectangle. These are visible at native size, even though the lower Paragraph row and the four rightmost groups now have distinct glyphs. Draw the corresponding command symbols so each control can be identified. [Paragraph group](D:/GitHub/Office/design/mockups/write.svg:128) · [Paste glyph](D:/GitHub/Office/design/mockups/write.svg:89) · [Rendered mockup](D:/scratch/mockup-overlay/write-mockup.png)

The full SHA-256 matched the supplied digest for `e1728a07a295`. All three requested commands exited `0`. The rendered vertical ruler shows labels `1` through `7`, and the taskbar silhouettes are clear.

LENS adversarial: clean  
LENS integration: clean  
LENS source-defect: findings  
LENS consistency: findings  
LENS quality: findings  
LENS optimization: clean  
HIGHEST: P1  
OVERALL: request-changes

## Round 3: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Run: 2026-12-02T02:16:54Z
- Candidate: 9be9890ea0cb88184eb65a593f440091af862298
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 13
- Digest: 9f90c4242014b2ed

The SVG’s full SHA-256 matches the supplied digest, and all three requested checks exited `0`. The reference crop removes the previous 7 px inset. The three corrected color declarations match their tokens, and the rendered mockup shows a recognizable Paste clipboard and six distinct upper-row Paragraph commands.

1. **P2. The Quick Access Toolbar still shows Save as an empty rounded square.** In the Word reference, the control between AutoSave and Undo has a recognizable disk glyph. In the SVG, its only geometry is the button outline, and the PNG renders it empty. Draw the Save glyph and verify it at native size. [SVG control](D:/GitHub/Office/design/mockups/write.svg:37)
2. **P3. The recorded `0 px` deltas overstate the precision of the capture.** At `x=800`, the reference title-bar fill extends through `y=48` and blends at `y=49`. The ribbon remains white through `y=178`, with its lower border at `y=179`. These visible transitions are consistent with the `<= 2 px` tolerance, but the table reports exact coincidence at `48` and `178`. Record the observed offsets and identify which edge of each antialiased transition was measured. [Measurement table](D:/GitHub/Office/design/SPEC.md:1075) · [Reference capture](D:/scratch/mockup-overlay/word-reference-1920x1080.png)

LENS adversarial: clean  
LENS integration: clean  
LENS source-defect: findings  
LENS consistency: clean  
LENS quality: findings  
LENS optimization: clean  
HIGHEST: P2  
OVERALL: needs-attention

## Round 4: astra (`gpt-6.2-astra` via `codex`)

- Writer: agy
- Run: 2026-12-02T02:19:52Z
- Candidate: a18c88e69c330864c78ea61ca6e2f3452346282e
- Effort: medium
- Lenses: adversarial, integration, source-defect, consistency, quality, optimization
- Lines: 14
- Digest: 45dc30c2a87006cf

The Write mockup is ready for D02 T02 §7 sign-off. The full SVG SHA-256 matches the supplied digest, and both Round 3 findings are resolved.

- The Save glyph is recognizable at native size between AutoSave and Undo. Its clipped corner, top shutter and lower label are visible in the [1920×1080 render](D:/scratch/mockup-overlay/write-mockup.png).
- Sampling the reference at `x=800` confirms transitions at `y=49`, `78`, `179` and `1010`. Their offsets from the UIA boundaries are `+1`, `0`, `+1` and `0` pixels, respectively, all within the 2 px tolerance. The [specification note](D:/GitHub/Office/design/SPEC.md:1083) records them accurately.
- The Word specification check with `--allow-pending-signoff`, the SVG format and size check, and design lint each exited `0`.

LENS adversarial: clean  
LENS integration: clean  
LENS source-defect: clean  
LENS consistency: clean  
LENS quality: clean  
LENS optimization: clean  
HIGHEST: none  
OVERALL: approve
