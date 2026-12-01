# Command Glyph Library Decision

Authoritative specification for Rizonesoft Office command glyphs (`D02 T02 §2`), covering the pinned glyph library, regular-versus-filled and foreground colour rules across all interactive states (consumed by `D02 T02 §4` Ribbon Component Chapter), and the machine-verified command mapping across all currently captured inventories.

## Decision

- **Decision date:** 2026-10-20 (owner decision recorded in `todo/02-interface/TODO-02-interface-spec.md` §2 and `docs/brand/icon-language.md` Distinctness rule 3).
- **Library:** Fluent UI System Icons (`@fluentui/svg-icons`), published by Microsoft on GitHub under the MIT licence, compatible with Rizonesoft Office's GPL-3.0-or-later licence.
- **Pinned release:** version `1.1.347` (`@fluentui/svg-icons`), commit `a3de63245b4fa49c30e20d9838593a105affe774` (2026-11-22). The full upstream regular and filled size catalog is pinned in `design/icons/fluent-catalog-1.1.347.json` (2,985 icon families), and the full verbatim MIT licence text with upstream copyright `Copyright (c) 2020 Microsoft Corporation` is recorded in `THIRD-PARTY-NOTICES.md` under `## Icons` / `### Fluent UI System Icons`.
- **Scope boundary:** Fluent UI System Icons are used exclusively for UI command glyphs (ribbon, Quick Access Toolbar, shell chrome, Backstage actions, task panes, context menus, and command-tile gallery items such as `word.home.clipboard.paste.keep-text-only`). App icons, file-type icons, and suite lockups remain original Rizonesoft artwork governed by `docs/brand/icon-language.md`.
- **Multi-app rollout:** This decision pins the suite-wide glyph library and maps 100 percent of currently captured shell and Word inventory `control` and `menuItem` records (`10,277` records across 9 files in `design/icons/command-glyphs.json`). Excel, PowerPoint, Visio, Project, and Outlook inventories arrive in Phase 5 (`D02 T01 §7` to `§16`) and extend `design/icons/command-glyphs.json` in their interface chapters (`D02 T02 §8` to `§12`) using this same pinned catalog and checker.
- **Gap-glyph drawing rule:** Original glyphs are drawn only for entries marked `gap` in `design/icons/command-glyphs.json`, each carrying a stable `office_glyph_<slug>` identifier and a named delivery section (`D02 T02 §4` for shared shell/ribbon chrome, `D02 T02 §7` for Word-specific commands). Every original glyph must match Fluent UI System Icons geometry: integer pixel grids at `16`, `20`, `24`, or `32` px (`viewBox="0 0 N N"`), `2` px optical padding (`1` px at `16` px), uniform stroke widths (`1.0` px at `16` px, `1.5` px at `20` and `24` px, `2.0` px at `32` px), rounded linecaps and joins (`stroke-linecap="round"`, `stroke-linejoin="round"`), both `regular` and `filled` SVG variants authored as monochrome `currentColor` paths with no embedded `<text>` or brand marks, and full compliance with `docs/brand/icon-language.md` distinctness rules.

## Regular versus filled and colour treatment

This section owns the command glyph state-variant and foreground colour rules for all six interactive states (`rest`, `hover`, `pressed`, `checked`, `disabled`, `focus`), which `D02 T02 §4` (Ribbon Component Chapter) consumes directly. Every mapped Fluent glyph in `design/icons/command-glyphs.json` is verified against `design/icons/fluent-catalog-1.1.347.json` to ship both `regular` and `filled` variants at its assigned optical size.

### Interactive state rules

| State | Variant | Foreground token (`design/tokens/tokens.json`) | Forced colours |
| --- | --- | --- | --- |
| `rest` | `regular` | `color.theme.<theme>.text.primary` (secondary chrome: `text.secondary`) | `ButtonText` |
| `hover` | `regular` | `color.theme.<theme>.text.primary` (on accent fill: `text.onAccentFill`) | `HighlightText` |
| `pressed` | `filled` | `color.theme.<theme>.text.primary` (on accent fill: `text.onAccentFill`) | `HighlightText` |
| `checked` | `filled` | `color.palette.accent.<app>` (on selection fill: `text.onSelection`) | `HighlightText` |
| `disabled` | `regular` | `color.theme.<theme>.text.disabled` | `GrayText` |
| `focus` | `regular` (`filled` if checked) | Preserves state foreground; ring uses `border.focus` | `Highlight` ring |

