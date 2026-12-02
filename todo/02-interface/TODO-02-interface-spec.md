---
schema_version: 1
id: interface-spec
domain: 02-interface
status: active
title: "TODO-02 -- Interface Specification"
---

# TODO-02 -- Interface Specification

> **Goal:** `design/SPEC.md` is the governing interface document for the suite: design tokens, the shared shell, the ribbon component model, Backstage, status bar, accessibility, and one surface chapter per app. Every region and control is placed where the parity inventory measured it, cites inventory ids, and uses the suite's own visual language (tokens, open fonts, original command glyphs), so the layout matches Microsoft 365 while nothing copies Microsoft artwork. Static mockups per app carry the owner's sign-off.

> **Current state:** Measured 2026-12-01. `design/SPEC.md` and `design/tokens/tokens.json` do not exist yet; `todo/README.md` names `design/SPEC.md` as the governing interface document. The icon language (`docs/brand/icon-language.md`, `assets/icons/palette.json`, D01 T02 §1), shell chrome inventory (`design/inventory/shell/chrome.json`, D02 T01 §4), and Word parity inventories (`design/inventory/word/*.json`, D02 T01 §5, §6, §17, §31 to §37, §45, §48) are stamped and on disk.

## Inputs

- `design/inventory/**` from D02 T01: element ids, order, size and `bounds` at the reference capture profile.
- `docs/brand/icon-language.md` and `docs/brand/NAMES.md` from D01: palette, motif and names.
- Fluent UI System Icons (MIT licence, published by Microsoft on GitHub), Lucide (ISC), Phosphor (MIT) and Tabler (MIT): candidate command glyph sources for §2.
- Selawik (SIL OFL 1.1, Microsoft's open fallback metric-compatible with Segoe UI), Inter (OFL) and Noto Sans (OFL): candidate UI fonts for §1. Segoe UI, Aptos and Calibri are Microsoft-licensed and never bundled.
- WCAG 2.2 level AA: the accessibility bar for §13.
- -> XREF: D02 T01 §4 -- the shell layout is measured from the shell chrome inventory
- -> XREF: D01 T02 §1 -- command glyphs must sit visually with the app icon language
- -> XREF: D03 T01 §2 -- the GUI toolkit is chosen against the ribbon component spec in §4

## Outcome

- `design/tokens/tokens.json` defines colour, type, spacing, radius, elevation and motion tokens for the light, dark and high-contrast themes, with one accent per app.
- `design/SPEC.md` has chapters for Tokens, Shell, Ribbon, Backstage, Status bar, Accessibility and one per app, each citing inventory ids, and passes `scripts/check-design-doc.py`.
- `design/mockups/<app>.svg` exists for all six apps and `design/SPEC.md` records the independent reviewer's sign-off per app, which the owner audits later (decision 3 of `docs/specs/2026-10-23-campaign-scope-design.md`).

**Adjacency:** list=applicable @ D02 T02 §5; document=applicable @ D02 T02 §5; settings=applicable @ D02 T02 §5; reporting=not-applicable (specification only; report surfaces are specified per app in §7 to §12); notifications=applicable @ D02 T02 §3; permissions=not-applicable (no access control in the shell specification); audit=not-applicable (specification only); exchange=applicable @ D02 T02 §5; reverse=applicable @ D02 T02 §4

**Adjacency rationale:** The spec decides where product-wide surfaces live: the recent and pinned file list, Print and Export, Options and Account all sit in Backstage (§5); notifications (AutoSave state, co-authoring presence, message bars under the ribbon) sit in the shell (§3); undo and redo live in the Quick Access Toolbar and ribbon command model (§4). Implementation of each is owned by the platform and app domains authored from D03 T01 §13.

## Implementation Order

| Order | Section | Deliverable | Depends On | Status |
| ----- | ------- | ----------- | ---------- | ------ |
| 1 | §1 | Design tokens and themes | D01 T02 §1 | [x] |
| 2 | §2 | Command glyph decision | §1 | [x] |
| 3 | §3 | Shell layout chapter | §1, D02 T01 §4 | [x] |
| 4 | §4 | Ribbon component chapter | §3, D02 T01 §5 | [x] |
| 5 | §5 | Backstage chapter | §3, D02 T01 §6, D02 T01 §31 | [x] |
| 6 | §6 | Status bar chapter | §3, D02 T01 §33 | [x] |
| 7 | §7 | Word surface chapter | §2, §4, §5, §6, D02 T01 §32, D02 T01 §34, D02 T01 §35 | [ ] |
| 8 | §8 | Excel surface chapter | §2, §4, §5, §6, D02 T01 §8 | [ ] |
| 9 | §9 | PowerPoint chapter | §2, §4, §5, §6, D02 T01 §10 | [ ] |
| 10 | §10 | Visio surface chapter | §2, §4, §5, §6, D02 T01 §12 | [ ] |
| 11 | §11 | Project surface chapter | §2, §4, §5, §6, D02 T01 §14 | [ ] |
| 12 | §12 | Outlook surface chapter | §2, §4, §5, §6, D02 T01 §16 | [ ] |
| 13 | §13 | Accessibility chapter | §4, D02 T01 §17 | [x] |
| 14 | §14 | Mockups and sign-off | §2, §7, §8, §9, §10, §11, §12 | [ ] |
| 15 | §15 | Built-app rendered check harness | §14 | [ ] |
| 16 | §16 | Font metrics reference null guard | §1 | [x] |
| 17 | §17 | Standalone font reference numeric fields | §16 | [x] |
| 18 | §18 | Coauthoring mode narrow-window fallback | §6 | [x] |
| 19 | §19 | Fluent notice version mutation regression | §2 | [x] |
| 20 | §20 | Fluent notice single commit declaration | §19 | [x] |
| 21 | §21 | Mixed-case duplicate commit fixture | §20 | [x] |
| 22 | §22 | Ribbon spec duplicate group check | §4 | [x] |
| 23 | §23 | Unicode breakable space wrapping | §13 | [x] |
| 24 | §24 | Guard against premature Commit checkbox tick | D00 T03 §57 | [ ] |
| 25 | §25 | All seven mandatory break regressions | §23 | [x] |

## 1. Design Tokens and Themes

> **Started:** 2026-12-01T17:14:45Z

Tokens are the single source for every colour, size and font the interface uses, so later code never hardcodes a value. Themes cover all five captured `office-theme` choices in `design/inventory/word/options.json` (`Dark Gray`, `Black`, `White`, `Use system setting`, `Colorful`) plus Windows high-contrast (forced-colours) support, with a documented preference-resolution contract wired to the Options control in D02 T02 §5 and platform settings in D03 T01 §13.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Write `design/tokens/tokens.json` in the W3C Design Tokens Community Group format, covering all four rendered themes (`white`, `colorful`, `dark-gray`, `black`), `use-system-setting` resolution, Windows high-contrast system colour roles, per-app accents, font families, type ramp, spacing and control-size scales, corner radii, elevation and motion durations. Done when: `python scripts/check-tokens.py` validates every group, type, unit, alias, theme role and contrast ratio.
2. Write the Tokens chapter of `design/SPEC.md` and the token validator/resolver (`scripts/lib/design_tokens.py`, `scripts/check-tokens.py`, `scripts/tests/test_design_tokens.py`). Done when: `python scripts/check-design-doc.py design/SPEC.md --require Tokens`, `python scripts/check-tokens.py` and `python -m unittest scripts/tests/test_design_tokens.py` all exit 0.

- [x] Define neutral, text, border and surface colour tokens in `design/tokens/tokens.json` for all four rendered themes (`white`, `colorful`, `dark-gray`, `black`) corresponding to the five captured child records of `word.options.general.personalize-your-copy-of-microsoft-office.office-theme` in `design/inventory/word/options.json` (with `use-system-setting` resolving dynamically to `colorful` on light OS and `black` on dark OS). Done when: `scripts/check-tokens.py` enumerates every required surface (`canvas`, `base`, `ribbon`, `titlebar`, `elevated`, `subtle`), resolves every alias, and proves primary and secondary body text reach at least 4.5:1 on every surface of all four themes, with the measured ratios recorded in `design/SPEC.md`. Cheaper substitute: sampling Microsoft's hex values from screenshots or collapsing five theme choices into two.
- [x] Define one accent token per app (`write`, `grid`, `stage`, `flow`, `plan`, `mail`) in `design/tokens/tokens.json` matching `assets/icons/palette.json` (`accent`) byte for byte, plus title bar surface pairings for all themes (including `colorful`'s app-tinted title bar with contrasting foreground). Done when: `scripts/check-tokens.py` verifies all six accents match `assets/icons/palette.json` and reach at least 3.0:1 against every title bar surface where each is used (and body/title text on the `colorful` title bar reaches at least 4.5:1), failing if any accent is swapped or below threshold. Cheaper substitute: one accent for the whole suite or unchecked prose ratios.
- [x] Define the saved theme preference resolution contract in `design/SPEC.md` and a reference resolver in `scripts/lib/design_tokens.py`: default (`use-system-setting`), live OS light/dark change response, forced-colours override without mutating the saved preference, restoration of the saved preference when forced colours end, and reload persistence, naming D02 T02 §5 and D03 T01 §13 as the downstream owners wiring the Options control and settings reader. Done when: `scripts/tests/test_design_tokens.py` tests every transition and reload round-trip. Cheaper substitute: leaving theme precedence implicit in prose.
- [x] Choose the UI font from the candidates in Inputs (`Selawik`, SIL OFL 1.1, version 1.01, metric-compatible with Segoe UI) with `Plus Jakarta Sans` (SIL OFL 1.1, version 2.071, bundled at `design/fonts/plus-jakarta-sans/`) for brand display headings, put the chosen families and fallbacks in `design/tokens/tokens.json`, and record reproducible 9 pt (12 px at 96 DPI) metrics vs Segoe UI with an explicit fit criterion tied to captured controls in `design/SPEC.md`. Done when: `scripts/check-tokens.py` verifies the UI font token names the chosen family and its 9 pt fit allowance against captured control heights, failing if changed to an unapproved family or exceeding the fit allowance. Cheaper substitute: depending on Segoe UI being installed or keeping the font choice only in prose.
- [x] Define typed `typography`, `spacing` (2 px half-step and 4 px base grid, never a 1 px catch-all), `size` (named control and region heights composed from spacing), `radius`, `elevation` and `motion` (duration and easing) tokens in `design/tokens/tokens.json`, citing measured `fhd-100` inventory record IDs (`design/inventory/shell/chrome.json`, `design/inventory/word/ribbon.json`, `design/inventory/word/statusbar.json`) and recording the separate design basis for elevation shadows and motion durations in `design/SPEC.md`. Done when: `scripts/check-tokens.py` verifies each mapped ribbon/shell height token matches its cited inventory `bounds` and validates all typography, radius, elevation and motion token types and units. Cheaper substitute: arbitrary round numbers or a 1 px spacing unit.
- [x] Define complete Windows high-contrast (forced-colours) role mappings in `design/tokens/tokens.json` using CSS Color 4 system colour keywords for every surface, foreground (`CanvasText`), disabled text (`GrayText`), selection background and foreground (`Highlight`, `HighlightText`), border (`ButtonBorder`), button (`ButtonFace`, `ButtonText`), link (`LinkText`) and keyboard focus ring (`Highlight`), alongside typed colour tokens. Done when: `scripts/tests/test_design_tokens.py` resolves all high-contrast roles against both a light and a dark system palette and fails if any fixed brand colour leaks or any foreground/background pairing fails contrast. Cheaper substitute: mapping backgrounds alone or ignoring forced-colours mode.
- [x] Commit: `spec: add design tokens and themes`

**Test checkpoint:** `python scripts/check-tokens.py`, `python scripts/check-design-doc.py design/SPEC.md --require Tokens`, and `python -m unittest scripts/tests/test_design_tokens.py` all exit 0 (and `test_design_tokens.py` proves empty groups, missing theme roles, broken aliases, swapped accents, failing contrast pairs, unapproved fonts and leaked high-contrast brand colours are all refused).

> **Verified:** 2026-12-01 | §1 | b32d41a5e644b5a91d248f755ba05f70ec414e4c
> **Review:** `docs/reviews/d02-t02-s1.json`

## 2. Command Glyph Decision

> **Started:** 2026-12-01T22:16:00Z

The ribbon needs roughly two thousand small command glyphs across six apps. Decision, 2026-10-20 (owner): Fluent UI System Icons (MIT, published by Microsoft on GitHub), the closest set to Office and compatible with the product's GPL-3.0-or-later licence; original glyphs are drawn in the same style only where the set has no match.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Pin the Fluent UI System Icons release (`@fluentui/svg-icons 1.1.347`, commit `a3de63245b4fa49c30e20d9838593a105affe774`) and its upstream catalog snapshot (`design/icons/fluent-catalog-1.1.347.json`), and record the decision, gap-glyph drawing rule, and third-party MIT notice in `THIRD-PARTY-NOTICES.md`. Done when: `scripts/check-command-glyphs.py` verifies the pinned version, decision date, drawing rule, and full MIT notice with upstream copyright.
2. Map every currently inventoried `control` and glyph-bearing `menuItem` record (including gallery tiles such as `word.home.clipboard.paste.keep-text-only`) in `design/icons/command-glyphs.json` and `docs/specs/2026-12-01-command-glyphs-design.md`, and define the authoritative regular-versus-filled and colour/forced-colours state rules (consumed by `D02 T02 §4`). Done when: every in-scope record has exactly one disposition (`fluent`, `gap` with stable original-glyph ID and delivery section, or `no-glyph` with closed reason), every mapped glyph name, size (16, 20, 24 or 32), and required variant exists in the pinned release, and `scripts/tests/test_command_glyphs.py` passes.

- [x] Pin Fluent UI System Icons (`@fluentui/svg-icons 1.1.347`, commit `a3de63245b4fa49c30e20d9838593a105affe774`) in `design/icons/fluent-catalog-1.1.347.json` and record the 2026-10-20 decision, pinned version, and concrete gap-glyph drawing rule under `## Decision` in `docs/specs/2026-12-01-command-glyphs-design.md`. Done when: `scripts/check-command-glyphs.py` verifies the decision date, set name, pinned version/commit, and drawing rule. Cheaper substitute: mixing sets ad hoc per app or naming glyphs before pinning the release.
- [x] Map every in-scope inventory record (`control` and `menuItem` across `shell/chrome.json`, `word/ribbon.json`, `word/menus.json`, `word/backstage.json`, `word/backstage-states.json`, `word/panes.json`, and `word/options.json`, explicitly including glyph-bearing menu items such as `word.home.clipboard.paste.keep-text-only`, with later app inventories mapped by `D02 T02 §8` to `§12`) in `design/icons/command-glyphs.json` and summarize coverage and gaps in `docs/specs/2026-12-01-command-glyphs-design.md`. Each record gets exactly one disposition: `fluent` (glyph name, size 16/20/24/32, and required regular/filled variants verified against the pinned release), `gap` (stable original-glyph ID `office_glyph_<slug>` and named delivery section), or `no-glyph` (closed reason: `text-only`, `input-field`, `separator`, `swatch-or-preview`, `replaced-by-product`). Done when: `scripts/check-command-glyphs.py` confirms 100 percent disposition coverage and exact reported coverage percentage, and `scripts/tests/test_command_glyphs.py` proves dropping `word.home.clipboard.paste.keep-text-only`, substituting an unavailable size/variant, or omitting a gap's original-glyph ID/owner all fail. Cheaper substitute: picking glyphs per control while coding or filtering on `kind: control` alone.
- [x] Define the authoritative regular-versus-filled usage rule and foreground colour treatment in `docs/specs/2026-12-01-command-glyphs-design.md` (owned here and consumed by `D02 T02 §4` Ribbon Component Chapter) specifying concrete glyph variant (`regular`/`filled`) and foreground token (`design/tokens/tokens.json`) plus Windows forced-colours system role (`ButtonText`, `HighlightText`, `Highlight`, `GrayText`) for all six interactive states (`rest`, `hover`, `pressed`, `checked`, `disabled`, `focus`). Done when: `scripts/check-command-glyphs.py` verifies all six states and forced-colours mappings against `design/tokens/tokens.json`. Cheaper substitute: mixing regular and filled glyphs at random or deferring state rules to an unwritten chapter.
- [x] Add the Fluent UI System Icons entry (`1.1.347`, commit `a3de63245b4fa49c30e20d9838593a105affe774`, `- Licence: MIT`, upstream copyright `Copyright (c) 2020 Microsoft Corporation`, and full verbatim MIT licence text) to `THIRD-PARTY-NOTICES.md`. Done when: `scripts/check-command-glyphs.py` verifies the Fluent entry, version, copyright, and full MIT text, and `scripts/tests/test_command_glyphs.py` proves removing only the Fluent entry or altering its version fails. Cheaper substitute: a link instead of the licence text.
- [x] Commit: `spec: record command glyph library decision`

**Test checkpoint:** `python scripts/check-design-doc.py docs/specs/2026-12-01-command-glyphs-design.md --require Decision`, `python scripts/check-command-glyphs.py`, and `python -m unittest discover -s scripts/tests -p "test_command_glyphs.py"` all exit 0.

> **Verified:** 2026-12-02 | §2 | 2dd0892ecea4a3fef45a674ca954cc7bf7ae8731
> **Review:** `docs/reviews/d02-t02-s2.json`

## 3. Shell Layout Chapter

> **Started:** 2026-12-01T18:13:00Z

The Shell chapter fixes the window frame every app shares: title bar, Quick Access Toolbar, search, account, tab row, ribbon area, message bar, document area, task pane docking and status bar, with sizes at 100 percent scaling (`fhd-100`) and behaviour on resize, as measured in `design/inventory/shell/chrome.json` (96 `shell.*` records and 178 per-app override records across Excel, PowerPoint, Visio, Project, Outlook Explorer and Outlook Compose).

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Write the Shell chapter of `design/SPEC.md` with `design/spec/shell-regions.svg`, a region table citing all 96 `shell.*` records and mapping all per-app shell variants (marking uncaptured Outlook bounds as unmeasured and naming §7 to §12 as owners of app deviations), and complete behavioural contracts for dynamic layout/resize, title bar controls, search and shortcut scope, display preferences, AutoSave/co-authoring presence, message bar/Protected View, and task pane docking. Done when: `python scripts/check-shell-spec.py`, `python scripts/check-design-doc.py design/SPEC.md --require Shell`, `python scripts/check-image-asset.py design/spec/shell-regions.svg --format svg`, and `python -m unittest scripts/tests/test_shell_layout.py` all exit 0.

- [x] Draw the region diagram as an SVG `design/spec/shell-regions.svg` with dimensions from `design/inventory/shell/chrome.json` `bounds` bound to `design/tokens/tokens.json` `size.*` tokens, showing both the unobstructed frame (`documentArea` at `y=178`, `832px`) and conditional overlays (`messageBar` `32px`, `taskPaneDock` `320px`). Done when: `scripts/check-image-asset.py design/spec/shell-regions.svg --format svg` and `scripts/check-shell-spec.py` verify every region element, height label in pixels and token binding. Cheaper substitute: a screenshot of Microsoft's window or an unverified SVG.
- [x] Write the region and per-app shell coverage tables in the Shell chapter of `design/SPEC.md` (rows `<= 120` chars) citing all 96 `shell.*` records and mapping all six apps plus Outlook Explorer and Compose overrides (marking uncaptured bounds as `unmeasured` and naming §7 to §12 as owners), and specify dynamic region coexistence, narrow-window layout (`1024px`, `800px`) and post-dismissal/undocking restoration with a reference `compute_shell_layout` in `scripts/lib/shell_layout.py`. Done when: `scripts/check-shell-spec.py` verifies 100 percent `shell.*` citation, all six apps plus both Outlook window variants, and layout rectangles at `1920px` and narrow widths. Cheaper substitute: prose without ids or a Word-only shell.
- [x] Specify title bar and tab-row behaviour in the Shell chapter citing every `shell.titlebar.*`, `shell.qat.*`, `shell.search.*`, `shell.tabrow.*`, `shell.ribbonDisplay.*` and `shell.keytips.*` record: drag/double-click/snap/caption buttons, non-overlapping hit boundary between clickable `shell.titlebar.documentTitle` and draggable `shell.titlebar.caption`, `Alt+Space` system menu, `shell.titlebar.account` flyout, `shell.tabrow.comments`/`editingMode`/`share` destinations and unavailable reasons, `Alt+Q` search (voice, recent/suggested/actions/people/document/files/help, empty/loading/partial/failed/disabled states, Escape/focus return, and shortcut scope preserving document `Ctrl+K` `word.command.hyperlink`), shell display preference persistence/reversal (QAT below ribbon, QAT hide/restore, Full-screen/Show tabs only/Always show Ribbon; §4 owns command pinning, D03 T01 §13 owns runtime settings), AutoSave state machine (saved preference vs live `saving`/`saved`/`failed`/`unavailable` states so failed saves are never reported as saved), and co-authoring presence (`alone`/`collaborating`/`disconnected`). Done when: `scripts/tests/test_shell_layout.py` tests search invocation and `Ctrl+K` scope preservation, QAT/ribbon preference reload and restore, and AutoSave failure/presence transitions. Cheaper substitute: "standard window behaviour" or unverified state prose.
- [x] Specify the message bar (`shell.region.messageBar`, `information`, `warning`, `error`, `protected-view`) in the Shell chapter with `tokens.json` colour tokens (light, dark and forced-colours identifiability), trigger, primary action, dismissal effect, competing-notice priority queue, and Protected View safety (dismissing the bar never enables editing; policy-blocked documents refuse editing with a clear notice). Done when: `scripts/tests/test_shell_layout.py` tests every variant transition including Protected View dismiss vs Enable Editing vs blocked refusal. Cheaper substitute: modal dialogs for every notice or dismissing Protected View into edit mode.
- [x] Specify task pane docking, resizing, minimum widths (`211px` pane floor, `360px` protected document floor, `320px` default `size.taskPaneDefaultWidth`), keyboard operation, focus return and two-pane competition/stacking in the Shell chapter, citing Word's measured pane widths from D02 T01 §32 (`design/inventory/word/panes.json`) and assigning later app-specific pane measurements to §8 to §12. Done when: `scripts/tests/test_shell_layout.py` independently verifies default width, minimum width clamp and two-pane competition/stacking. Cheaper substitute: fixed-width panes.
- [x] Add `scripts/lib/shell_layout.py`, `scripts/check-shell-spec.py` and `scripts/tests/test_shell_layout.py` to validate the Shell chapter, `design/spec/shell-regions.svg`, inventory citations, token bindings and behavioural state machines, with negative tests proving altered inputs (missing region, omitted window variant, wrong bounds/token, omitted state) fail. Done when: `python scripts/check-shell-spec.py` and `python -m unittest scripts/tests/test_shell_layout.py` exit 0.
- [x] Commit: `spec: add shell layout chapter`

**Test checkpoint:** `python scripts/check-design-doc.py design/SPEC.md --require Shell`, `python scripts/check-image-asset.py design/spec/shell-regions.svg --format svg`, `python scripts/check-shell-spec.py`, and `python -m unittest scripts/tests/test_shell_layout.py` all exit 0.

> **Verified:** 2026-12-01 | §3 | 1b20d5f63748f217b90d92c93d8d12ef76e7bcd7
> **Review:** `docs/reviews/d02-t02-s3.json`

## 4. Ribbon Component Chapter

> **Started:** 2026-12-01T23:14:30Z

The ribbon is the hardest shared component: control types and sizes, groups and dialog launchers, galleries with in-ribbon rows and expansion, split buttons, contextual tab sets with their colour band, KeyTips, Classic versus Simplified mode (per D02 T01 §2), and the scaling rules that collapse groups as the window narrows.

**Phase:** 2
**Needs:** office, windows-host, display-session
**Surface:** no

**Build order:**

1. Add a `--measure-widths` mode to `scripts/capture-ui.py` (with unit tests in `scripts/tests/test_capture_ui.py`) that verifies the active tab, `fhd-100` display profile, and achieved client width, rejects incomplete group reads, and writes the retained measurement artifact `design/spec/ribbon-scaling-measurements.json` from live Word captures of Home (`1920, 1366, 1024, 800` px) and Insert (`1920, 1024` px). Done when: `design/spec/ribbon-scaling-measurements.json` records measured bounds, group states, and visible control IDs for all six measurements and `test_capture_ui.py` tests pass.
2. Write the Ribbon chapter (`## Ribbon`) of `design/SPEC.md`, plus `scripts/lib/ribbon_spec.py`, `scripts/check-ribbon-spec.py`, and `scripts/tests/test_ribbon_spec.py`. Done when: every `controlType` value in `design/inventory/schema.json` (all 22) has a specification, every captured `controlType` (all 18) is cited by matching-type inventory ID inside `## Ribbon`, `check-design-doc.py`, `inventory-report.py --cited-in design/SPEC.md --control-types`, `check-ribbon-spec.py`, `test_ribbon_spec.py`, and `test_capture_ui.py` (`RibbonMeasureWidths`) all exit 0.

- [x] Specify all 22 `controlType` values in `design/inventory/schema.json` (`button`, `splitButton`, `dropdown`, `gallery`, `galleryItem`, `comboBox`, `checkBox`, `radioButton`, `toggleButton`, `spinner`, `dialogLauncher`, `menu`, `dynamicMenu`, `colorPicker`, `editBox`, `label`, `separator`, `box`, `buttonGroup`, `listBox`, `slider`, `tab`) in large, medium and small sizes (and note non-ribbon/unmeasured schema types) in `## Ribbon` of `design/SPEC.md`, citing at least one matching-`controlType` inventory ID **inside `## Ribbon`** for every captured `controlType` (all 18). Specify and test type-specific interaction contracts in `test_ribbon_spec.py`: splitButton primary region invokes once while its dropdown arrow opens the menu without invoking; dialogLauncher names its target dialog from `design/inventory/word/dialogs.json` and returns focus on dismissal. Done when: each type has dimensions, all six states (rest, hover, pressed, checked, disabled, focus), design tokens from `design/tokens/tokens.json`, and passing interaction tests. Cheaper substitute: one generic button spec or chapter-wide citations only.
- [x] Specify galleries: in-ribbon row count, scroll arrows, expand drop-down, keyboard navigation, and live preview on hover with Escape rollback. Done when: the Styles gallery (`word.home.styles.styles`, `word.home.styles.styles.normal`, `word.home.styles.styles.heading-1`, etc.) cites its inventory ids and `test_ribbon_spec.py` previews two successive items, dismisses with Escape without applying either (document state, selection, and undo stack unchanged), and commits a keyboard-selected item exactly once as one undoable change (verifying resulting document state, selection, and focus). Cheaper substitute: galleries as drop-down lists.
- [x] Add `--measure-widths` to `scripts/capture-ui.py` (verifying active tab, `fhd-100` monitor profile, achieved client width, and complete group reads, with unit tests in `scripts/tests/test_capture_ui.py`), measure Word's live Home tab at `1920, 1366, 1024, 800` px and Word's live Insert tab at `1920, 1024` px, retain the capture output in `design/spec/ribbon-scaling-measurements.json`, and record the measured collapse tables in `## Ribbon` of `design/SPEC.md` (cross-checked against the retained file by `check-ribbon-spec.py`). Done when: each width lists each group's measured width, visible controls, and state (`large`, `medium`, `small`, `collapsed`). Cheaper substitute: an assumed right-to-left collapse or unverified prose numbers.
- [x] Specify the general scaling algorithm (per-group scale policies, step-down priority, and narrow overflow strip) in `## Ribbon` and implement its non-lookup reference solver in `scripts/lib/ribbon_spec.py` that reproduces the measured Word Home tab at `1920, 1366, 1024, 800` px and matches the independent live Word Insert tab at `1024` px. Done when: `test_ribbon_spec.py` proves exact reproduction on Home (all 4 widths) and Insert (`1920` and `1024` px), tests either side of a group transition threshold (`threshold + 1` vs `threshold - 1`), tests an extreme narrow width where even all-collapsed groups overflow with zero clipping and a keyboard route to every displaced command, and verifies growing the window again restores all controls. Cheaper substitute: a lookup table or horizontal scrolling of the ribbon. **Corrected 2026-11-12:** restated by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`) after its completion review: the proof was Excel's Home tab, which needs Excel's inventory, captured after this chapter; each later app's chapter (§8 to §12) proves the algorithm on its own Home tab and amends the rule here if it fails.
- [x] Specify contextual tab sets (colour band, label above the tab, activation on selection, focus and active-tab return when selection loses its context, all 16 Word `contextualTab` records in `design/inventory/word/ribbon.json`) and KeyTips (`Alt` layers, badge placement from `shell.keytips.*`, single/multi-character sequences, invalid continuation handling, `Esc` step-back at each layer, and KeyTip resolution inside collapsed groups and Simplified overflow). Done when: both cite inventory ids and `test_ribbon_spec.py` verifies context activation/deactivation, multi-character prefix, invalid continuation, Escape step-back, collapsed-group/overflow KeyTip invocation, and resulting focus and command count. Cheaper substitute: contextual commands in a floating toolbar.
- [x] Specify the Simplified Ribbon (single 40 px row, `More commands` overflow menu, deterministic per-tab primary command selection rule) and Rizonesoft Office's live Classic/Simplified switch (in `shell.ribbonDisplay.button`, persisted per-app via `D03 T01 §13` without altering independent `ribbon_mode` or `qat_visible` choices), citing all 11 main tabs and 16 contextual tabs in `design/inventory/word/ribbon.json`. Record the unattended autonomy decision for the deterministic derivation rule (and its reversal cost) in `docs/phase-runs/2026-12-01-phase-2.md`, clearly distinguishing it from measured Word behaviour. Done when: `check-ribbon-spec.py` and `test_ribbon_spec.py` prove that for every eligible Word tab (main and contextual), `primary + overflow` commands together contain every applicable command in `ribbon.json` exactly once in inventory order, and verify bidirectional Classic/Simplified switching, restart read-back via `D03 T01 §13`, and preservation of `ribbon_mode` and `qat_visible`. **Corrected 2026-12-01:** `design/inventory/word/ribbon-simplified.json` does not exist because desktop Word build `16.0.20527.20150`/`16.0.20625.20142` has no `SingleLineRibbonToggle` (`design/inventory/REFERENCE.md`, D02 T01 §5); `REFERENCE.md` records the derivation as an owner question for the phase 2 run file rather than prescribing a rule, so this section records the chosen deterministic rule under `AGENTS.md` Autonomy, and apps with a capture (Outlook) cite `ribbon-simplified.json` in their own chapter (§8 to §12). **Corrected 2026-11-12:** restated by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`) after its completion review: said every app's tabs; each later app's tabs are cited by its own chapter (§8 to §12).
- [x] Specify the shared command model behind controls: command id (`idMso` / stable record id), shared enabled/checked state with unavailable reason across ribbon, QAT (`shell.qat.*`), and `Alt+Q` search (`SearchFlyoutModel`), document `Ctrl+K` preservation (`word.command.hyperlink`), QAT pinning/unpinning with fresh-load read-back preserving surviving pin order, and Undo/Redo (`shell.qat.undo`, `shell.qat.redo`). Note that Word captures `shell.qat.redo` as a `button` (`Repeat`, `RedoOrRepeat`) while Excel captures `excel.shell.qat.redo` as a `splitButton`; specify the primary action after an edit (`Repeat`), after an undo (`Redo`), and when neither is available (disabled), and explicitly record adding a Redo split-button history list across all apps as a deliberate product improvement (`docs/product-principles.md`). Done when: `test_ribbon_spec.py` exercises the same command across ribbon, QAT, and `Alt+Q` search (identical unavailable reason and zero invocations on refusal), preserves `Ctrl+K`, tests pin/unpin/reload order, and tests Undo/Redo multi-step hover preview cancel (preserves doc and both stacks), commit (applies exact selected entries), and new edit after undo (invalidates redo branch). Cheaper substitute: controls that call handlers directly with no shared command state.
- [x] Add `scripts/lib/ribbon_spec.py`, `scripts/check-ribbon-spec.py` and `scripts/tests/test_ribbon_spec.py` validating all 22 schema `controlType` specs, all 18 captured `controlType` citations inside `## Ribbon`, all 27 Word ribbon tabs (11 main + 16 contextual), retained `design/spec/ribbon-scaling-measurements.json` parity, non-lookup scaling solver, contextual sets, KeyTips, Simplified Ribbon exact command partition, and the shared command/Undo/Redo/QAT model. Done when: `python scripts/check-ribbon-spec.py` and `python -m unittest scripts/tests/test_ribbon_spec.py` exit 0.
- [x] Commit: `spec: add ribbon component chapter`

**Test checkpoint:** `python scripts/check-design-doc.py design/SPEC.md --require Ribbon`, `python scripts/inventory-report.py --cited-in design/SPEC.md --control-types`, `python scripts/check-ribbon-spec.py`, `python -m unittest scripts/tests/test_ribbon_spec.py`, `python -m unittest scripts.tests.test_capture_ui.RibbonMeasureWidths`, and `python scripts/run-tests.py --tree-checks` all exit 0 (and every captured `controlType` reports at least 1 cited record inside `## Ribbon`).

> **Verified:** 2026-12-02 | §4 | fff49182daaf39a47c396d65811366b0014ad46a
> **Review:** `docs/reviews/d02-t02-s4.json`

## 5. Backstage Chapter

> **Started:** 2026-12-01T20:15:40Z

Backstage (the File tab) holds the product-wide document lifecycle: Home, New, Open, Info, Save, Save As, Print, Share, Export, Close, Account and Options. It is shared across apps with per-app differences recorded in the inventories.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Write the Backstage chapter (`## Backstage`, with subsections for Frame/Navigation, Home/New/Open, Info/Save/Save As/Share/Close, `### Print`, Export, Account, and `### Options`) of `design/SPEC.md` mapping all 6 `shell.backstage.*` records, all 295 `word/backstage.json` records, all 7 document states and meaningful state overrides in `word/backstage-states.json`, and all 429 `word/options.json` records (including all 11 `dialogTab` categories and 253 settings mapped to consumers or named owning sections), plus `scripts/lib/backstage_spec.py`, `scripts/check-backstage-spec.py` and `scripts/tests/test_backstage_spec.py`. Done when: `check-design-doc.py`, `check-backstage-spec.py`, `test_backstage_spec.py`, and `--tree-checks` all exit 0.

- [x] Specify the Backstage frame (`shell.backstage.frame` `1920 x 1032`, `titlebar` `48 px`, `navBar`/`navList` `160 px` `size.backstageNavWidth`, `back` `160 x 45`, `contentPane` `1760 px`), narrow-window nav collapse keeping the last entry (`Options`) reachable, all 12 Word top-level `word.backstage.*` nav entries with KeyTips (`H/N/O/I/S/A/P/Z/E/C/D/T`), keyboard routes (File tab, `Alt+F`, page KeyTips, Back, nested `Esc` restoring focus to originating control), captured shortcuts (`Ctrl+O` Backstage Open, `Ctrl+F12` file picker, `Ctrl+N` blank doc, `Ctrl+S` Save, `F12` Save As, `Ctrl+P` Print, `Ctrl+W` Close, `Alt+Q` sharing live availability/refusal, document `Ctrl+K` retaining `word.command.hyperlink`), and `§8` to `§12` ownership for later apps' entries. Done when: `test_backstage_spec.py` exercises every keyboard route, shortcut, nested Esc focus return, and collapsed-nav reachability. Cheaper substitute: a modal dialog for File or citation-only checks. **Corrected 2026-11-12:** restated by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`) after its completion review: said per-app ids; the later apps' are cited by their chapters (§8 to §12).
- [x] Specify Home, New and Open pages (`word.backstage.home.*`, `new.*`, `open.*`) with blank/template activation, Recent/Favorites/Shared with Me/This PC/Browse/connected places, list sort (name/date), pin/unpin and remove-from-list (persisted via `D03 T01 §13` and proven across reload without deleting the file), open-file-location (with missing-file refusal), search filter, empty/no-match states, partial/failed remote results with retry, picker cancellation, offline template fallback, and explicit product disposition replacing Microsoft Copilot drafting controls (`word.backstage.home.draft-*`) with the clean Start/Templates header (separate from Decision 48). Done when: `test_backstage_spec.py` exercises creation, reopening, reload persistence, remote failure/retry, cancel and missing-file refusal. Cheaper substitute: an OS file dialog only.
- [x] Specify Info, Save, Save As, Share and Close (`word.backstage.info.*`, `save`, `save-as.*`, `share.*`, `close`) and all 7 captured document states (`saved`, `read-only`, `read-only-recommended`, `final`, `compatibility`, `personal-information-removed`, `protected-view`). Done when: (a) Save/Close waits for confirmed write success so disk-full, locked-file, read-only or cancelled Save As keeps the document open and dirty, preserves the previous file, permits retry, and updates active path only on Save As success; (b) Info/Print Protected View checks document-level policy even after banner dismissal (allowed vs policy-blocked refusal reason, and Enable Printing never grants editing); (c) Manage Document models recovery selection, opening a copy, empty state, and explicit confirmation for `Delete All Unsaved Documents` (tested with 2 recovery copies); (d) editable vs read-only properties, Mark as Final + Edit Anyway reversal, Inspect Document report/remove, Version History restore, Save As folder nav/New Folder/17 formats/More Options/overwrite accept & cancel/format-loss warning/reopen are tested; (e) Share reconciles with `shell.tabrow.share`/`copy-link`/`manage-access`, dispositions email/PDF/XPS/fax/Present Online, and tests local/signed-out refusals, cancel, provider failure, handoff, and link revocation. Cheaper substitute: happy paths only.
- [x] Specify `### Print` and Export (`word.backstage.print.*`, `export.*`) with print preview (`previous-page`, `current-page`, `next-page`, `75%`, `zoom-out`, `zoom-in`, `zoom-to-page`), Printer Properties, Page Setup, all printer/page settings (`copies`, `which-printer`, `print-what`, `pages`, `two-sided-printing`, `collation`, `orientation`, `page-size`, `margins`, `pages-per-sheet`), PDF/XPS export, and Change File Type (`docx`, `doc`, `odt`, `dotx`, `txt`, `rtf`, `mht/mhtml`, `save-as-another-file-type`), naming the exact parts later apps (`§8` to `§12`) may vary. Done when: `test_backstage_spec.py` verifies print refusals (invalid copies/page range, missing/offline printer, Protected View print prompt, empty selection), preview page bounds and zoom, exact agreement between chosen settings, preview and submitted print job, and Export destination/overwrite/cancel/write-failure/output-format/active-document preservation. Cheaper substitute: the OS print dialog only. **Corrected 2026-11-12:** restated by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`) after its completion review: said every app's variants (Excel's print area, PowerPoint's handouts), which need inventories captured after this chapter; each later app's chapter (§8 to §12) lists its own.
- [x] Specify Account and `### Options` (`word.backstage.account.*`, `word.options` `824 x 646`, `ok`, `cancel`, all 11 Word `dialogTab` categories and 253 settings mapped to consumers or named owning sections, plus extension contract for `§8` to `§12`): wire both `word.backstage.account.office-theme.office-theme` and `word.options.general.personalize-your-copy-of-microsoft-office.office-theme` to the same persisted preference store (`D02 T02 §1` `resolve_theme_preference`, `D03 T01 §13`) across all 5 choices; specify signed-in/signed-out destinations for `shell.titlebar.account` flyout and explicit dispositions for Account Privacy, Office Background, Connected Services, Updates, Get Add-ins, About Write (GPL-3.0-or-later), What's New, and Microsoft subscription controls (Decision 48). Done when: `test_backstage_spec.py` proves cross-entry theme sync for all 5 choices, multi-tab Options rollback on Cancel/Esc, failed-commit preservation, reopen read-back, displaced Display Settings route to `word.options.display`, and app category registration. Cheaper substitute: a settings JSON file instead of an Options dialog. **Corrected 2026-11-12:** restated by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`) after its completion review: said every app's categories; each later app's chapter (§8 to §12) lists its own, and §14 confirms all six.
- [x] Add `scripts/lib/backstage_spec.py`, `scripts/check-backstage-spec.py` and `scripts/tests/test_backstage_spec.py` validating determinate coverage of all 6 `shell.backstage.*` records, all 295 `word/backstage.json` records, all 7 states and meaningful state overrides in `word/backstage-states.json`, and all 429 `word/options.json` records (11 categories, 253 settings), plus every behavioural state machine above, with negative tests proving removing a page subsection, child action, state override, or documented behaviour fails validation even if the Python model passes. Done when: `python scripts/check-backstage-spec.py` and `python -m unittest scripts/tests/test_backstage_spec.py` exit 0.
- [x] Commit: `spec: add Backstage chapter`

**Test checkpoint:** `python scripts/check-design-doc.py design/SPEC.md --require Backstage --require Print --require Options`, `python scripts/check-backstage-spec.py`, `python -m unittest scripts/tests/test_backstage_spec.py`, and `python scripts/run-tests.py --tree-checks` all exit 0.

> **Verified:** 2026-12-01 | §5 | 816a9f50313cc0fcd0721810d81fa3165f267ef6
> **Review:** `docs/reviews/d02-t02-s5.json`

## 6. Status Bar Chapter

> **Started:** 2026-12-01T19:16:30Z

The status bar shows document state on the left and view and zoom controls on the right, and each app customises it through a right-click menu.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Write the Status bar chapter (`## Status bar`) of `design/SPEC.md` citing all 10 `shell.statusbar.*` records, all 48 `word.statusbar.*` records in exact inventory order with control types and captured check states, and `word.view.zoom.zoom`, plus `scripts/lib/statusbar_spec.py`, `scripts/check-statusbar-spec.py` and `scripts/tests/test_statusbar_spec.py`. Done when: `check-design-doc.py`, `check-statusbar-spec.py` and `test_statusbar_spec.py` all exit 0.

- [x] Specify the shared status bar frame (`shell.statusbar.*`, height `22 px` bound to `size.statusbarHeight`, left and right zones) in `## Status bar` of `design/SPEC.md`, reconciling `shell.statusbar.rightZone` (`x=1482`) with Word's measured `word.statusbar.right.display-settings` (`x=1441`), and define the narrow-window overflow priority and fallback reachability with a reference `compute_statusbar_layout` in `scripts/lib/statusbar_spec.py`. Done when: `check-statusbar-spec.py` and `test_statusbar_spec.py` verify non-overlapping rectangles at `1920 px` and narrow widths (`800 px`, `600 px`) where zones would otherwise collide. Cheaper substitute: a per-app status bar with no shared frame or undecided overflow.
- [x] Specify every visible Word status bar item (all 16 `statusItem` records in order with `controlType`, live value, click action, selection/reversal for Read Mode, Print Layout and Web Layout, unavailable reason and command/section owner) and all 28 `word.statusbar.customize.*` menu entries (mapped to affected controls including multi-control `View Shortcuts`/`Zoom Slider` and conditional items such as `Signatures`, captured `checked` states, `D02 T01 §39` defaults, keyboard open/toggle/dismiss/focus return, and per-user per-app temp-file-then-replace persistence owned by `D03 T01 §13`). Done when: `test_statusbar_spec.py` exercises toggle, menu reopen, toggle-back restore and restart read-back, and preserves `Alt+Q` search and document `Ctrl+K` (`word.command.hyperlink`). Cheaper substitute: a fixed set of items or a label list without interaction and persistence contracts.
- [x] Specify the zoom slider (`word.statusbar.right.zoom`, `slider`), zoom buttons (`zoom-out`/`zoom-in`, 10-point steps), zoom percentage button (`word.statusbar.right.zoom-2`, `button`) and shared Zoom dialog (`word.view.zoom.zoom` in `design/inventory/word/ribbon.json`: Word `10` to `500` percent range, presets, fit modes, custom-entry validation, `OK` apply and `Cancel` rollback, active zoom sync across controls, and each later app `§8` to `§12` stating its own items and range). Done when: `test_statusbar_spec.py` verifies boundaries, invalid entry refusal, cancellation and successful change from both status bar and ribbon entry points. Cheaper substitute: one zoom range for every app or two numbers without dialog validation. **Corrected 2026-11-12:** restated by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`) after its completion review: also asked for Excel's range from an inventory captured after this chapter; each later app's chapter (§8 to §12) states its own items and range.
- [x] Add `scripts/lib/statusbar_spec.py`, `scripts/check-statusbar-spec.py` and `scripts/tests/test_statusbar_spec.py` validating all 48 Word status-bar records, all 10 `shell.statusbar.*` records, item order, control roles, menu check states and zoom/layout behaviour, with negative tests proving removing a menu item, inverting a check state or describing `word.statusbar.right.zoom-2` as a `slider` fails. Done when: `python scripts/check-statusbar-spec.py` and `python -m unittest scripts/tests/test_statusbar_spec.py` exit 0.
- [x] Commit: `spec: add status bar and zoom chapter`

**Test checkpoint:** `python scripts/check-design-doc.py design/SPEC.md --require "Status bar"`, `python scripts/check-statusbar-spec.py`, and `python -m unittest scripts/tests/test_statusbar_spec.py` all exit 0.

> **Verified:** 2026-12-01 | §6 | 205ca1960e1a11a071d3f540b6b7ef3b8fdb341b
> **Review:** `docs/reviews/d02-t02-s6.json`

## 7. Word Surface Chapter

> **Started:** 2026-12-02T01:29:30Z

The Word chapter specifies the word processor's surface: every tab and contextual tab with groups and controls in inventory order, the document canvas (page view, margins, rulers, navigation pane, comments margin, track-changes balloons), views, panes and dialogs.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Incorporate prerequisites from Implementation Order (`D02 T02 §2`, `§4`, `§5`, `§6`, `D02 T01 §32`, `§34`, `§35`) and write `## Word`, `## Mockup review`, and `## Sign-off` in `design/SPEC.md`, draw `design/mockups/write.svg` at `1920 x 1080`, overlay against a live Microsoft Word `1920 x 1080` reference capture in `<scratch>\mockup-overlay\`, and add `scripts/lib/word_surface_spec.py`, `scripts/check-word-spec.py`, and `scripts/tests/test_word_surface_spec.py`. Done when: build passes all checks, Round 1 independent review approves `design/mockups/write.svg` and `## Word`, and `## Sign-off` records that approved verdict and `design/mockups/write.svg` SHA-256 before Completion review.

- [x] Specify every Word tab and contextual tab (all 11 main tabs, 16 contextual tabs, 143 groups in exact inventory order, and full inventory coverage of all 581 controls and 7,934 menu items in `design/inventory/word/ribbon.json` with parentage, order, measured `fhd-100` bounds, command/behaviour owner, contextual-tab activation conditions, and `Alt+Q` / document `Ctrl+K` shortcut preservation) in `## Word` of `design/SPEC.md` and `scripts/lib/word_surface_spec.py`. Done when: `inventory-report.py --cited-in design/SPEC.md --app word --kind tab` and `--kind contextualTab` both report 100 percent, `check-word-spec.py` verifies complete ribbon inventory coverage and contextual-tab rules, and negative tests fail when `Table Design` activates outside a table or a control is moved to the wrong group. Cheaper substitute: a tab list or representative controls only.
- [x] Specify the document canvas (page shadows, page gap, horizontal and vertical rulers, margins, text boundaries, selection colours, comment margin, track-changes balloons with `design/tokens/tokens.json` tokens and pixel dimensions) and all 8 Word panes (`design/inventory/word/panes.json`: opener, docking, bounds, complete child control inventory, empty/disabled states, and close path). Done when: `check-word-spec.py` verifies all 8 panes and every child control against `panes.json`, and negative tests fail for a missing pane child or wrong opener. Cheaper substitute: pane bounds without child controls.
- [x] Specify all seven Word views (`Read Mode`, `Print Layout`, `Web Layout`, `Outline`, `Draft`, `Focus`, `Immersive Reader`) citing `word.view.views.*` and `word.view.immersive.*`: distinct canvas presentation, shown/hidden shell regions, entry/exit commands, active contextual tabs, and return-to-prior-view state on exit (`WordViewController` in `scripts/lib/word_surface_spec.py`). Done when: `test_word_surface_spec.py` proves Draft versus Print Layout page presentation and return from Focus and Immersive Reader. Cheaper substitute: identical region lists across views.
- [x] Specify every Word dialog in `design/inventory/word/dialogs.json` (all 12 dialogs, 14 `dialogTab`s, full 259-setting field inventory, openers, `fhd-100` bounds, tab placement, validation, apply/cancel, and persistent setting consumers) plus `word.options` resolved through `design/inventory/word/options.json` and `## Backstage`. Done when: `inventory-report.py --cited-in design/SPEC.md --app word --kind dialog` reports 100 percent (13 of 13), `check-word-spec.py` verifies all 12 dialogs, 14 tabs and 259 settings, and negative tests fail for a wrong opener, field under wrong tab, or missing field. Cheaper substitute: key fields only.
- [x] Draw the word-processor mock-up in `design/mockups/write.svg` (`write` from `docs/brand/NAMES.md`) at `1920 x 1080` from `design/tokens/tokens.json` (§1), `design/icons/command-glyphs.json` (§2) and this chapter, with the Home tab (all 9 groups), horizontal and vertical rulers, a Letter page with shadow and sample text, and the status bar (all 16 visible items), and no Microsoft artwork. Done when: `python scripts/check-image-asset.py design/mockups/write.svg --format svg --size 1920x1080` and `python scripts/design-lint.py` exit 0, `check-word-spec.py` verifies region geometry within 1 pixel of `## Shell` AND all required visible elements, and a negative test removing required content while keeping region rects fails. Cheaper substitute: empty shell rectangles or a traced screenshot of Word. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [x] Overlay `design/mockups/write.svg` (rendered to `1920 x 1080` PNG) on a live Microsoft Word `1920 x 1080` reference capture in `<scratch>\mockup-overlay\` (never committed) and record the capture identity, source coordinates, mockup coordinates, and absolute edge deltas (`|dx|, |dy|, |dw|, |dh|`) for every shared region in `design/SPEC.md` under `## Mockup review`. Done when: every shared region's absolute edge delta is `<= 2 px`, verified by `check-word-spec.py`, with negative tests failing on a missing region or `+/- 3 px` shift. Cheaper substitute: committing Microsoft pixels or signed/unmeasured zeroes. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [x] After independent Round 1 review approves the built `design/mockups/write.svg` and `## Word`, record the independent reviewer's sign-off in `design/SPEC.md` under `## Sign-off`: date, reviewer and model, approved verdict against `## Word`, `design/mockups/write.svg` SHA-256 digest, and the review record path (`docs/reviews/02-interface/D02-T02-s7.md`), with a line that the owner audits it later (`docs/specs/2026-10-23-campaign-scope-design.md`, decision 3). Done when: `check-word-spec.py` verifies the row against `docs/reviews/02-interface/D02-T02-s7.md` and `design/mockups/write.svg` SHA-256, and negative tests fail on a `needs-attention` verdict or superseded SVG digest. Cheaper substitute: the writer signing its own mock-up or approving before review. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Commit: `spec: add Word surface chapter`

**Test checkpoint:** `python scripts/inventory-report.py --cited-in design/SPEC.md --app word --kind tab`, `--kind contextualTab`, and `--kind dialog` all report 100 percent; `python scripts/check-image-asset.py design/mockups/write.svg --format svg --size 1920x1080`, `python scripts/check-design-doc.py design/SPEC.md --require Word --require "Mockup review" --require Sign-off`, `python scripts/check-word-spec.py`, `python -m unittest scripts/tests/test_word_surface_spec.py`, `python scripts/design-lint.py`, and `python scripts/run-tests.py --tree-checks` all exit 0; and `design/SPEC.md` holds Write's approved row under `## Sign-off`.

## 8. Excel Surface Chapter

The Excel chapter specifies the spreadsheet surface: tabs and contextual tabs, Name Box and formula bar, grid (headers, gridlines, selection, fill handle, freeze panes, split), sheet tabs, Excel views, panes and dialogs.

**Phase:** 5
**Needs:** none
**Surface:** no

**Build order:**

1. Write the Excel chapter of `design/SPEC.md` citing `excel.*` ids. Done when: every `excel.*` tab and dialog id is cited.

- [ ] Specify each Excel tab as a table of groups with control ids in the Excel chapter. Done when: the report shows 100 percent of Excel `tab` records cited. Cheaper substitute: a tab list without groups.
- [ ] Specify the grid: default column width and row height, header styles, gridline colour token, active cell border, selection fill, fill handle, marching ants, freeze and split lines. Done when: each element has tokens and pixel sizes from the inventory. Cheaper substitute: an HTML table look.
- [ ] Specify the Name Box, formula bar expand behaviour, sheet tab strip (navigation arrows, new sheet, colours, context menu) and Normal, Page Break Preview and Page Layout views. Done when: each cites its ids. Cheaper substitute: Normal view only.
- [ ] Specify every Excel dialog in `design/inventory/excel/dialogs.json`. Done when: dialog citations reach 100 percent. Cheaper substitute: names only.
- [ ] Prove the Ribbon chapter's scaling algorithm on Excel: measure the Excel Home tab's group collapse at 1024 pixels with `scripts/capture-ui.py` and compare it with the algorithm applied by hand. Done when: they match, or the Ribbon chapter's rule is amended in `design/SPEC.md` until both this tab and the Word tabs it was derived from match. Cheaper substitute: assuming a rule derived from Word holds here. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Add Excel's part to the Backstage chapter of `design/SPEC.md`: its Simplified Ribbon tabs, its Print and Export variants and its Options categories, each with its owner chapter. Done when: `python scripts/inventory-report.py --cited-in design/SPEC.md --app excel` reports 100 percent of Excel's Backstage page and Options setting records cited. Cheaper substitute: Word's pages under another name. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Add Excel's part to the Status bar and Accessibility chapters of `design/SPEC.md`: its status bar items, customise menu and zoom range from `design/inventory/excel/`, and its F6 cycle order. Done when: the same report shows 100 percent of Excel's status bar item records cited and the cycle order names every region of this chapter. Cheaper substitute: Word's items and range. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Draw the spreadsheet mock-up in `design/mockups/<app-id>.svg` (the app's id in `docs/brand/NAMES.md`) at 1920 by 1080 from the tokens (§1), the glyph set (§2) and this chapter, with the Home tab, the formula bar, the grid, the sheet tabs and the status bar, and no Microsoft artwork. Done when: `python scripts/check-image-asset.py design/mockups/<app-id>.svg --format svg` exits 0 and the mock-up's region sizes match the Shell chapter within 1 pixel. Cheaper substitute: a traced screenshot of Excel. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Overlay the mock-up on its Microsoft reference capture in `R:\scratch\mockup-overlay\` and record the region offsets in `design/SPEC.md` under `## Mockup review`, in this app's rows. Done when: every region is within 2 pixels of the capture. Cheaper substitute: committing the overlay with Microsoft pixels in it. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Record the independent reviewer's sign-off of this app's mock-up in `design/SPEC.md` under `## Sign-off`: date, reviewer and model, verdict against this chapter, and the review record path, with a line that the owner audits it later (`docs/specs/2026-10-23-campaign-scope-design.md`, decision 3). Done when: this app's row carries a date, reviewer, verdict and record. Cheaper substitute: the writer signing its own mock-up. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Commit: `spec: add Excel surface chapter`

**Test checkpoint:** `python scripts/inventory-report.py --cited-in design/SPEC.md --app excel` reports 100 percent of `tab`, `contextualTab` and `dialog` records cited. **Corrected 2026-11-12:** and `python scripts/check-image-asset.py design/mockups/<app-id>.svg --format svg` exits 0 for this app's mock-up, and `design/SPEC.md` holds this app's row under `## Sign-off`.

## 9. PowerPoint Chapter

The PowerPoint chapter specifies the presentation surface: tabs and contextual tabs, thumbnail pane, slide canvas with guides and smart guides, notes pane, the master views, Slide Show and Presenter View, panes and dialogs.

**Phase:** 5
**Needs:** none
**Surface:** no

**Build order:**

1. Write the PowerPoint chapter of `design/SPEC.md` citing `powerpoint.*` ids. Done when: every tab, view and dialog id is cited.

- [ ] Specify each PowerPoint tab as a table of groups with control ids. Done when: the report shows 100 percent of PowerPoint `tab` records cited. Cheaper substitute: a tab list without groups.
- [ ] Specify the Normal view layout: thumbnail pane, slide canvas centring and scaling, guides, smart guides, notes pane and resize splitters. Done when: each element has tokens and sizes. Cheaper substitute: a fixed-size canvas.
- [ ] Specify Slide Show and Presenter View chrome and controls. Done when: Presenter View regions cite the inventory `view` record. Cheaper substitute: full-screen canvas without presenter tools.
- [ ] Specify every PowerPoint dialog and master view. Done when: dialog and view citations reach 100 percent. Cheaper substitute: names only.
- [ ] Prove the Ribbon chapter's scaling algorithm on PowerPoint: measure the PowerPoint Home tab's group collapse at 1024 pixels with `scripts/capture-ui.py` and compare it with the algorithm applied by hand. Done when: they match, or the Ribbon chapter's rule is amended in `design/SPEC.md` until both this tab and the Word tabs it was derived from match. Cheaper substitute: assuming a rule derived from Word holds here. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Add PowerPoint's part to the Backstage chapter of `design/SPEC.md`: its Simplified Ribbon tabs, its Print and Export variants and its Options categories, each with its owner chapter. Done when: `python scripts/inventory-report.py --cited-in design/SPEC.md --app powerpoint` reports 100 percent of PowerPoint's Backstage page and Options setting records cited. Cheaper substitute: Word's pages under another name. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Add PowerPoint's part to the Status bar and Accessibility chapters of `design/SPEC.md`: its status bar items, customise menu and zoom range from `design/inventory/powerpoint/`, and its F6 cycle order. Done when: the same report shows 100 percent of PowerPoint's status bar item records cited and the cycle order names every region of this chapter. Cheaper substitute: Word's items and range. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Draw the presentation mock-up in `design/mockups/<app-id>.svg` (the app's id in `docs/brand/NAMES.md`) at 1920 by 1080 from the tokens (§1), the glyph set (§2) and this chapter, with the Home tab, the slide thumbnails, a slide and the status bar, and no Microsoft artwork. Done when: `python scripts/check-image-asset.py design/mockups/<app-id>.svg --format svg` exits 0 and the mock-up's region sizes match the Shell chapter within 1 pixel. Cheaper substitute: a traced screenshot of PowerPoint. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Overlay the mock-up on its Microsoft reference capture in `R:\scratch\mockup-overlay\` and record the region offsets in `design/SPEC.md` under `## Mockup review`, in this app's rows. Done when: every region is within 2 pixels of the capture. Cheaper substitute: committing the overlay with Microsoft pixels in it. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Record the independent reviewer's sign-off of this app's mock-up in `design/SPEC.md` under `## Sign-off`: date, reviewer and model, verdict against this chapter, and the review record path, with a line that the owner audits it later (`docs/specs/2026-10-23-campaign-scope-design.md`, decision 3). Done when: this app's row carries a date, reviewer, verdict and record. Cheaper substitute: the writer signing its own mock-up. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Commit: `spec: add PowerPoint surface chapter`