- **Regular versus filled rule:** Unchecked resting, hovered, and disabled commands always render the `regular` outline variant so the ribbon stays visually calm and scannable. Toggled-on (`checked`) controls (such as Bold, Italic, Underline, Align Left, Format Painter, Track Changes) and active `pressed` interactions switch to the `filled` variant so active state is unmistakable by shape as well as colour (never relying on colour alone, WCAG 1.4.1). Focused controls keep the variant of their underlying checked or unchecked state and add the `color.theme.<theme>.border.focus` focus indicator.
- **Colour treatment rule:** Command glyphs are monochrome vectors painted with `currentColor` from the semantic foreground tokens in `design/tokens/tokens.json` (`white`, `colorful`, `dark-gray`, and `black` themes). Semantic warning, error, or info status badges use `color.palette.status.warningFgLight`/`Dark`, `errorFgLight`/`Dark`, and `infoFgLight`/`Dark`. Under Windows High Contrast (`forced-colors: active`), glyphs inherit `ButtonText` at rest, `HighlightText` on hovered/pressed/selected surfaces, and `GrayText` when disabled, with `Highlight` focus rings.
- **Optical size rule:** Large ribbon buttons and Backstage primary tiles use `24` px or `32` px (`preferred: 24, 32`); medium controls use `20` px; small ribbon buttons, dialog launchers, Quick Access Toolbar buttons, mini-toolbar controls, and context-menu items use `16` px or `20` px (`preferred: 16, 20`), always selecting a size present in both `regular` and `filled` arrays of `design/icons/fluent-catalog-1.1.347.json`.

## Inventory coverage and gap list

The machine-readable mapping in `design/icons/command-glyphs.json` assigns exactly one disposition (`fluent`, `gap`, or `no-glyph`) to every `control` and `menuItem` record across all nine currently captured inventory files (`10277` records in total). Of `2181` glyph-bearing command records, `2042` map directly to verified Fluent UI System Icons `1.1.347` glyphs (`93.63%` coverage) and `139` records (`62` unique original glyphs) are tracked in the gap list below. The remaining `8096` records carry a closed `no-glyph` reason (`swatch-or-preview`: `7038`, `text-only`: `796`, `input-field`: `194`, `separator`: `54`, `replaced-by-product`: `14`).

### Per-file disposition summary

| Inventory file | Total | Fluent | Gap | No-glyph |
| --- | ---: | ---: | ---: | ---: |
| `shell/chrome.json` | 218 | 148 | 12 | 58 |
| `word/backstage-states.json` | 766 | 355 | 46 | 365 |
| `word/backstage.json` | 224 | 92 | 12 | 120 |
| `word/dialogs.json` | 6 | 0 | 0 | 6 |
| `word/menus.json` | 341 | 257 | 0 | 84 |
| `word/options.json` | 121 | 2 | 0 | 119 |
| `word/panes.json` | 58 | 39 | 3 | 16 |
| `word/ribbon.json` | 8515 | 1149 | 66 | 7300 |
| `word/statusbar.json` | 28 | 0 | 0 | 28 |

### Gap list (original glyphs to draw)