**Test checkpoint:** `python scripts/inventory-report.py --cited-in design/SPEC.md --app powerpoint` reports 100 percent of `tab`, `view` and `dialog` records cited. **Corrected 2026-11-12:** and `python scripts/check-image-asset.py design/mockups/<app-id>.svg --format svg` exits 0 for this app's mock-up, and `design/SPEC.md` holds this app's row under `## Sign-off`.

## 10. Visio Surface Chapter

The Visio chapter specifies the diagramming surface: tabs and contextual tabs, Shapes pane and stencils, drawing page with rulers and grid, page tabs, connectors and glue feedback, Pan and Zoom, Shape Data and Size and Position panes, and dialogs.

**Phase:** 5
**Needs:** none
**Surface:** no

**Build order:**

1. Write the Visio chapter of `design/SPEC.md` citing `visio.*` ids. Done when: every tab, pane and dialog id is cited.

- [ ] Specify each Visio tab as a table of groups with control ids. Done when: the report shows 100 percent of Visio `tab` records cited. Cheaper substitute: a tab list without groups.
- [ ] Specify the Shapes pane and the drag-to-canvas interaction (drop preview, AutoConnect arrows, Quick Shapes mini toolbar). Done when: each interaction state has tokens. Cheaper substitute: a click-to-insert list.
- [ ] Specify the drawing page chrome: rulers, grid, guides, page tabs, connection point and glue highlights. Done when: each element has tokens and sizes. Cheaper substitute: a blank canvas.
- [ ] Specify every Visio pane and dialog. Done when: pane and dialog citations reach 100 percent. Cheaper substitute: names only.
- [ ] Specify the modernised Visio surface under `### Modernisation` in its chapter of `design/SPEC.md`: every inventoried tab, group and command keeps its place, drawn with the Word, Excel and PowerPoint shell (title bar with search, Fluent glyphs, rounded controls, Mica, light and dark themes, the Simplified Ribbon option, Backstage, task panes, dialogs and status bar), and a table lists each layout change from the classic app (for example the Shapes window as a task pane, the ruler and grid colours, and the status bar page tabs) with the Word, Excel or PowerPoint pattern it follows and the inventory ids it moves. Done when: the table has a row per changed region and `python scripts/inventory-report.py --cited-in design/SPEC.md --app visio` still reports 100 percent. Cheaper substitute: copying the classic app's dated layout, or redesigning beyond patterns Word, Excel and PowerPoint already use. Owner request 2026-10-22 (`docs/specs/2026-10-23-campaign-scope-design.md`, decision 5).
- [ ] Prove the Ribbon chapter's scaling algorithm on Visio: measure the Visio Home tab's group collapse at 1024 pixels with `scripts/capture-ui.py` and compare it with the algorithm applied by hand. Done when: they match, or the Ribbon chapter's rule is amended in `design/SPEC.md` until both this tab and the Word tabs it was derived from match. Cheaper substitute: assuming a rule derived from Word holds here. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Add Visio's part to the Backstage chapter of `design/SPEC.md`: its Simplified Ribbon tabs, its Print and Export variants and its Options categories, each with its owner chapter. Done when: `python scripts/inventory-report.py --cited-in design/SPEC.md --app visio` reports 100 percent of Visio's Backstage page and Options setting records cited. Cheaper substitute: Word's pages under another name. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Add Visio's part to the Status bar and Accessibility chapters of `design/SPEC.md`: its status bar items, customise menu and zoom range from `design/inventory/visio/`, and its F6 cycle order. Done when: the same report shows 100 percent of Visio's status bar item records cited and the cycle order names every region of this chapter. Cheaper substitute: Word's items and range. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Draw the diagram mock-up in `design/mockups/<app-id>.svg` (the app's id in `docs/brand/NAMES.md`) at 1920 by 1080 from the tokens (§1), the glyph set (§2) and this chapter, with the Home tab, the Shapes pane, a drawing page and the status bar, and no Microsoft artwork. Done when: `python scripts/check-image-asset.py design/mockups/<app-id>.svg --format svg` exits 0 and the mock-up's region sizes match the Shell chapter within 1 pixel. Cheaper substitute: a traced screenshot of Visio. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Overlay the mock-up on its Microsoft reference capture in `R:\scratch\mockup-overlay\` and record the region offsets in `design/SPEC.md` under `## Mockup review`, in this app's rows. Done when: every region this chapter's `### Modernisation` table leaves unchanged is within 2 pixels of the capture, and every region it changes matches its row's position and size within 2 pixels. Cheaper substitute: committing the overlay with Microsoft pixels in it, or holding a modernised region to the classic capture. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Record the independent reviewer's sign-off of this app's mock-up in `design/SPEC.md` under `## Sign-off`: date, reviewer and model, verdict against this chapter and its `### Modernisation` table, and the review record path, with a line that the owner audits it later (`docs/specs/2026-10-23-campaign-scope-design.md`, decision 3). Done when: this app's row carries a date, reviewer, verdict and record. Cheaper substitute: the writer signing its own mock-up. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Commit: `spec: add Visio surface chapter`

**Test checkpoint:** `python scripts/inventory-report.py --cited-in design/SPEC.md --app visio` reports 100 percent of `tab`, `pane` and `dialog` records cited. **Corrected 2026-11-12:** and `python scripts/check-image-asset.py design/mockups/<app-id>.svg --format svg` exits 0 for this app's mock-up, and `design/SPEC.md` holds this app's row under `## Sign-off`.

## 11. Project Surface Chapter

The Project chapter specifies the scheduling surface: tabs and contextual Format tabs, the Timeline band, the split Gantt view (sheet plus chart with a draggable divider), every built-in view, the view bar, task and resource forms, and dialogs.

**Phase:** 5
**Needs:** none
**Surface:** no

**Build order:**

1. Write the Project chapter of `design/SPEC.md` citing `project.*` ids. Done when: every tab, view and dialog id is cited.

- [ ] Specify each Project tab as a table of groups with control ids. Done when: the report shows 100 percent of Project `tab` records cited. Cheaper substitute: a tab list without groups.
- [ ] Specify the Gantt view: sheet columns, chart timescale tiers, bar styles, link lines, today line, progress, critical path colouring and divider behaviour. Done when: each element has tokens. Cheaper substitute: a static bar chart.
- [ ] Specify the other built-in views from `design/inventory/project/panes.json`. Done when: view citations reach 100 percent. Cheaper substitute: Gantt only.
- [ ] Specify every Project dialog. Done when: dialog citations reach 100 percent. Cheaper substitute: names only.
- [ ] Specify the modernised Project surface under `### Modernisation` in its chapter of `design/SPEC.md`: every inventoried tab, group and command keeps its place, drawn with the Word, Excel and PowerPoint shell (title bar with search, Fluent glyphs, rounded controls, Mica, light and dark themes, the Simplified Ribbon option, Backstage, task panes, dialogs and status bar), and a table lists each layout change from the classic app (for example the Gantt bar styles, the timeline, the view bar, and grid headers matching Excel's) with the Word, Excel or PowerPoint pattern it follows and the inventory ids it moves. Done when: the table has a row per changed region and `python scripts/inventory-report.py --cited-in design/SPEC.md --app project` still reports 100 percent. Cheaper substitute: copying the classic app's dated layout, or redesigning beyond patterns Word, Excel and PowerPoint already use. Owner request 2026-10-22 (`docs/specs/2026-10-23-campaign-scope-design.md`, decision 5).
- [ ] Prove the Ribbon chapter's scaling algorithm on Project: measure the group collapse of Project's Task tab (its first tab; Project has no Home tab) at 1024 pixels with `scripts/capture-ui.py` and compare it with the algorithm applied by hand. Done when: they match, or the Ribbon chapter's rule is amended in `design/SPEC.md` until both this tab and the Word tabs it was derived from match. Cheaper substitute: assuming a rule derived from Word holds here. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Add Project's part to the Backstage chapter of `design/SPEC.md`: its Simplified Ribbon tabs, its Print and Export variants and its Options categories, each with its owner chapter. Done when: `python scripts/inventory-report.py --cited-in design/SPEC.md --app project` reports 100 percent of Project's Backstage page and Options setting records cited. Cheaper substitute: Word's pages under another name. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Add Project's part to the Status bar and Accessibility chapters of `design/SPEC.md`: its status bar items, customise menu and zoom range from `design/inventory/project/`, and its F6 cycle order. Done when: the same report shows 100 percent of Project's status bar item records cited and the cycle order names every region of this chapter. Cheaper substitute: Word's items and range. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Draw the project mock-up in `design/mockups/<app-id>.svg` (the app's id in `docs/brand/NAMES.md`) at 1920 by 1080 from the tokens (§1), the glyph set (§2) and this chapter, with the Task tab, the timeline, a Gantt chart and the status bar, and no Microsoft artwork. Done when: `python scripts/check-image-asset.py design/mockups/<app-id>.svg --format svg` exits 0 and the mock-up's region sizes match the Shell chapter within 1 pixel. Cheaper substitute: a traced screenshot of Project. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Overlay the mock-up on its Microsoft reference capture in `R:\scratch\mockup-overlay\` and record the region offsets in `design/SPEC.md` under `## Mockup review`, in this app's rows. Done when: every region this chapter's `### Modernisation` table leaves unchanged is within 2 pixels of the capture, and every region it changes matches its row's position and size within 2 pixels. Cheaper substitute: committing the overlay with Microsoft pixels in it, or holding a modernised region to the classic capture. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Record the independent reviewer's sign-off of this app's mock-up in `design/SPEC.md` under `## Sign-off`: date, reviewer and model, verdict against this chapter and its `### Modernisation` table, and the review record path, with a line that the owner audits it later (`docs/specs/2026-10-23-campaign-scope-design.md`, decision 3). Done when: this app's row carries a date, reviewer, verdict and record. Cheaper substitute: the writer signing its own mock-up. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Commit: `spec: add Project surface chapter`