| Original glyph ID | Size | Owner | Count | Representative label |
| --- | ---: | --- | ---: | --- |
| `office_glyph_accent` | 24 | `D02 T02 §7` | 1 | Accent |
| `office_glyph_bracket` | 24 | `D02 T02 §7` | 1 | Bracket |
| `office_glyph_change_provider` | 24 | `D02 T02 §7` | 1 | Change Provider |
| `office_glyph_collation` | 24 | `D02 T02 §7` | 3 | Collation |
| `office_glyph_combo_box_content_control` | 16 | `D02 T02 §7` | 1 | Combo Box Content Control |
| `office_glyph_conciseness` | 16 | `D02 T02 §7` | 1 | Conciseness |
| `office_glyph_cross_reference` | 24 | `D02 T02 §7` | 2 | Cross-reference... |
| `office_glyph_date_picker_content_control` | 16 | `D02 T02 §7` | 1 | Date Picker Content Control |
| `office_glyph_drop_cap` | 24 | `D02 T02 §7` | 1 | Drop Cap |
| `office_glyph_fraction` | 24 | `D02 T02 §7` | 1 | Fraction |
| `office_glyph_function` | 24 | `D02 T02 §7` | 1 | Function |
| `office_glyph_insert_endnote` | 16 | `D02 T02 §7` | 1 | Insert Endnote |
| `office_glyph_integral` | 24 | `D02 T02 §7` | 1 | Integral |
| `office_glyph_large_operator` | 24 | `D02 T02 §7` | 1 | Large Operator |
| `office_glyph_legacy_tools` | 16 | `D02 T02 §7` | 1 | Legacy Tools |
| `office_glyph_less` | 16 | `D02 T02 §7` | 20 | Less |
| `office_glyph_limit_and_log` | 24 | `D02 T02 §7` | 1 | Limit and Log |
| `office_glyph_line` | 16 | `D02 T02 §7` | 1 | Line |
| `office_glyph_location` | 16 | `D02 T02 §7` | 13 | Location |
| `office_glyph_mail_merge` | 24 | `D02 T02 §7` | 1 | Start Mail Merge |
| `office_glyph_mail_merge_address` | 24 | `D02 T02 §7` | 1 | Address Block... |
| `office_glyph_mail_merge_finish` | 24 | `D02 T02 §7` | 1 | Finish & Merge |
| `office_glyph_mail_merge_greeting` | 24 | `D02 T02 §7` | 1 | Greeting Line... |
| `office_glyph_mark_areas_to_keep` | 24 | `D02 T02 §7` | 1 | Mark Areas to Keep |
| `office_glyph_match_fields` | 16 | `D02 T02 §7` | 1 | Match Fields... |
| `office_glyph_matrix` | 24 | `D02 T02 §7` | 1 | Matrix |
| `office_glyph_move_after` | 16 | `D02 T02 §7` | 1 | Move After |
| `office_glyph_move_before` | 16 | `D02 T02 §7` | 1 | Move Before |
| `office_glyph_object` | 16 | `D02 T02 §7` | 1 | Object... |
| `office_glyph_operator` | 24 | `D02 T02 §7` | 1 | Operator |
| `office_glyph_orientation` | 24 | `D02 T02 §7` | 1 | Orientation |
| `office_glyph_pause_recording` | 16 | `D02 T02 §7` | 1 | Pause Recording |
| `office_glyph_picture_to_smartart` | 16 | `D02 T02 §7` | 1 | Picture Layout |
| `office_glyph_present_in_teams` | 16 | `D02 T02 §4` | 1 | Present in Teams |
| `office_glyph_radical` | 24 | `D02 T02 §7` | 1 | Radical |
| `office_glyph_read_mode` | 24 | `D02 T02 §7` | 1 | Read Mode |
| `office_glyph_recent` | 24 | `D02 T02 §7` | 10 | Recent |
| `office_glyph_results` | 16 | `D02 T02 §7` | 1 | Results |
| `office_glyph_rules` | 16 | `D02 T02 §7` | 1 | Rules |
| `office_glyph_screenshot` | 24 | `D02 T02 §7` | 1 | Screenshot |
| `office_glyph_script` | 24 | `D02 T02 §7` | 1 | Script |
| `office_glyph_select` | 16 | `D02 T02 §7` | 1 | Select |
| `office_glyph_select_data` | 24 | `D02 T02 §7` | 1 | Select Data... |
| `office_glyph_select_recipients` | 24 | `D02 T02 §7` | 1 | Select Recipients |
| `office_glyph_sensitivity` | 16 | `D02 T02 §7` | 8 | Sensitivity |
| `office_glyph_service_agreement` | 16 | `D02 T02 §7` | 7 | Service Agreement |
| `office_glyph_side_to_side` | 24 | `D02 T02 §7` | 1 | Side to Side |
| `office_glyph_smartart` | 24 | `D02 T02 §7` | 1 | SmartArt... |
| `office_glyph_start_from_beginning` | 16 | `D02 T02 §4` | 1 | Start From Beginning |
| `office_glyph_syllables` | 24 | `D02 T02 §7` | 1 | Syllables |
| `office_glyph_system` | 16 | `D02 T02 §4` | 5 | System |
| `office_glyph_table_of_authorities` | 16 | `D02 T02 §7` | 1 | Insert Table of Authorities... |
| `office_glyph_tell_me_what_you_want_to_do` | 16 | `D02 T02 §4` | 1 | Tell me what you want to do |
| `office_glyph_template_dotx` | 24 | `D02 T02 §7` | 2 | Template (*.dotx) |
| `office_glyph_this_pc` | 24 | `D02 T02 §7` | 8 | This PC |
| `office_glyph_touch_mouse_mode` | 16 | `D02 T02 §4` | 4 | Touch/Mouse Mode |
| `office_glyph_update_authorities` | 16 | `D02 T02 §7` | 1 | Update Table |
| `office_glyph_verify_names` | 16 | `D02 T02 §7` | 7 | Verify Names |
| `office_glyph_vertical` | 24 | `D02 T02 §7` | 1 | Vertical |
| `office_glyph_visual_basic` | 24 | `D02 T02 §7` | 1 | Visual Basic |
| `office_glyph_watermark` | 24 | `D02 T02 §7` | 1 | Watermark |
| `office_glyph_wordart` | 24 | `D02 T02 §7` | 1 | WordArt |