**Test checkpoint:** `python scripts/inventory-report.py --cited-in design/SPEC.md --app project` reports 100 percent of `tab`, `view` and `dialog` records cited. **Corrected 2026-11-12:** and `python scripts/check-image-asset.py design/mockups/<app-id>.svg --format svg` exits 0 for this app's mock-up, and `design/SPEC.md` holds this app's row under `## Sign-off`.

## 12. Outlook Surface Chapter

The Outlook chapter specifies the mail and calendar surface for the client chosen in D02 T01 §2: module ribbons, navigation bar, folder pane, message list, reading pane, compose window, calendar views, People, Tasks, search, panes and dialogs.

**Phase:** 5
**Needs:** none
**Surface:** no

**Build order:**

1. Write the Outlook chapter of `design/SPEC.md` citing `outlook.*` ids. Done when: every module, view and dialog id is cited.

- [ ] Specify each module ribbon and item window ribbon as tables of groups with control ids. Done when: the report shows 100 percent of Outlook `tab` records cited. Cheaper substitute: the Mail Home tab only.
- [ ] Specify the Mail layout: navigation bar, folder pane, message list rows (single and compact), conversation threading, reading pane positions, unread and flagged states. Done when: each element has tokens and sizes. Cheaper substitute: a two-column list and preview.
- [ ] Specify the compose and read windows, including inline replies in the reading pane. Done when: both cite their ids. Cheaper substitute: compose as a modal dialog only.
- [ ] Specify calendar, People and Tasks views and every Outlook dialog. Done when: view and dialog citations reach 100 percent. Cheaper substitute: Month view only.
- [ ] Specify the modernised Outlook surface under `### Modernisation` in its chapter of `design/SPEC.md`: every inventoried tab, group and command keeps its place, drawn with the Word, Excel and PowerPoint shell (title bar with search, Fluent glyphs, rounded controls, Mica, light and dark themes, the Simplified Ribbon option, Backstage, task panes, dialogs and status bar), and a table lists each layout change from the classic app (for example the navigation bar, folder pane, message list density, reading pane and compose window) with the Word, Excel or PowerPoint pattern it follows and the inventory ids it moves. Done when: the table has a row per changed region and `python scripts/inventory-report.py --cited-in design/SPEC.md --app outlook` still reports 100 percent. Cheaper substitute: copying the classic app's dated layout, or redesigning beyond patterns Word, Excel and PowerPoint already use. Owner request 2026-10-22 (`docs/specs/2026-10-23-campaign-scope-design.md`, decision 5).
- [ ] Prove the Ribbon chapter's scaling algorithm on Outlook: measure the group collapse of the Home tab of Outlook's Mail view at 1024 pixels with `scripts/capture-ui.py` and compare it with the algorithm applied by hand. Done when: they match, or the Ribbon chapter's rule is amended in `design/SPEC.md` until both this tab and the Word tabs it was derived from match. Cheaper substitute: assuming a rule derived from Word holds here. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Add Outlook's part to the Backstage chapter of `design/SPEC.md`: its Simplified Ribbon tabs, its Print and Export variants and its Options categories, each with its owner chapter. Done when: `python scripts/inventory-report.py --cited-in design/SPEC.md --app outlook` reports 100 percent of Outlook's Backstage page and Options setting records cited. Cheaper substitute: Word's pages under another name. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Add Outlook's part to the Status bar and Accessibility chapters of `design/SPEC.md`: its status bar items, customise menu and zoom range from `design/inventory/outlook/`, and its F6 cycle order. Done when: the same report shows 100 percent of Outlook's status bar item records cited and the cycle order names every region of this chapter. Cheaper substitute: Word's items and range. Added 2026-11-12 by D03 T01 §30 (decision 44): the shared chapters are written from the shell's and Word's inventories, and each later app adds its own part when its inventory exists.
- [ ] Draw the mail mock-up in `design/mockups/<app-id>.svg` (the app's id in `docs/brand/NAMES.md`) at 1920 by 1080 from the tokens (§1), the glyph set (§2) and this chapter, with the Home tab, the folder pane, the message list, the reading pane and the status bar, and no Microsoft artwork. Done when: `python scripts/check-image-asset.py design/mockups/<app-id>.svg --format svg` exits 0 and the mock-up's region sizes match the Shell chapter within 1 pixel. Cheaper substitute: a traced screenshot of Outlook. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Overlay the mock-up on its Microsoft reference capture in `R:\scratch\mockup-overlay\` and record the region offsets in `design/SPEC.md` under `## Mockup review`, in this app's rows. Done when: every region this chapter's `### Modernisation` table leaves unchanged is within 2 pixels of the capture, and every region it changes matches its row's position and size within 2 pixels. Cheaper substitute: committing the overlay with Microsoft pixels in it, or holding a modernised region to the classic capture. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Record the independent reviewer's sign-off of this app's mock-up in `design/SPEC.md` under `## Sign-off`: date, reviewer and model, verdict against this chapter and its `### Modernisation` table, and the review record path, with a line that the owner audits it later (`docs/specs/2026-10-23-campaign-scope-design.md`, decision 3). Done when: this app's row carries a date, reviewer, verdict and record. Cheaper substitute: the writer signing its own mock-up. **Corrected 2026-11-12:** moved here from §14 by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`), so this app is signed off before its own sections are authored, without waiting for the other five.
- [ ] Commit: `spec: add Outlook surface chapter`

**Test checkpoint:** `python scripts/inventory-report.py --cited-in design/SPEC.md --app outlook` reports 100 percent of `tab`, `view` and `dialog` records cited. **Corrected 2026-11-12:** and `python scripts/check-image-asset.py design/mockups/<app-id>.svg --format svg` exits 0 for this app's mock-up, and `design/SPEC.md` holds this app's row under `## Sign-off`.

## 13. Accessibility Chapter

> **Started:** 2026-12-01T23:55:30Z

Parity includes keyboard and assistive technology: KeyTips, F6 region cycling, shortcuts from D02 T01 §17, screen reader names and roles, focus order, high contrast and text scaling, meeting WCAG 2.2 AA.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Write the Accessibility chapter (`## Accessibility`, with subsections for WCAG 2.2 AA Matrix, Focus Order and `F6` Cycling, KeyTips and Collapsed-Group Access, Accessible Names and UIA/ARIA Roles, Shortcut System and User Remapping, and `High contrast` and Text Scaling) of `design/SPEC.md`, plus `scripts/lib/accessibility_spec.py`, `scripts/check-accessibility-spec.py`, and `scripts/tests/test_accessibility_spec.py`. Done when: every rule, WCAG 2.2 AA criterion, UIA/ARIA role mapping, F6 cycle, shortcut routing/remapping, and 100/150/200 percent scaling + forced-colours round-trip is specified and verified with zero errors.

- [x] Specify the WCAG 2.2 AA compliance matrix inside `## Accessibility` of `design/SPEC.md`, mapping every applicable Level A and AA criterion (`1.1.1`, `1.3.1`, `1.4.1`, `1.4.3`, `1.4.4`, `1.4.10`, `1.4.11`, `1.4.12`, `1.4.13`, `2.1.1`, `2.1.2`, `2.1.4`, `2.4.3`, `2.4.6`, `2.4.7`, `2.4.11`, `2.5.3`, `2.5.8`, `3.2.1`, `3.2.2`, `3.3.1`, `3.3.2`, `4.1.2`, `4.1.3`) to shell/Write behaviour, test procedure, and observable pass condition, validated by `check-accessibility-spec.py` so removing any criterion or pass condition fails. Done when: `test_accessibility_spec.py` includes a negative test proving a removed criterion fails validation. Cheaper substitute: a heading mentioning WCAG 2.2 AA with no per-criterion matrix.
- [x] Specify focus order, `F6` / `Shift+F6` region cycling (`word.shortcut.next-pane`, `word.shortcut.prev-pane`, `word.shortcut.dialog.back-to-the-document-from-a-dialog`), intra-region `Tab`/`Arrow` navigation, dynamic entry/exit of hidden or absent panes and message bars, and focus restoration when a pane, flyout or modal closes (modeling both a normal Write window and one with a message bar and docked pane open in `FocusCycleModel`), plus KeyTips keyboard verification (`Alt`/`F10` entry, `shell.keytips.*`, contextual-tab KeyTips, nested sequences, disabled/invalid target refusal, `Escape` step-back, focus restoration, and invoking a command inside a collapsed ribbon group). Done when: the cycle order is listed for the shell's regions and for Word and exercised in `test_accessibility_spec.py`. Cheaper substitute: a static F6 list or browser default tab order. **Corrected 2026-11-12:** restated by D03 T01 §30 (decision 44 of `docs/specs/2026-10-23-campaign-scope-design.md`) after its completion review: said per app; each later app's chapter (§8 to §12) lists its own regions' order.
- [x] Specify accessible names, UIA `ControlType` and UIA patterns, ARIA roles and states/values, disabled-reason announcement (`aria-disabled` + `aria-describedby`), and explicit decorative treatment (`aria-hidden="true"` / `IsControlElement=False` for `separator` and icons inside labeled buttons) for all 22 `controlType` values in `design/inventory/schema.json`, giving expected accessibility-tree snapshots and live state changes for representative controls (icon-only `dialogLauncher`, dual-action `splitButton`, `toggleButton`, `gallery`, `spinner`, disabled command) in `test_accessibility_spec.py`. Done when: all 22 `controlType` values have complete UIA + ARIA + name-source mappings and verified tree snapshots. Cheaper substitute: labels or roles only.
- [x] Specify the shortcut system (`design/inventory/word/shortcuts.json`, 353 records across 9 scopes, naming `§8` to `§12` as owners for Excel, PowerPoint, Visio, Project and Outlook shortcut inventories): focus/scope precedence (`dialog` > `ime` > `task-pane` > `ribbon` > `table` > `print-preview`/`read-mode`/`outline` > `document` > `shell`), chord cancellation, reserved-binding refusals (`Alt+F4`, `Alt+Space`, `F6`, `Shift+F6`, `Alt+Q`), document-focused `Ctrl+K` -> `word.command.hyperlink` versus `Alt+Q` -> `shell.titlebar.search`, and full keyboard user remapping (`Options -> Customize Ribbon -> Customize...`, inspect, assign/remove, cancel, Reset All, persisted atomically via `D03 T01 §13` and read by `ShortcutRouter`). Done when: `test_accessibility_spec.py` verifies routing, `Ctrl+K`, `Alt+Q`, conflict refusal preserving prior mapping, and restart read-back of remapped and displaced bindings. Cheaper substitute: hardcoded shortcuts per handler or prose-only remapping.
- [x] Specify `High contrast` (Windows forced colours via `$extensions.rizonesoft.highContrastRoles` in `design/tokens/tokens.json`) and DPI/text scaling behaviour at `100`, `150` and `200` percent (`1920`, `1280`, `960` logical px on a `1920 x 1080` display), driving `scripts/lib/ribbon_spec.py::solve_ribbon_layout` directly so ribbon reflow at `150` and `200` percent preserves readable labels, visible `2 px` focus rings, zero clipping, and keyboard access to collapsed/overflowed commands, and verifying forced-colours entry with a saved theme (`focus=Highlight`, `selection=Highlight/HighlightText`, `disabled=GrayText`) followed by exit and reload preserving the saved theme. Done when: `test_accessibility_spec.py` exercises 100/150/200 percent reflow and forced-colours round-trip persistence. Cheaper substitute: clipping at large scales or prose-only high-contrast mention.
- [x] Add `scripts/lib/accessibility_spec.py`, `scripts/check-accessibility-spec.py`, and `scripts/tests/test_accessibility_spec.py` validating the WCAG 2.2 AA matrix, all 22 UIA/ARIA mappings, F6/KeyTips/shortcut/remapping/scaling/forced-colours models, and negative chapter tests. Done when: `python scripts/check-accessibility-spec.py` and `python -m unittest scripts/tests/test_accessibility_spec.py` exit 0.
- [x] Commit: `spec: add accessibility and keyboard chapter`

**Test checkpoint:** `python scripts/check-design-doc.py design/SPEC.md --require Accessibility --require "F6" --require "High contrast"`, `python scripts/check-accessibility-spec.py`, `python -m unittest scripts/tests/test_accessibility_spec.py`, and `python scripts/run-tests.py --tree-checks` all exit 0.

> **Verified:** 2026-12-02 | §13 | a389ce9bd309086e501ecbe998ccb51395fd55de
> **Review:** `docs/reviews/d02-t02-s13.json`

## 14. Mockups and Sign-Off

A static mockup per app, built from the tokens, glyph set and chapters, lets the owner judge "same place, different look" before code exists. Mockups contain no Microsoft artwork. **Groomed 2026-10-23:** the pinned independent reviewer signs off each mockup and the owner audits later (`docs/specs/2026-10-23-campaign-scope-design.md`, decision 3); the `owner-decision` Need is removed. **Corrected 2026-11-12 (D03 T01 §30, decision 44):** this section drew all six mock-ups, overlaid them and recorded the six sign-offs, so no app could be authored before every app's chapter existed. Each app's mock-up, overlay and sign-off moved to its surface chapter section (§7 to §12). What stays here is what only the six together can show, and D03 T01 §13 depends on it.

**Phase:** 5
**Needs:** none
**Surface:** no

**Build order:**

1. Check the six mock-ups and sign-offs against each other. Done when: `design/SPEC.md` holds the comparison and the suite's sign-off row.

- [ ] Confirm the six mock-ups in `design/mockups/` and their six rows under `## Sign-off` in `design/SPEC.md`. Done when: `Get-ChildItem design/mockups/*.svg | ForEach-Object { python scripts/check-image-asset.py $_.FullName --format svg }` exits 0 for six files and each of the six rows carries a date, reviewer, verdict and record. Cheaper substitute: counting the files.
- [ ] Confirm the shared chapters of `design/SPEC.md` (Ribbon, Backstage, Status bar, Accessibility) hold all six apps. Done when: `python scripts/inventory-report.py --cited-in design/SPEC.md --app <app>` reports 100 percent of the Backstage page, Options setting and status bar item records cited for each of the six apps, and the Accessibility chapter lists six cycle orders. Cheaper substitute: trusting that each chapter added its part. Added 2026-11-12 by D03 T01 §30: the shared chapters are finished app by app, and this is where all six are checked.
- [ ] Compare the regions the Shell chapter gives every app (title bar, tab strip, ribbon, status bar and their heights and offsets) across the six mock-ups and record one row per region in `design/SPEC.md` under `## Mockup review`, with each app's position and size read from its SVG. Done when: every shared region is equal across the six within 1 pixel, except where a `### Modernisation` table moves it, and each such exception names its row. Cheaper substitute: six sign-offs with no comparison, which lets the shell drift from app to app.
- [ ] Record the independent reviewer's sign-off of the suite as a seventh row under `## Sign-off` in `design/SPEC.md`: the six mock-ups read side by side as one product. Done when: the row carries a date, reviewer and model, verdict and the review record path. Cheaper substitute: the writer signing its own comparison.
- [ ] Commit: `spec: check the six mock-ups against each other`

**Test checkpoint:** `Get-ChildItem design/mockups/*.svg | ForEach-Object { python scripts/check-image-asset.py $_.FullName --format svg }` exits 0 for six files and `python scripts/check-design-doc.py design/SPEC.md --require Sign-off --require "Mockup review"` exits 0.

## 15. Built-app rendered check harness

Office is currently in planning and design; no built application binary or built-app render command exists yet (`D02 T01 §3` captures Microsoft Office for parity inventory, not Rizonesoft Office). This section builds and verifies the repeatable built-app rendered check command (`scripts/render-surface.ps1`) against the first built Rizonesoft Office app surface so every surface section checks real rendered output.

**Phase:** 5
**Needs:** windows-host
**Surface:** no

**Build order:**

1. Implement `scripts/render-surface.ps1` to render built Rizonesoft Office app surfaces off-screen (light, dark, and high-contrast themes) to `build/renders/` without synthetic input, failing closed on missing binary or zero-byte output. Done when: `pwsh scripts/render-surface.ps1` writes non-empty PNGs under `build/renders/` and exits 0.
2. Add a negative test verifying `scripts/render-surface.ps1` exits non-zero when pointed at a missing binary or failing surface. Done when: the negative check passes.
3. Update `.agents/rules/design-contract.md` and `.claude/rules/design-contract.md` to cite `pwsh scripts/render-surface.ps1`. Done when: both files are byte-equal and under 40 lines.

- [ ] Implement `scripts/render-surface.ps1` to render built Rizonesoft Office app surfaces to PNG under `build/renders/` in light, dark, and high-contrast themes without sending synthetic mouse or keyboard input. Done when: `pwsh scripts/render-surface.ps1` exits 0 and writes non-empty PNG captures of a built Office surface under `build/renders/`. Cheaper substitute: reusing the Microsoft Office parity capture tool (`D02 T01 §3`) or writing only a Markdown specification with no runnable render harness.
- [ ] Make `scripts/render-surface.ps1` fail closed on a missing app binary, render error, or zero-byte PNG output, and terminate any child process tree it launched on exit. Done when: running `pwsh scripts/render-surface.ps1 -Binary <missing>` exits non-zero and leaves no stray process.
- [ ] Update `.agents/rules/design-contract.md` and `.claude/rules/design-contract.md` Rendered check section to cite `pwsh scripts/render-surface.ps1`. Done when: both files are byte-equal and under 40 lines.
- [ ] Commit: `design: built-app rendered check harness (D02 T02 §15)`

**Test checkpoint:** `pwsh scripts/render-surface.ps1` exits 0 and writes non-empty built-app PNGs under `build/renders/`, and exits non-zero when passed a missing binary path.

## 16. Font Metrics Reference Null Guard

> **Started:** 2026-12-01T17:56:35Z

Filed 2026-12-01 from D02 T02 §1's reconciliation review (finding 7, P3). Setting `fontMetricsAt9pt.reference.plusJakartaSans` to JSON `null` in `design/tokens/tokens.json` causes `scripts/lib/design_tokens.py::validate_tokens` to raise `AttributeError` when calling `.get()` on the null reference instead of returning a validation problem string.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Validate `fontMetricsAt9pt`, `fontMetricsAt9pt.reference`, and all three reference entries (`segoeUi`, `selawik`, `plusJakartaSans`) as objects before either the live TrueType comparison or the width-ratio check in `scripts/lib/design_tokens.py::validate_tokens`, reporting each offending key and skipping only calculations that depend on that invalid entry. Done when: `test_design_tokens.py` proves `None` and truthy scalar values across all three keys in both `inventory_root=ROOT` and `inventory_root=None` modes return named diagnostics, and `scripts/check-tokens.py --tokens <fixture>` exits 1 with the named diagnostic and no traceback.

- [x] Validate `fontMetricsAt9pt`, `fontMetricsAt9pt.reference`, and every required reference entry (`segoeUi`, `selawik`, `plusJakartaSans`) with `isinstance(..., dict)` before either consumer in `scripts/lib/design_tokens.py::validate_tokens`, reporting `fontMetricsAt9pt.reference.<key>: must be an object` for each offending key and skipping only calculations that need that invalid entry (while still running remaining checks). Done when: `None` and truthy scalars on all three keys return named diagnostics in both `inventory_root=ROOT` and `inventory_root=None` modes with zero uncaught exceptions. Cheaper substitute: guarding only `plusJakartaSans` inside the live measurement loop or catching `AttributeError`.
- [x] Add regression tests in `scripts/tests/test_design_tokens.py` covering `None` and truthy scalar values for `segoeUi`, `selawik`, and `plusJakartaSans` in both validator modes (`inventory_root=ROOT` and `inventory_root=None`), plus a CLI refusal test invoking `scripts/check-tokens.py --tokens <fixture>` and asserting exit 1, the named diagnostic on stdout, and no `Traceback` on stderr. Done when: `python -m unittest scripts/tests/test_design_tokens.py` passes.
- [x] Commit: `spec: guard null font metrics references in design_tokens.py (D02 T02 §16)`

**Test checkpoint:** `python -m unittest scripts/tests/test_design_tokens.py` exits 0 (including all three keys, truthy scalars, both validator modes, and CLI `--tokens` refusal) and `python scripts/check-tokens.py` exits 0.

> **Verified:** 2026-12-01 | §16 | d99ef9e41fbc266e15222ae29c2d39b2d9a401c7
> **Review:** `docs/reviews/d02-t02-s16.json`

## 17. Standalone Font Reference Numeric Fields

> **Started:** 2026-12-01T18:54:30Z

Filed 2026-12-01 from D02 T02 §16's completion review (P3). Commit `095db89` added finite-positive validation for `avgLowerAdvancePx` across all three `fontMetricsAt9pt.reference` entries in standalone (`inventory_root=None`) mode; the remaining stored numeric fields (`unitsPerEm`, `capHeightPx`, `xHeightPx`, `lineHeightPx`) should also be validated as finite positive numbers in standalone mode.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Validate `unitsPerEm`, `capHeightPx`, `xHeightPx` and `lineHeightPx` as finite positive numbers for `segoeUi`, `selawik` and `plusJakartaSans` in `scripts/lib/design_tokens.py::validate_tokens` regardless of `inventory_root`. Done when: `test_design_tokens.py` proves non-finite or non-positive values on those fields are rejected in both modes.

- [x] Validate `unitsPerEm`, `capHeightPx`, `xHeightPx` and `lineHeightPx` (alongside `avgLowerAdvancePx`) using `_is_number` and strict positivity (`> 0`) on all three `fontMetricsAt9pt.reference` entries in `scripts/lib/design_tokens.py::validate_tokens`, reporting `fontMetricsAt9pt.reference.<font>.<field>: must be a finite number > 0, got ...`. Done when: absent key, `None`, `True`, `"8.4"`, `0`, negative, `NaN`, `inf` or `10**400` in any of those fields returns the finite-positive diagnostic in both `inventory_root=ROOT` and `inventory_root=None` modes, while valid standalone data (including a changed finite positive metric) returns `[]`. Cheaper substitute: validating only when `inventory_root` is set or matching live-font diagnostics by path alone.
- [x] Add regression tests in `scripts/tests/test_design_tokens.py` covering all four numeric fields across all three fonts, every invalid value class above in both modes, valid mutated standalone data, and a CLI refusal test running `scripts/check-tokens.py --tokens` on a copy with `segoeUi.capHeightPx = 0` asserting exit `1` and the field-specific finite-positive diagnostic. Done when: `python -m unittest scripts/tests/test_design_tokens.py` passes.
- [x] Commit: `spec: validate all standalone font reference numeric fields (D02 T02 §17)`

**Test checkpoint:** `python -m unittest scripts/tests/test_design_tokens.py` exits 0 (including CLI `--tokens` refusal on `segoeUi.capHeightPx = 0`) and `python scripts/check-tokens.py` exits 0.

> **Verified:** 2026-12-01 | §17 | d0f112206411b492e237861250c826d4ac3c3c9b
> **Review:** `docs/reviews/d02-t02-s17.json`

## 18. Coauthoring Mode Narrow-Window Fallback

> **Started:** 2026-12-01T19:53:10Z

Filed 2026-12-01 from D02 T02 §6's reconciliation review 4 (P3). In `scripts/lib/statusbar_spec.py`, `DISPLACED_FALLBACKS["word.statusbar.left.coauthoring-mode"]` targets `shell.tabrow.share.share` (the Share dialog to send the document or invite collaborators) rather than a lock/sync destination matching `design/SPEC.md`'s status-bar contract, and narrow-window tests at `800px`/`600px` do not displace `word.statusbar.left.coauthoring-mode`.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Update `DISPLACED_FALLBACKS["word.statusbar.left.coauthoring-mode"]` in `scripts/lib/statusbar_spec.py` to target the inventory-backed cloud-sync control `shell.titlebar.autosave` (`design/inventory/shell/chrome.json`, owned by `D02 T02 §3`'s `AutoSaveModel`), validate every `DISPLACED_FALLBACKS` target against the inventories (rejecting unknown IDs and rejecting `shell.tabrow.share.share` for Coauthoring Mode), share the `AutoSaveModel.evaluate_availability()` availability decision and disabled reason between the status bar button and `Alt+Q` search results (`SearchResultItem.disabled_reason`), and add narrow-window regressions at `220px` in `scripts/tests/test_statusbar_spec.py` covering both a cloud/shared document and a local file. Done when: `python scripts/check-statusbar-spec.py` and `python -m unittest scripts/tests/test_statusbar_spec.py` exit 0.

- [x] Point `DISPLACED_FALLBACKS["word.statusbar.left.coauthoring-mode"]["targetCommand"]` at `shell.titlebar.autosave` (`design/inventory/shell/chrome.json`, `AutoSaveModel` cloud sync), align `design/SPEC.md` line 294 to cite `shell.titlebar.autosave`, and validate in `scripts/lib/statusbar_spec.py::validate_statusbar_spec` that every `DISPLACED_FALLBACKS` `targetCommand` exists in the inventory and that `word.statusbar.left.coauthoring-mode` never targets `shell.tabrow.share.share` or an unknown ID. Done when: `check-statusbar-spec.py` exits 0 and negative unit tests prove an unknown target or `shell.tabrow.share.share` is rejected. Cheaper substitute: leaving the Share invite dialog or an unvalidated ID as the fallback.
- [x] Wire `word.statusbar.left.coauthoring-mode` availability through `AutoSaveModel.evaluate_availability()` (`scripts/lib/shell_layout.py`) for both the status-bar item and `search_displaced_actions` / `build_displaced_search_results` (adding optional `disabled_reason: str = ""` to `SearchResultItem`), so a local file exposes the exact disabled reason and `SearchFlyoutModel.activate_selected()` returns `False` with no executed command. Done when: `test_statusbar_spec.py` updates `expected_destinations["word.statusbar.left.coauthoring-mode"] = "shell.titlebar.autosave"` and exercises `220px` displacement searching `"Coauthoring"` for both a cloud document (activates `["shell.titlebar.autosave"]`) and a local file (disabled with reason, Enter records `[]`). Cheaper substitute: hardcoding `enabled=True` in search results.
- [x] Commit: `spec: fix coauthoring mode narrow-window fallback destination (D02 T02 §18)`

**Test checkpoint:** `python scripts/check-statusbar-spec.py`, `python -m unittest scripts/tests/test_statusbar_spec.py`, `python -m unittest scripts/tests/test_shell_layout.py`, and `python scripts/run-tests.py --tree-checks` all exit 0.

> **Verified:** 2026-12-01 | §18 | ac260a8166c63a0590b1ab3b990bcbff32745c07
> **Review:** `docs/reviews/d02-t02-s18.json`

## 19. Fluent Notice Version Mutation Regression

> **Started:** 2026-12-01T22:38:15Z

Filed 2026-12-01 from D02 T02 §2's completion review (P3 finding). `test_removing_fluent_notice_truncating_mit_or_altering_commit_fails` in `scripts/tests/test_command_glyphs.py` tests removing the Fluent UI System Icons entry, truncating the MIT licence, and altering the commit in catalog and mapping, but does not isolate a mutation that changes only the `- Version:` field (`1.1.347` -> `1.1.999`) inside `THIRD-PARTY-NOTICES.md`. Moreover, `scripts/lib/command_glyphs.py` searches the entire Fluent notice section for `EXPECTED_VERSION`, so the catalog filename `fluent-catalog-1.1.347.json` on the `- What:` line masks a mutated `- Version:` line.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Parse and verify the declared `- Version:` field on the `- Version:` line of `### Fluent UI System Icons` in `scripts/lib/command_glyphs.py` and add an isolated `- Version:` mutation test in `scripts/tests/test_command_glyphs.py` keeping `fluent-catalog-1.1.347.json` unchanged. Done when: the new test fails before the validator fix, passes afterward, and `python -m unittest discover -s scripts/tests -p "test_command_glyphs.py"` exits 0.

- [x] Update `validate_command_glyphs` in `scripts/lib/command_glyphs.py` to parse the `- Version:` line of `### Fluent UI System Icons` in `THIRD-PARTY-NOTICES.md` and compare its declared version value directly against `EXPECTED_VERSION` (and require `EXPECTED_COMMIT` on that line), rather than substring-matching anywhere in the section. Done when: a mutated `- Version: 1.1.999` line fails even while `fluent-catalog-1.1.347.json` remains in `- What:`. Cheaper substitute: whole-section substring matching.
- [x] Add a test case in `scripts/tests/test_command_glyphs.py` that mutates only `- Version: 1.1.347` to `- Version: 1.1.999` (leaving `fluent-catalog-1.1.347.json` unchanged) in a temporary copy of `THIRD-PARTY-NOTICES.md`, calls `validate_command_glyphs(notices_path=...)`, and asserts a diagnostic naming the notice `- Version:` mismatch and `1.1.347`. Done when: `python -m unittest discover -s scripts/tests -p "test_command_glyphs.py"` exits 0. Cheaper substitute: replacing both occurrences of `1.1.347`.
- [x] Commit: `test: check declared Fluent notice Version field and add isolated mutation regression (D02 T02 §19)`

**Test checkpoint:** `python -m unittest discover -s scripts/tests -p "test_command_glyphs.py"` and `python scripts/check-command-glyphs.py` both exit 0.

> **Verified:** 2026-12-02 | §19 | 72196c1edcb1cc426028498ceae4fc07149dcec0
> **Review:** `docs/reviews/d02-t02-s19.json`

## 20. Fluent Notice Single Commit Declaration

> **Started:** 2026-12-01T22:58:00Z

Filed 2026-12-01 from D02 T02 §19's completion review (P3 findings). `validate_command_glyphs` in `scripts/lib/command_glyphs.py` uses `re.search` to extract the commit hash on the `- Version:` line of `### Fluent UI System Icons`, so appending a second conflicting `, commit ` clause with a different backticked hash, a malformed non-hex token, or a duplicate copy of the pinned hash on the same line still passes.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Add the duplicate-commit regressions in `scripts/tests/test_command_glyphs.py` first, run them against the pre-fix validator and record the observed failure in `docs/reviews/02-interface/D02-T02-s20.md`, then update `scripts/lib/command_glyphs.py` (and `--notices` in `scripts/check-command-glyphs.py`) to count all `\bcommit\b` declarations on the `- Version:` line before validating the sole backticked hex hash against `EXPECTED_COMMIT`, and verify both unittest and CLI exit 1 on duplicate input while the committed notice exits 0. Done when: `python -m unittest discover -s scripts/tests -p "test_command_glyphs.py"` and `python scripts/check-command-glyphs.py` both exit 0.

- [x] Add regression tests in `scripts/tests/test_command_glyphs.py` for a `- Version:` line carrying (a) a valid pin plus a different hex hash, (b) a valid pin plus a malformed non-hex token (`, commit \`unknown\``), and (c) the pinned hash repeated twice, plus a CLI test running `scripts/check-command-glyphs.py --notices <temp>` asserting exit `1` and the `- Version:` diagnostic on stderr; run before the validator fix and record the observed failure in `docs/reviews/02-interface/D02-T02-s20.md`. Done when: the new test fails before the fix and passes after it. Cheaper substitute: testing only single-commit mismatches or skipping the CLI check.
- [x] Update `validate_command_glyphs` in `scripts/lib/command_glyphs.py` to count all `\bcommit\b` tokens (case-insensitive) on the `- Version:` line and emit a field-specific diagnostic whenever the count is not `1`, before matching the sole backticked hex hash against `EXPECTED_COMMIT`; add optional `--notices PATH` to `scripts/check-command-glyphs.py` so the CLI can validate an isolated notice copy. Done when: all three duplicate-commit mutations return a `- Version:` diagnostic and exit `1` from the CLI while the committed notice exits `0`. Cheaper substitute: keeping `re.search` on the first commit match or counting only distinct hex hashes.
- [x] Commit: `fix: require single commit declaration on Fluent notice Version line (D02 T02 §20)`

**Test checkpoint:** `python -m unittest discover -s scripts/tests -p "test_command_glyphs.py"` and `python scripts/check-command-glyphs.py` both exit 0.

> **Verified:** 2026-12-02 | §20 | 10dbebda47bfb654356f88e096a463ba9f1db4af
> **Review:** `docs/reviews/d02-t02-s20.json`

## 21. Mixed-Case Duplicate Commit Fixture

> **Started:** 2026-12-02T00:45:15Z

Filed 2026-12-01 from D02 T02 §20's completion review (P3 finding). All three duplicate-commit fixtures in `test_multiple_commit_declarations_on_version_line_fail` (`scripts/tests/test_command_glyphs.py`) spell the second `commit` token in lowercase, so removing `re.IGNORECASE` from the `commit` count in `scripts/lib/command_glyphs.py` would still pass those tests.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Use uppercase `COMMIT` in the `malformed-token` fixture in `scripts/tests/test_command_glyphs.py` so both `validate_command_glyphs` and `scripts/check-command-glyphs.py --notices` verify case-insensitive counting. Done when: removing `re.IGNORECASE` from the `commit` count in `scripts/lib/command_glyphs.py` fails the `malformed-token` case, and restoring it makes `python -m unittest discover -s scripts/tests -p "test_command_glyphs.py"` exit 0.

- [x] Change the `malformed-token` fixture in `test_multiple_commit_declarations_on_version_line_fail` (`scripts/tests/test_command_glyphs.py`) to use uppercase `COMMIT` (`, COMMIT \`unknown\``) so both the validator and CLI `--notices` prove `re.IGNORECASE` is active. Done when: removing `re.IGNORECASE` makes the `malformed-token` case fail and keeping it makes `python -m unittest discover -s scripts/tests -p "test_command_glyphs.py"` exit 0. Cheaper substitute: keeping all three duplicate fixtures lowercase.
- [x] Commit: `test: cover case-insensitive duplicate commit detection in Fluent notice (D02 T02 §21)`

**Test checkpoint:** Mutation proof confirms removing `re.IGNORECASE` from `scripts/lib/command_glyphs.py` fails `malformed-token`, and with `re.IGNORECASE` restored both `python -m unittest discover -s scripts/tests -p "test_command_glyphs.py"` and `python scripts/check-command-glyphs.py` exit 0.

> **Verified:** 2026-12-02 | §21 | 3981751e2f10badbde1712e52210cd9b0a51bc56
> **Review:** `docs/reviews/d02-t02-s21.json`

## 22. Ribbon Spec Duplicate Group Check

> **Started:** 2026-12-02T00:58:10Z

Filed 2026-12-01 from D02 T02 §4's Reconciliation 1 review (P3 finding). `_parse_visible_controls` in `scripts/lib/ribbon_spec.py` silently overwrites duplicate `(tab, group, width)` keys and duplicate `(tab, width)` capture lines when parsing the visible-controls block in `design/SPEC.md`, so a duplicated group entry can hide a contradictory control list if the later entry matches the capture.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Detect and report duplicate `(tab, width)` capture rows and duplicate `(tab, group, width)` segments in `_parse_visible_controls` / `validate_ribbon_spec` (`scripts/lib/ribbon_spec.py`) and add negative regressions in `scripts/tests/test_ribbon_spec.py`. Done when: `python scripts/check-ribbon-spec.py` and `python -m unittest scripts/tests/test_ribbon_spec.py` exit 0.

- [x] Update `_parse_visible_controls` and `validate_ribbon_spec` in `scripts/lib/ribbon_spec.py` to emit distinct diagnostics whenever a `(tab, width)` row or `(tab, group, width)` segment appears more than once in `## Ribbon`. Done when: duplicating a group segment (even with a valid second copy) fails with a duplicate-group diagnostic naming `Home/Clipboard@1920`, and splitting a capture row into two `(Home, 1920)` rows with disjoint groups fails with a duplicate-row diagnostic naming `Home@1920`. Cheaper substitute: keeping dict overwrite on duplicate keys.
- [x] Add independent negative tests in `scripts/tests/test_ribbon_spec.py` for both a duplicated valid `Clipboard` segment within one row (asserting duplicate-group diagnostic) and two `(Home, 1920)` rows with disjoint groups (asserting duplicate-row diagnostic without duplicate-group diagnostic). Done when: `python -m unittest scripts/tests/test_ribbon_spec.py` exits 0. Cheaper substitute: repeating the whole row so duplicate-group masks duplicate-row.
- [x] Commit: `fix: reject duplicate visible-control groups and rows in ribbon spec (D02 T02 §22)`

**Test checkpoint:** `python scripts/check-ribbon-spec.py` and `python -m unittest scripts/tests/test_ribbon_spec.py` both exit 0.

> **Verified:** 2026-12-02 | §22 | e8526e29c62d159b8d10188c86576f2f63e4f013
> **Review:** `docs/reviews/d02-t02-s22.json`

## 23. Unicode Breakable Space Wrapping

> **Started:** 2026-12-02T01:15:50Z

Filed 2026-12-02 from D02 T02 §13's Reconciliation 5 review (P3 finding 10). `_fits_text_box_2d` in `scripts/lib/accessibility_spec.py` splits words on ASCII `[ \t]+`, which preserves non-breaking spaces (`\u00A0`, `\u202F`, `\u2007`) but removes valid Unicode line-break opportunities such as `U+2003` EM SPACE, causing localized captions like `Paste\u2003Paste` to report false clipping on `word.home.clipboard.paste` at 200% scaling.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Handle mandatory Unicode line breaks (`\n`, `\r`, `\v`, `\f`, `\u0085`, `\u2028`, `\u2029`) before soft wrapping, split breakable Unicode spaces (all other `str.isspace()` except non-breaking spaces `\u00A0`, `\u2007`, `\u202F`) while preserving and measuring actual separator widths on same-line joins in `_fits_text_box_2d` (`scripts/lib/accessibility_spec.py`), and add regressions in `scripts/tests/test_accessibility_spec.py`. Done when: `python scripts/check-accessibility-spec.py` and `python -m unittest scripts/tests/test_accessibility_spec.py` exit 0.

- [x] Update `_fits_text_box_2d` in `scripts/lib/accessibility_spec.py` to handle mandatory Unicode breaks before soft wrapping (rejecting them in `allow_wrap=False`), split on Unicode breakable spaces while preserving non-breaking spaces (`\u00A0`, `\u2007`, `\u202F`) inside runs, and measure the actual separator width when words remain on one line. Done when: `Paste\u2003Paste` and `Paste\u2009Paste` wrap and fit on 2 lines inside `word.home.clipboard.paste` at 200% scaling while `\u00A0`, `\u2007`, and `\u202F` clip, and same-line EM SPACE width and mandatory `\u2028`/`\u2029` breaks are enforced. Cheaper substitute: ASCII-only splitting or charging ASCII space width.
- [x] Add regressions in `scripts/tests/test_accessibility_spec.py` parameterized over all three non-breaking spaces (`\u00A0`, `\u2007`, `\u202F`), breakable spaces (`\u2003`, `\u2009`), 1-line vs 2-line EM SPACE separator width and 42 px narrow-box height checks, and mandatory `\u2028`/`\u2029` break checks on both wrap and no-wrap paths. Done when: `python -m unittest scripts/tests/test_accessibility_spec.py` exits 0. Cheaper substitute: testing only `\u00A0` and `\u2003`.
- [x] Commit: `fix: preserve Unicode breakable spaces in 2D label wrapping (D02 T02 §23)`

**Test checkpoint:** `python scripts/check-accessibility-spec.py` and `python -m unittest scripts/tests/test_accessibility_spec.py` both exit 0.

> **Verified:** 2026-12-02 | §23 | f1d283a5e3a0ddf4da76e01bbd094a1b63b13b78
> **Review:** `docs/reviews/d02-t02-s23.json`

## 24. Guard Against Premature Commit Checkbox Tick

> **Started:** 2026-12-02T03:09:00Z

Filed 2026-12-02 from D02 T02 §22's completion review (`docs/reviews/02-interface/D02-T02-s22.md`, gap 1, P3). Although D00 T03 §57 specifies that completion reviews leave the `Commit:` checkbox open until stamping, `scripts/review-dispatch.py --kind completion` does not refuse when an unstamped section already has `- [x] Commit:` ticked, allowing a premature tick to reach completion review.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Add a check in `scripts/review-dispatch.py` (when `--kind completion` is called for an unstamped section) refusing a candidate whose section already has `- [x] Commit:` ticked before stamping, with a unit test in `scripts/tests/test_review_dispatch.py`. Done when: `python -m unittest discover -s scripts/tests -p "test_review_dispatch.py"` exits 0.

- [x] Detect column-0 `- [x] Commit:` on an unstamped target section at the `--candidate` commit (reading the TODO file from `--candidate`, ignoring working-tree edits, sibling sections, and inline prose) when `scripts/review-dispatch.py --kind completion` runs, and refuse before dispatch with exit 2 and a clear message naming the section and D00 T03 §57. Done when: CLI dispatch tests in `scripts/tests/test_review_dispatch.py` prove (a) a ticked unstamped `--candidate` with an unticked working tree exits 2 with zero reviewer calls and an unchanged findings file, (b) an unticked `--candidate` (with inline `` `- [x] Commit:` `` prose and a ticked sibling section) with a ticked working tree dispatches once, (c) a stamped ticked `--candidate` clears the guard, and (d) `--kind round` on an unstamped ticked `--candidate` clears the guard. Cheaper substitute: relying on manual reviewer catch or reading the working tree. **Corrected 2026-12-02 (plan review, P2/P3):** pinned check to `--candidate` commit and target section only, added bidirectional working-tree disagreement, sibling/inline-prose, stamped, non-completion, and full CLI dispatch assertions.
- [ ] Commit: `review: refuse premature Commit checkbox tick before completion review (D02 T02 §24)`

**Test checkpoint:** `python -m unittest discover -s scripts/tests -p "test_review_dispatch.py"` exits 0 and `python scripts/todo-graph.py validate` prints `valid:`.

## 25. All Seven Mandatory Break Regressions

> **Started:** 2026-12-02T02:50:00Z

Filed 2026-12-02 from D02 T02 §23's completion review (`docs/reviews/02-interface/D02-T02-s23.md`, gap 1, P3). The mandatory-break regression in `scripts/tests/test_accessibility_spec.py` tests `\u2028` and `\u2029` only, so removing `\u0085` (or `\v`, `\f`, `\r`, `\n`) from `MANDATORY_LINE_BREAKS` in `scripts/lib/accessibility_spec.py` would still pass those assertions.

**Phase:** 2
**Needs:** none
**Surface:** no

**Build order:**

1. Parameterize the mandatory-break assertions in `scripts/tests/test_accessibility_spec.py` across all seven characters in `MANDATORY_LINE_BREAKS` (`\n`, `\r`, `\v`, `\f`, `\u0085`, `\u2028`, `\u2029`) plus `\r\n` (single break). Done when: `python -m unittest scripts/tests/test_accessibility_spec.py` exits 0.

- [x] Extend the mandatory-break loop in `scripts/tests/test_accessibility_spec.py` to test the fixed 8-element literal tuple `("\n", "\r", "\r\n", "\v", "\f", "\u0085", "\u2028", "\u2029")` (independent of `MANDATORY_LINE_BREAKS`) against the 1-line wrap failure, 2-line wrap fit, and no-wrap refusal assertions. Done when: removing any of the seven characters from `MANDATORY_LINE_BREAKS` fails its case, disabling CRLF normalization fails the `\r\n` 2-line fit assertion, and the unmutated code passes `python -m unittest scripts/tests/test_accessibility_spec.py`. Cheaper substitute: testing only `\u2028` and `\u2029` or iterating `MANDATORY_LINE_BREAKS` dynamically. **Corrected 2026-12-02 (plan review, P3):** hardened to a fixed 8-case tuple independent of `MANDATORY_LINE_BREAKS` with per-character and CRLF mutation proof.
- [x] Commit: `test: cover all seven mandatory line breaks in accessibility spec (D02 T02 §25)`

**Test checkpoint:** `python scripts/check-accessibility-spec.py` and `python -m unittest scripts/tests/test_accessibility_spec.py` both exit 0.

> **Verified:** 2026-12-02 | §25 | b5e665e608e005fcf23b9b748449e84399fc77d7
> **Review:** `docs/reviews/d02-t02-s25.json`

## Verification

- `python scripts/check-design-doc.py design/SPEC.md` passes with every chapter heading named in this file.
- `python scripts/inventory-report.py --cited-in design/SPEC.md` reports 100 percent of `tab`, `contextualTab`, `view`, `pane` and `dialog` records cited.
- `design/SPEC.md` carries six dated sign-off rows.
- `python scripts/todo-graph.py validate` and `python scripts/todo-graph.py plan --check` pass.
