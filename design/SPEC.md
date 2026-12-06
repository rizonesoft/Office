# Rizonesoft Office Interface Specification

This document is the governing interface specification for Rizonesoft Office (Write, Grid, Stage, Flow, Plan and Mail). Every region, control, theme and visual measurement cites the parity inventory under `design/inventory/` (`fhd-100` reference capture profile) and resolves its colours, typography, spacing, sizes, radii, elevation and motion from `design/tokens/tokens.json`.

## Tokens

`design/tokens/tokens.json` is the single W3C Design Tokens Community Group (DTCG 2025.10) source of truth for every visual value across the suite. Every leaf carries `$type`, `$value` (using DTCG 2025.10 structured objects for `color`, `dimension`, `duration`, `shadow` and `typography`) and `$description`, aliases use `{group.token}` references resolved by `scripts/lib/design_tokens.py`, and `python scripts/check-tokens.py` validates every group, contrast ratio, canonical app accent, font fit criterion and inventory-bound control size.

### Theme choices and preference resolution

The suite implements all five theme choices captured under `word.options.general.personalize-your-copy-of-microsoft-office.office-theme` in `design/inventory/word/options.json`, plus Windows high-contrast (forced-colours) mode.

| Option label | Inventory suffix | Mode | Rendered theme |
| --- | --- | --- | --- |
| Dark Gray | `office-theme.dark-gray` | Fixed | `dark-gray` |
| Black | `office-theme.black` | Fixed | `black` |
| White | `office-theme.white` | Fixed | `white` |
| Use system setting | `office-theme.use-system-setting` | Dynamic | `colorful` (light OS) or `black` (dark OS) |
| Colorful | `office-theme.colorful` | Fixed | `colorful` |

Preference resolution follows four binding rules (implemented in `scripts/lib/design_tokens.py::resolve_theme_preference`):

- **Default:** Fresh installations default to `use-system-setting`.
- **Live OS updates:** When the saved preference is `use-system-setting`, a Windows light/dark theme change switches the active rendered theme immediately between `colorful` (light OS) and `black` (dark OS) without restarting the app.
- **Forced-colours precedence:** When Windows High Contrast (forced colours) is enabled, the active rendered theme switches immediately to `high-contrast` regardless of the saved preference (`white`, `colorful`, `dark-gray`, `black` or `use-system-setting`), and never mutates or overwrites the saved preference on disk.
- **Restoration and reload:** When Windows High Contrast ends, the app restores the rendered theme computed from the unchanged saved preference; restarting the app reloads the persisted preference and applies the same rules.
- **Downstream wiring:** D02 T02 §5 specifies the Backstage Options theme selector control, and D03 T01 §13 owns the platform settings store and OS theme listener that read and persist this preference.

### Neutral and surface colour tokens

Every rendered theme defines six required opaque surfaces (`canvas`, `base`, `ribbon`, `titlebar`, `elevated`, `subtle`) plus `selection`, six opaque text roles (`primary`, `secondary`, `disabled`, `onAccentFill`, `onSelection`, `link`) and four border roles (`subtle`, `default`, `strong`, `focus`). All values are original Rizonesoft neutrals (none sampled from Microsoft screenshots) and exceed WCAG 2.2 AA 4.5:1 for both primary and secondary body text on every surface.

| Theme | Surface | Hex | Primary text | Ratio | Secondary text | Ratio |
| --- | --- | --- | --- | --- | --- | --- |
| `white` | `canvas` | `#ffffff` | `#1a202c` | 16.32:1 | `#4a5568` | 7.53:1 |
| `white` | `base` | `#fafafa` | `#1a202c` | 15.63:1 | `#4a5568` | 7.21:1 |
| `white` | `ribbon` | `#f6f7f9` | `#1a202c` | 15.22:1 | `#4a5568` | 7.02:1 |
| `white` | `titlebar` | `#ffffff` | `#1a202c` | 16.32:1 | `#4a5568` | 7.53:1 |
| `white` | `elevated` | `#ffffff` | `#1a202c` | 16.32:1 | `#4a5568` | 7.53:1 |
| `white` | `subtle` | `#eef1f5` | `#1a202c` | 14.40:1 | `#4a5568` | 6.64:1 |
| `colorful` | `canvas` | `#ffffff` | `#1a202c` | 16.32:1 | `#455063` | 8.14:1 |
| `colorful` | `base` | `#f5f7fa` | `#1a202c` | 15.20:1 | `#455063` | 7.58:1 |
| `colorful` | `ribbon` | `#eef2f6` | `#1a202c` | 14.51:1 | `#455063` | 7.23:1 |
| `colorful` | `titlebar` | `#ffffff` | `#1a202c` | 16.32:1 | `#455063` | 8.14:1 |
| `colorful` | `elevated` | `#ffffff` | `#1a202c` | 16.32:1 | `#455063` | 8.14:1 |
| `colorful` | `subtle` | `#e5ebf2` | `#1a202c` | 13.60:1 | `#455063` | 6.78:1 |
| `dark-gray` | `canvas` | `#262930` | `#f5f7fa` | 13.57:1 | `#cdd5e0` | 9.84:1 |
| `dark-gray` | `base` | `#2e323b` | `#f5f7fa` | 11.96:1 | `#cdd5e0` | 8.68:1 |
| `dark-gray` | `ribbon` | `#353a45` | `#f5f7fa` | 10.62:1 | `#cdd5e0` | 7.70:1 |
| `dark-gray` | `titlebar` | `#22252b` | `#f5f7fa` | 14.31:1 | `#cdd5e0` | 10.38:1 |
| `dark-gray` | `elevated` | `#3d4350` | `#f5f7fa` | 9.24:1 | `#cdd5e0` | 6.70:1 |
| `dark-gray` | `subtle` | `#454c5a` | `#f5f7fa` | 8.04:1 | `#cdd5e0` | 5.83:1 |
| `black` | `canvas` | `#0e1014` | `#f5f7fa` | 17.74:1 | `#bcc5d4` | 10.95:1 |
| `black` | `base` | `#15181e` | `#f5f7fa` | 16.56:1 | `#bcc5d4` | 10.22:1 |
| `black` | `ribbon` | `#1c2028` | `#f5f7fa` | 15.21:1 | `#bcc5d4` | 9.39:1 |
| `black` | `titlebar` | `#12151a` | `#f5f7fa` | 17.05:1 | `#bcc5d4` | 10.52:1 |
| `black` | `elevated` | `#232832` | `#f5f7fa` | 13.77:1 | `#bcc5d4` | 8.50:1 |
| `black` | `subtle` | `#2b313d` | `#f5f7fa` | 12.16:1 | `#bcc5d4` | 7.50:1 |

### Per-app accents and filled accent surfaces

Each of the six apps takes its graphical `accent` token (`color.palette.accent.<app>`) byte for byte from `assets/icons/palette.json` (`docs/brand/icon-language.md`), used for non-text graphical indicators (active tab underlines, focus accents, badges and title bar chrome accents) where every accent reaches at least 3.03:1 on `white`/`colorful` (`#ffffff`), `dark-gray` (`#22252b`) and `black` (`#12151a`) title bars. Because four graphical accents are below 4.5:1 against white text, filled primary buttons and `colorful` app-tinted title bars use each app's darker canonical gradient end (`color.palette.accentFill.<app>`, matching `assets/icons/palette.json` `dark` byte for byte) paired with `text.onAccentFill` (`#ffffff`), reaching 4.51:1 to 7.51:1 across all six apps.

| App | Accent | On `#ffffff` | On `#22252b` | On `#12151a` | Accent fill | `#ffffff` ratio |
| --- | --- | --- | --- | --- | --- | --- |
| Write | `#366edc` | 4.75:1 | 3.23:1 | 3.85:1 | `#1e4fc2` | 7.11:1 |
| Grid | `#229e60` | 3.43:1 | 4.48:1 | 5.34:1 | `#0f7a45` | 5.40:1 |
| Stage | `#ea6634` | 3.26:1 | 4.72:1 | 5.62:1 | `#d4421b` | 4.57:1 |
| Flow | `#7b58e0` | 4.87:1 | 3.15:1 | 3.76:1 | `#5b35c9` | 7.51:1 |
| Plan | `#1ca09e` | 3.20:1 | 4.81:1 | 5.72:1 | `#0b7f86` | 4.78:1 |
| Mail | `#229ed7` | 3.03:1 | 5.07:1 | 6.05:1 | `#0b7cc0` | 4.51:1 |

### UI typography and 9 pt metric comparison

Rizonesoft Office never depends on or bundles Microsoft's licensed Segoe UI, Aptos or Calibri fonts. The chosen UI typeface (`font.family.ui`) is **Selawik** (version 1.01, SIL Open Font License 1.1, `OFL-1.1`, upstream `https://github.com/microsoft/Selawik`), Microsoft's open-source metric-compatible fallback for Segoe UI, with fallback stack `["Selawik", "Plus Jakarta Sans", "sans-serif"]`. Brand wordmarks and Backstage display headers (`font.family.brand`) use **Plus Jakarta Sans** (version 2.071, `OFL-1.1`, already bundled unmodified at `design/fonts/plus-jakarta-sans/PlusJakartaSans[wght].ttf`).

Metric comparison at 9 pt (12 px at 96 DPI): `scripts/lib/design_tokens.py::read_ttf_metrics_at_12px` parses TrueType `head`, `hhea`, `OS/2`, `cmap` (format 4) and `hmtx` tables live on disk for the bundled **Selawik 1.01** (`design/fonts/selawik/selawk.ttf`) and **Plus Jakarta Sans 2.071** (`design/fonts/plus-jakarta-sans/PlusJakartaSans[wght].ttf`) files, compared against Windows host `C:\Windows\Fonts\segoeui.ttf` measured by the same calculation (`(usWinAscent + usWinDescent) * 12 / unitsPerEm` for the Windows line box, and mean `a` to `z` advance `* 12 / unitsPerEm`):

| Font | Licence | UPM | Cap height | x-height | Avg a-z advance | Win line box |
| --- | --- | --- | --- | --- | --- | --- |
| Segoe UI (host measured) | Proprietary | 2048 | 8.40 px | 6.00 px | 5.92 px | 15.96 px |
| Selawik 1.01 (`selawk.ttf`) | OFL-1.1 | 2048 | 8.40 px | 6.00 px | 5.92 px | 15.96 px |
| Plus Jakarta Sans (bundled) | OFL-1.1 | 1000 | 8.94 px | 6.43 px | 6.48 px | 19.82 px |

Fit criterion: `scripts/check-tokens.py` computes the resolved `typography.body` line box (`font.size.body` * `font.lineHeight.normal` = `16.00 px`) and verifies it stays at or below both `18 px` and the live `bounds.height` (`21 px`) read from `design/inventory/word/options.json` for `word.options.general.personalize-your-copy-of-microsoft-office.office-theme` (and well inside `word.home.clipboard.cut` at `24 px`), while Selawik's average lowercase advance stays within `1.05x` of Segoe UI (`1.00x`, whereas Plus Jakarta Sans is `1.095x` and therefore reserved for display headers).

Type ramp tokens (`typography.*`, all carrying `letterSpacing: 0px` per DTCG 2025.10): `caption` (11 px / 1.2), `body` (12 px / 1.333, 9 pt), `bodyStrong` (12 px / 600 / 1.333), `subtitle` (16 px / 600 / 1.2), `title` (20 px / Plus Jakarta Sans / 600 / 1.2) and `display` (28 px / Plus Jakarta Sans / 700 / 1.2).

### Spacing, control sizes, radii, elevation and motion

The spacing scale uses a 4 px base grid (`spacing.1` = `4px`) with a 2 px half-step (`spacing.0-5` = `2px`) for compact ribbon seams and the 22 px / 30 px bars, never a 1 px catch-all unit. Every shell region and ribbon control size token (`size.*`) binds directly to a measured `fhd-100` inventory record enforced by `scripts/check-tokens.py`:

| Token | Value | Composition | Cited inventory record (`fhd-100`) |
| --- | --- | --- | --- |
| `size.statusbarHeight` | 22 px | `11 * spacing.0-5` | `shell.region.statusbar` |
| `size.ribbonControlSmallHeight` | 24 px | `spacing.6` | `word.home.clipboard.cut` |
| `size.menuItemHeight` | 24 px | `spacing.6` | `word.home.font.underline.underline-color.white-background-1` |
| `size.menuItemSpaciousHeight` | 28 px | `spacing.7` | `word.home.clipboard.paste.paste-special` |
| `size.tabRowHeight` | 30 px | `15 * spacing.0-5` | `shell.region.tabrow` |
| `size.messageBarHeight` | 32 px | `spacing.8` | `shell.region.messageBar` |
| `size.titlebarHeight` | 48 px | `spacing.12` | `shell.region.titlebar` |
| `size.ribbonControlLargeHeight` | 76 px | `spacing.19` | `word.home.clipboard.paste` |
| `size.ribbonGroupHeight` | 96 px | `spacing.24` | `word.home.clipboard` |
| `size.ribbonAreaHeight` | 100 px | `spacing.25` | `shell.region.ribbon` |
| `size.backstageNavWidth` | 160 px | `spacing.40` | `shell.backstage.navBar` |
| `size.taskPaneDefaultWidth` | 320 px | `spacing.80` | `shell.region.taskPaneDock` |

Corner radii (`radius.*`): `none` (`0px`) for docked seams, `sm` (`2px`) for KeyTips and split-button edges, `md` (`4px`) for standard controls and menu items, `lg` (`8px`) for flyouts and modal dialogs, and `pill` (`9999px`) for toggles and search inputs.

Elevation (`elevation.*`) and motion (`motion.*`) cannot be measured from static UIA `bounds`; their design basis is ergonomic clarity and the 60 fps responsiveness bar in `docs/product-principles.md`:

- **Elevation:** Four stepped drop-shadow tokens (`none` flat docked chrome, `tooltip` 0/2/6 px `#000000` alpha 0.14, `flyout` 0/4/12 px `#000000` alpha 0.18, `dialog` 0/8/24 px `#000000` alpha 0.25) separate transient layers without blurring underlying document text.
- **Motion:** Four durations (`instant` `0ms` for reduced motion, `fast` `100ms` for hover/toggle/focus, `normal` `167ms` equal to 10 frames at 60 fps for menus and flyouts, `slow` `250ms` for pane docking and Backstage) paired with three cubic-bezier curves (`standard`, `decelerate`, `accelerate`). Respecting Windows' reduced-motion setting collapses all transitions to `motion.duration.instant` (`0ms`).

### Windows High Contrast (forced-colours) mappings

Dynamic forced-colours roles are stored under `$extensions["com.rizonesoft.office"].highContrastRoles` as CSS Color 4 system colour keywords rather than DTCG `$type: "color"` tokens, keeping dynamic platform roles strictly separate from fixed hex colours so no brand hex can leak into forced-colours rendering.

| Role group | Token | System keyword | Paired against |
| --- | --- | --- | --- |
| Surface | `canvas`, `base`, `ribbon`, `titlebar`, `elevated` | `Canvas` | `CanvasText`, `LinkText`, `ButtonBorder` |
| Surface | `subtle` | `ButtonFace` | `ButtonText`, `ButtonBorder` |
| Surface | `selection` | `Highlight` | `HighlightText` |
| Text | `primary`, `secondary` | `CanvasText` | `Canvas` |
| Text | `disabled` | `GrayText` | `Canvas` |
| Text | `onAccent`, `onSelection` | `HighlightText` | `Highlight` |
| Text | `onButton` | `ButtonText` | `ButtonFace` |
| Text | `link` | `LinkText` | `Canvas` |
| Border | `subtle`, `default`, `strong` | `ButtonBorder` | `Canvas`, `ButtonFace` |
| Border | `focus` | `Highlight` | `Canvas` |
| Icon | `default` | `ButtonText` | `ButtonFace` |
| Icon | `onCanvas` | `CanvasText` | `Canvas` |
| Icon | `onSelection` | `HighlightText` | `Highlight` |

## Shell

Every Rizonesoft Office application shares one outer window frame defined by the 96 `shell.*` records in `design/inventory/shell/chrome.json` at the `fhd-100` reference capture profile (`1920 x 1080` work area, `1032 px` window height above the `48 px` Windows taskbar), alongside 178 per-app override records. The visual diagram `design/spec/shell-regions.svg` maps every shared region to its `design/tokens/tokens.json` `size.*` token and measured pixel bounds, showing both the unobstructed workspace (`documentArea` at `y=178`, height `832 px`) and conditional overlays (`messageBar` `32 px`, `taskPaneDock` `320 px`).

### Shared shell regions and token bindings

The seven outer regions stack vertically from `y=0` to `y=1032` without overlap, with `shell.region.messageBar` and `shell.region.taskPaneDock` participating conditionally in the workspace band between the ribbon and the status bar.

| Region ID | Bounds (`fhd-100`) | Token binding | Behaviour |
| --- | --- | --- | --- |
| `shell.region.titlebar` | `0, 0, 1920 x 48` | `size.titlebarHeight` | Chrome, QAT, title, search, account |
| `shell.region.tabrow` | `0, 48, 1920 x 30` | `size.tabRowHeight` | File button, ribbon tabs, collab cluster |
| `shell.region.ribbon` | `0, 78, 1920 x 100` | `size.ribbonAreaHeight` | Lower ribbon groups and display toggle |
| `shell.region.messageBar` | `0, 178, 1920 x 32` | `size.messageBarHeight` | Conditional notice; pushes doc 32 px |
| `shell.region.documentArea` | `0, 178, 1920 x 832` | Fluid remainder | 800 px high with message bar active |
| `shell.region.taskPaneDock` | `1600, 178, 320 x 832` | `size.taskPaneDefaultWidth` | Side dock; shrinks doc width |
| `shell.region.statusbar` | `0, 1010, 1920 x 22` | `size.statusbarHeight` | Status zones, view switcher, zoom |

### Per-app shell coverage and window variants

All six Rizonesoft Office applications inherit the shared frame above while recording app-specific overrides in `design/inventory/shell/chrome.json`. Each app's surface chapter (`§7` to `§12`) owns its app-specific deviations; uncaptured Outlook records carry `bounds: null` and are explicitly marked `unmeasured` here until `§12` captures and pins them.

| App / window variant | App ID | Override records | Bounds status | Owner chapter |
| --- | --- | --- | --- | --- |
| Write (Word) | `shell` | 96 shared baseline | Measured (`fhd-100`) | `§7` (Word) |
| Grid (Excel) | `excel` | 10 overrides (below) | Measured (`fhd-100`) | `§8` (Excel) |
| Stage (PowerPoint) | `powerpoint` | 33 overrides (below) | Measured (`fhd-100`) | `§9` (PowerPoint) |
| Flow (Visio) | `visio` | 44 overrides (below) | Measured (`fhd-100`) | `§10` (Visio) |
| Plan (Project) | `project` | 52 overrides (below) | Measured (`fhd-100`) | `§11` (Project) |
| Mail: Outlook Explorer | `outlook` | 19 `outlook.explorer.*` | `unmeasured` (`null`) | `§12` (Outlook) |
| Mail: Outlook Compose | `outlook` | 20 `outlook.compose.*` | `unmeasured` (`null`) | `§12` (Outlook) |

Per-app shell override mapping (all 178 non-`shell` records in `design/inventory/shell/chrome.json`, verified by exact ID in `scripts/check-shell-spec.py`):

- **Grid (Excel, `§8`, 10 overrides):** omits `editingMode` so `excel.shell.tabrow.comments` shifts to `x=1743`, widens `excel.shell.qat.redo` (`38 px`), and overrides `excel.shell.titlebar.caption`, `excel.shell.region.tabrow`, `excel.shell.tabrow.file`, `excel.shell.tabrow.tabs`, `excel.shell.tabrow.share`, `excel.shell.keytips.redo`, `excel.shell.keytips.documentTitle`, `excel.shell.keytips.comments`.
- **Stage (PowerPoint, `§9`, 33 overrides):** adds `powerpoint.shell.qat.fromBeginning` and `powerpoint.shell.tabrow.presentInTeams` (with `powerpoint.shell.keytips.fromBeginning`, `powerpoint.shell.keytips.presentInTeams`, `powerpoint.shell.keytips.comments`) and overrides `powerpoint.shell.titlebar.qat`, `powerpoint.shell.qat.autosave`, `powerpoint.shell.qat.save`, `powerpoint.shell.qat.undo`, `powerpoint.shell.qat.redo`, `powerpoint.shell.qat.customize`, `powerpoint.shell.qat.customize.automatically-save`, `powerpoint.shell.qat.customize.new`, `powerpoint.shell.qat.customize.open`, `powerpoint.shell.qat.customize.save`, `powerpoint.shell.qat.customize.email`, `powerpoint.shell.qat.customize.quick-print`, `powerpoint.shell.qat.customize.print-preview-and-print`, `powerpoint.shell.qat.customize.editor-f7`, `powerpoint.shell.qat.customize.read-aloud`, `powerpoint.shell.qat.customize.undo`, `powerpoint.shell.qat.customize.redo`, `powerpoint.shell.qat.customize.draw-table`, `powerpoint.shell.qat.customize.touch-mouse-mode`, `powerpoint.shell.qat.customize.more-commands`, `powerpoint.shell.qat.customize.show-below-the-ribbon`, `powerpoint.shell.qat.customize.hide-quick-access-toolbar`, `powerpoint.shell.titlebar.caption`, `powerpoint.shell.region.tabrow`, `powerpoint.shell.tabrow.file`, `powerpoint.shell.tabrow.tabs`, `powerpoint.shell.tabrow.comments`, `powerpoint.shell.tabrow.share`.
- **Flow (Visio, `§10`, 44 overrides):** adds `visio.shell.tabrow.closeDocument`, omits AutoSave from QAT, and overrides `visio.shell.region.titlebar`, `visio.shell.titlebar.systemMenu`, `visio.shell.titlebar.qat`, `visio.shell.qat.save`, `visio.shell.qat.undo`, `visio.shell.qat.undo.dropdown`, `visio.shell.qat.redo`, `visio.shell.qat.customize`, `visio.shell.qat.customize.automatically-save`, `visio.shell.qat.customize.new`, `visio.shell.qat.customize.open`, `visio.shell.qat.customize.save`, `visio.shell.qat.customize.email`, `visio.shell.qat.customize.quick-print`, `visio.shell.qat.customize.print-preview-and-print`, `visio.shell.qat.customize.editor-f7`, `visio.shell.qat.customize.read-aloud`, `visio.shell.qat.customize.undo`, `visio.shell.qat.customize.redo`, `visio.shell.qat.customize.draw-table`, `visio.shell.qat.customize.touch-mouse-mode`, `visio.shell.qat.customize.more-commands`, `visio.shell.qat.customize.show-below-the-ribbon`, `visio.shell.qat.customize.hide-quick-access-toolbar`, `visio.shell.titlebar.caption`, `visio.shell.titlebar.search`, `visio.shell.titlebar.account`, `visio.shell.titlebar.minimize`, `visio.shell.titlebar.maximize`, `visio.shell.titlebar.close`, `visio.shell.region.tabrow`, `visio.shell.tabrow.file`, `visio.shell.tabrow.tabs`, `visio.shell.tabrow.comments`, `visio.shell.tabrow.share`, `visio.shell.keytips.save`, `visio.shell.keytips.undo`, `visio.shell.keytips.redo`, `visio.shell.keytips.search`, `visio.shell.keytips.account`, `visio.shell.keytips.file`, `visio.shell.keytips.comments`, `visio.shell.keytips.share`.
- **Plan (Project, `§11`, 52 overrides):** hosts search in the tab row (`project.shell.tabrow.search`) and omits AutoSave from QAT, overriding `project.shell.region.titlebar`, `project.shell.titlebar.systemMenu`, `project.shell.titlebar.qat`, `project.shell.qat.save`, `project.shell.qat.undo`, `project.shell.qat.undo.dropdown`, `project.shell.qat.redo`, `project.shell.qat.customize`, `project.shell.qat.customize.automatically-save`, `project.shell.qat.customize.new`, `project.shell.qat.customize.open`, `project.shell.qat.customize.save`, `project.shell.qat.customize.email`, `project.shell.qat.customize.quick-print`, `project.shell.qat.customize.print-preview-and-print`, `project.shell.qat.customize.editor-f7`, `project.shell.qat.customize.read-aloud`, `project.shell.qat.customize.undo`, `project.shell.qat.customize.redo`, `project.shell.qat.customize.draw-table`, `project.shell.qat.customize.touch-mouse-mode`, `project.shell.qat.customize.more-commands`, `project.shell.qat.customize.show-below-the-ribbon`, `project.shell.qat.customize.hide-quick-access-toolbar`, `project.shell.titlebar.caption`, `project.shell.titlebar.account`, `project.shell.titlebar.minimize`, `project.shell.titlebar.maximize`, `project.shell.titlebar.close`, `project.shell.region.tabrow`, `project.shell.tabrow.file`, `project.shell.tabrow.tabs`, `project.shell.search.input`, `project.shell.search.voice`, `project.shell.search.flyout`, `project.shell.search.recentActions`, `project.shell.search.suggestedActions`, `project.shell.search.suggestedActions.spelling-and-grammar`, `project.shell.search.suggestedActions.word-count`, `project.shell.search.suggestedActions.print`, `project.shell.search.people`, `project.shell.search.actions`, `project.shell.search.findInDocument`, `project.shell.search.files`, `project.shell.search.help`, `project.shell.keytips.save`, `project.shell.keytips.undo`, `project.shell.keytips.redo`, `project.shell.keytips.search`, `project.shell.keytips.account`, `project.shell.keytips.file`.
- **Mail: Outlook Explorer (`§12`, 19 `unmeasured` overrides):** replaces QAT with `outlook.explorer.shell.qat.sendReceiveAll`, `outlook.explorer.shell.qat.undo`, `outlook.explorer.shell.qat.singleLineRibbonToggle`, `outlook.explorer.shell.qat.minimizeRibbon` and `outlook.explorer.shell.qat.findContactCombo`, plus `outlook.explorer.shell.region.titlebar`, `outlook.explorer.shell.titlebar.systemMenu`, `outlook.explorer.shell.titlebar.qat`, `outlook.explorer.shell.titlebar.caption`, `outlook.explorer.shell.titlebar.search`, `outlook.explorer.shell.titlebar.account`, `outlook.explorer.shell.titlebar.minimize`, `outlook.explorer.shell.titlebar.maximize`, `outlook.explorer.shell.titlebar.close`, `outlook.explorer.shell.region.tabrow`, `outlook.explorer.shell.tabrow.file`, `outlook.explorer.shell.tabrow.tabs`, `outlook.explorer.shell.keytips.sendReceiveAll`, `outlook.explorer.shell.keytips.undo`.
- **Mail: Outlook Compose (`§12`, 20 `unmeasured` overrides):** replaces QAT with `outlook.compose.shell.qat.save`, `outlook.compose.shell.qat.undo`, `outlook.compose.shell.qat.redo`, `outlook.compose.shell.qat.singleLineRibbonToggle` and `outlook.compose.shell.qat.minimizeRibbon`, plus `outlook.compose.shell.region.titlebar`, `outlook.compose.shell.titlebar.systemMenu`, `outlook.compose.shell.titlebar.qat`, `outlook.compose.shell.titlebar.caption`, `outlook.compose.shell.titlebar.search`, `outlook.compose.shell.titlebar.account`, `outlook.compose.shell.titlebar.minimize`, `outlook.compose.shell.titlebar.maximize`, `outlook.compose.shell.titlebar.close`, `outlook.compose.shell.region.tabrow`, `outlook.compose.shell.tabrow.file`, `outlook.compose.shell.tabrow.tabs`, `outlook.compose.shell.keytips.save`, `outlook.compose.shell.keytips.undo`, `outlook.compose.shell.keytips.redo`.

### Dynamic layout, coexistence and narrow-window resize rules

The reference geometry function `scripts/lib/shell_layout.py::compute_shell_layout` defines the exact non-overlapping region layout for any window size and conditional overlay state:

- **Unobstructed baseline (`1920 x 1032`):** `titlebar` (`48 px`), `tabrow` (`30 px`) and `ribbon` (`100 px`) occupy `y=0..178`; `documentArea` spans `y=178..1010` (`832 px`); `statusbar` occupies `y=1010..1032` (`22 px`).
- **Coexistence and restoration:** Showing `shell.region.messageBar` inserts a `32 px` band at `y=178`, shifting `documentArea` and any docked side panes down to `y=210` (`800 px` height); dismissing the message bar restores `y=178` (`832 px`) immediately. Placing the QAT below the ribbon adds a `30 px` band (`qatBelow`) above the message bar and document area; moving QAT back above or hiding it restores that height. Closing or undocking a task pane immediately restores its horizontal span to `documentArea`.
- **Display mode heights:** `always-show-ribbon` displays title bar, tab row and lower ribbon (`178 px` top chrome). `show-tabs-only` collapses the `100 px` lower ribbon so `documentArea` starts at `y=78` (`932 px` unobstructed). `full-screen-mode` hides title bar, tab row, ribbon and below-ribbon QAT so `documentArea` starts at `y=0` (`1010 px` unobstructed above the status bar, or `978 px` if a message bar is active).
- **Narrow windows (`1024 px` and `800 px`):** Below `1024 px` window width, `shell.titlebar.search` collapses from the `368 px` full box to a compact icon button (`compact-icon` mode) that opens `shell.search.flyout` on click or `Alt+Q`. Document width is protected by a hard `360 px` floor (`MIN_DOCUMENT_WIDTH`): when docked panes exceed `window_w - 360`, they clamp proportionally down to `211 px` (`MIN_PANE_WIDTH`) or tab-stack so the document never collapses below `360 px`.

### Title bar, QAT, tab row, KeyTips, Backstage and status bar inventory

Every remaining `shell.*` record in `design/inventory/shell/chrome.json` maps to its exact role and owning chapter.

| Inventory ID | Role / label | Bounds (`fhd-100`) | Owner |
| --- | --- | --- | --- |
| `shell.titlebar.systemMenu` | System menu (`Alt+Space`) | `0, 0, 22 x 22` | `§3` |
| `shell.titlebar.qat` | Quick Access Toolbar host | `42, 0, 244 x 48` | `§3`, `§4` |
| `shell.titlebar.autosave` | AutoSave titlebar slot | `42, 9, 118 x 29` | `§3` |
| `shell.titlebar.documentTitle` | Clickable document title | `287, 0, 134 x 48` | `§3` |
| `shell.titlebar.caption` | Draggable window caption | `287, 0, 497 x 48` | `§3` |
| `shell.titlebar.search` | Search box (`Alt+Q`) | `784, 8, 368 x 32` | `§3` |
| `shell.titlebar.account` | Account flyout trigger | `1726, 0, 50 x 48` | `§3`, `§5` |
| `shell.titlebar.minimize` | Minimize window button | `1776, 0, 48 x 48` | `§3` |
| `shell.titlebar.maximize` | Maximize / Restore Down | `1824, 0, 48 x 48` | `§3` |
| `shell.titlebar.close` | Close window button | `1872, 0, 48 x 48` | `§3` |
| `shell.qat.autosave` | QAT AutoSave switch | `42, 9, 118 x 29` | `§3` |
| `shell.qat.save` | QAT Save button | `161, 9, 28 x 29` | `§3`, `§4` |
| `shell.qat.undo` | QAT Undo split button | `190, 9, 38 x 29` | `§4` |
| `shell.qat.undo.dropdown` | QAT Undo history chevron | `215, 9, 13 x 29` | `§4` |
| `shell.qat.redo` | QAT Redo / Repeat button | `229, 9, 28 x 29` | `§4` |
| `shell.qat.customize` | Customize QAT menu button | `258, 8, 28 x 31` | `§3`, `§4` |
| `shell.tabrow.file` | File tab (Backstage trigger) | `4, 48, 54 x 30` | `§5` |
| `shell.tabrow.tabs` | Ribbon tab strip container | `58, 48, 1850 x 30` | `§4` |
| `shell.tabrow.comments` | Comments pane toggle | `1655, 51, 88 x 24` | `§3` |
| `shell.tabrow.editingMode` | Mode picker trigger | `1751, 51, 80 x 24` | `§3` |
| `shell.tabrow.editingMode.editing` | Mode: Editing | `1753, 77, 150 x 55` | `§3` |
| `shell.tabrow.editingMode.reviewing` | Mode: Reviewing | `1753, 132, 150 x 55` | `§3` |
| `shell.tabrow.editingMode.viewing` | Mode: Viewing | `1753, 187, 150 x 55` | `§3` |
| `shell.tabrow.share` | Share menu trigger | `1839, 48, 69 x 30` | `§3` |
| `shell.tabrow.share.share` | Share: Share... | `1718, 80, 188 x 28` | `§3` |
| `shell.tabrow.share.copy-link` | Share: Copy Link... | `1718, 108, 188 x 28` | `§3` |
| `shell.tabrow.share.manage-access` | Share: Manage Access... | `1718, 136, 188 x 28` | `§3` |
| `shell.ribbonDisplay.button` | Ribbon Display Options | `1888, 154, 20 x 20` | `§3` |
| `shell.ribbonDisplay.full-screen-mode` | Full-screen mode | `1712, 205, 202 x 28` | `§3` |
| `shell.ribbonDisplay.show-tabs-only` | Show tabs only | `1712, 233, 202 x 28` | `§3` |
| `shell.ribbonDisplay.always-show-ribbon` | Always show Ribbon | `1712, 261, 202 x 28` | `§3` |
| `shell.ribbonDisplay.hide-quick-access-toolbar` | Hide Quick Access Toolbar | `1712, 292, 202 x 28` | `§3` |

QAT customization menu items (`shell.qat.customize.*`, each `234 x 28 px` at `x=261`): `shell.qat.customize.automatically-save`, `shell.qat.customize.new`, `shell.qat.customize.open`, `shell.qat.customize.save`, `shell.qat.customize.email`, `shell.qat.customize.quick-print`, `shell.qat.customize.print-preview-and-print`, `shell.qat.customize.editor-f7`, `shell.qat.customize.read-aloud`, `shell.qat.customize.undo`, `shell.qat.customize.redo`, `shell.qat.customize.draw-table`, `shell.qat.customize.touch-mouse-mode`, `shell.qat.customize.more-commands`, `shell.qat.customize.show-below-the-ribbon`, and `shell.qat.customize.hide-quick-access-toolbar`. Command pinning into the QAT is owned by `§4`, while shell placement and visibility persistence are owned by `§3` and persisted by `D03 T01 §13`.

Search controls and flyout groups (`shell.search.*`): `shell.search.input` (`825, 16, 293 x 18`), `shell.search.voice` (`1121, 16, 18 x 18`), `shell.search.flyout` (`784, 40, 368 x 393`), `shell.search.recentActions` (`786, 42, 364 x 67`), `shell.search.suggestedActions` (`786, 109, 364 x 137`) with items `shell.search.suggestedActions.spelling-and-grammar`, `shell.search.suggestedActions.word-count` and `shell.search.suggestedActions.print` (each `364 x 34`), `shell.search.people` (`786, 246, 364 x 131`), `shell.search.actions` (`786, 42, 364 x 169`), `shell.search.findInDocument` (`786, 211, 364 x 84`), `shell.search.files` (`786, 295, 364 x 68`), and `shell.search.help` (`786, 363, 364 x 68`).

Shell KeyTips layer (`shell.keytips.*`, detailed in `§4` and `§13`): `shell.keytips.layer` (`0, 0, 1920 x 92`), `shell.keytips.autosave`, `shell.keytips.save`, `shell.keytips.undo`, `shell.keytips.redo`, `shell.keytips.documentTitle`, `shell.keytips.search`, `shell.keytips.account`, `shell.keytips.file`, `shell.keytips.comments`, `shell.keytips.editingMode`, and `shell.keytips.share`.

Shared Backstage frame records (`shell.backstage.*`, detailed in `§5`): `shell.backstage.frame` (`0, 0, 1920 x 1032`), `shell.backstage.titlebar` (`42, 0, 939 x 48`), `shell.backstage.navBar` (`0, 48, 160 x 984`, bound to `size.backstageNavWidth`), `shell.backstage.navList` (`0, 48, 160 x 984`), `shell.backstage.back` (`0, 48, 160 x 45`), and `shell.backstage.contentPane` (`160, 48, 1760 x 984`).

Shared Status Bar frame records (`shell.statusbar.*`, detailed in `§6`): `shell.statusbar.bar` (`0, 1010, 1920 x 22`), `shell.statusbar.leftZone` (`0, 1010, 1482 x 22`), `shell.statusbar.rightZone` (`1482, 1010, 438 x 22`), `shell.statusbar.displaySettings` (`1482, 1011, 82 x 21`), `shell.statusbar.viewSwitcher` (`1620, 1011, 120 x 21`), `shell.statusbar.zoomOut` (`1741, 1011, 18 x 21`), `shell.statusbar.zoomSlider` (`1759, 1011, 100 x 21`), `shell.statusbar.zoomIn` (`1859, 1011, 18 x 21`), `shell.statusbar.zoomPercent` (`1877, 1011, 43 x 21`), and `shell.statusbar.customizeMenu` (`1482, 400, 320 x 610`).

### Title bar controls, hit boundaries and collaboration actions

- **Window caption and hit boundary:** `shell.titlebar.documentTitle` (`x=287..421`) sits inside the visual span of `shell.titlebar.caption` (`x=287..784`). Hit testing (`scripts/lib/shell_layout.py::resolve_titlebar_hit`) always evaluates `shell.titlebar.documentTitle` first so clicking it opens the document rename/location/version flyout, while dragging or double-clicking the remaining `shell.titlebar.caption` span moves, snaps (Windows Aero Snap) or toggles maximize/restore without ever triggering the title flyout.
- **System menu and caption buttons:** Pressing `Alt+Space` or clicking `shell.titlebar.systemMenu` opens the standard window system menu (Restore, Move, Size, Minimize, Maximize, Close). `shell.titlebar.minimize`, `shell.titlebar.maximize` (label switches between Maximize and Restore Down) and `shell.titlebar.close` (`48 x 48 px` each) use the semantic hover/pressed tokens and red danger fill on close hover.
- **Account and tab-row collaboration controls:** `shell.titlebar.account` opens the signed-in profile, switch-account and sign-out flyout (wired to Backstage Account in `§5`). `shell.tabrow.comments` toggles the Comments pane (disabled with tooltip on unsupported formats). `shell.tabrow.editingMode` switches between `editing`, `reviewing` and `viewing` (locked to `viewing` in Protected View or read-only files). `shell.tabrow.share` opens `share`, `copy-link` and `manage-access`; for unsaved local files, cloud-only items disable with an explicit "Save to a connected location first" explanation rather than silently failing.

### Search (`Alt+Q`) and shortcut scope

- **Invocation, keyboard selection and execution:** Pressing `Alt+Q` from any focus scope focuses `shell.search.input` and opens `shell.search.flyout`. `ArrowDown` and `ArrowUp` move selection across results, and a single `Enter` keystroke (`scripts/lib/shell_layout.py::SearchFlyoutModel.activate_selected`) invokes the selected enabled shell command exactly once, closes the flyout, and returns focus to the prior document selection or control; selecting a disabled item refuses execution without closing the flyout. Pressing `Escape` cancels search with zero invocations and returns keyboard focus to the exact prior document selection or control. Document shortcuts keep their document owner when focus is in the document: `Ctrl+K` always routes to `word.command.hyperlink` (Insert Hyperlink) and is never hijacked by shell search (`scripts/lib/shell_layout.py::resolve_shortcut`).
- **Flyout sections and voice search:** When empty, `shell.search.flyout` shows `shell.search.recentActions` and `shell.search.suggestedActions` (plus `shell.search.people` when connected). As the user types, it ranks `shell.search.actions`, `shell.search.findInDocument`, `shell.search.files` and `shell.search.help`. `shell.search.voice` starts dictation into the search box when microphone permission is granted and shows a clear disabled reason when unavailable.
- **Async and error states:** The flyout explicitly defines `empty` (prompt plus recent/suggested actions), `loading` (inline progress indicator without locking typing), `partial` (local actions render immediately while remote file/people lookups stream), `failed` (inline non-blocking retry note if remote search fails, preserving local commands) and `disabled` (search input disabled during modal dialogs).

### Shell display preferences, AutoSave and co-authoring presence

- **Display preference persistence and reversal:** `ShellDisplayPreferences` (`ribbon_mode`, `qat_placement`, `qat_visible`) persists across restarts through the platform settings store owned by `D03 T01 §13`. Choosing `shell.qat.customize.show-below-the-ribbon` moves QAT below the ribbon and flips the menu label to Show Above the Ribbon; choosing `shell.qat.customize.hide-quick-access-toolbar` or `shell.ribbonDisplay.hide-quick-access-toolbar` hides QAT and exposes Show Quick Access Toolbar in `shell.ribbonDisplay.button` so the user can always restore it. Switching between `full-screen-mode`, `show-tabs-only` and `always-show-ribbon` persists and can be reversed at any time via the top-edge reveal strip or `shell.ribbonDisplay.button`.
- **AutoSave state machine:** `AutoSaveModel` separates the user's saved preference (`preference_enabled`) from the live runtime state (`saving`, `saved`, `failed`, `unavailable`, `off`) and latches `has_failed_write` on any write or sync failure. Local non-cloud files force `unavailable` with an explicit explanation ("AutoSave requires a connected cloud document; save locally with Ctrl+S"). A write or sync error transitions live state to `failed` with a `Save failed` title badge and actionable recovery prompt; neither refreshing availability nor toggling offline and back online clears `failed`, so a failed save is never reported as `saved` until an explicit successful write (`record_save_success`).
- **Co-authoring presence:** Title-bar presence models three explicit states: `alone` (no peer avatars), `collaborating` (peer avatars beside `shell.titlebar.account` with tooltip listing active editors and jump-to-location), and `disconnected` (muted offline indicator warning that remote edits are paused until reconnection).

### Message bar and Protected View safety

`shell.region.messageBar` (`32 px`, `size.messageBarHeight`) displays non-modal document notices below the ribbon without stealing document focus unless the user navigates to it via `F6`. Four variants are defined with distinct `design/tokens/tokens.json` colour roles and forced-colours icons/borders so every severity remains identifiable in light, dark and Windows High Contrast modes:

| Variant | Fill (light / dark) | Glyph | Forced-colours border | Primary action |
| --- | --- | --- | --- | --- |
| `protected-view` | `warningBgLight` / `warningBgDark` | `ShieldLock` | 2 px `Highlight` | `Enable Editing` |
| `error` | `errorBgLight` / `errorBgDark` | `ErrorCircle` | 2 px `CanvasText` | Repair / Re-auth |
| `warning` | `warningBgLight` / `warningBgDark` | `WarningTriangle` | 1 px `ButtonBorder` dashed | Enable / Review |
| `information` | `infoBgLight` / `infoBgDark` | `InfoCircle` | 1 px `ButtonBorder` solid | Open / Learn More |

- **Ordinary notice triggers, outcomes and dismissal:** `error` triggers on sync/auth failure or damaged file recovery (primary action `Repair` / `Re-auth`), `warning` triggers on macros, external links or unsaved recovery drafts (primary action `Enable Content` / `Review`), and `information` triggers on non-blocking notices such as read-only recommendation or updates (primary action `Open` / `Learn More`). For all three ordinary variants, invoking the primary action dismisses the banner only when the action succeeds; if the action fails or the user cancels a confirmation prompt, the banner remains active so the user is never misled. Clicking the banner's dismiss button removes the notice without executing its primary action.
- **Competing notices:** `MessageBarState` maintains a priority queue (`protected-view` > `error` > `warning` > `information`), rendering the highest-priority notice first and surfacing the next notice when the active one resolves.
- **Protected View safety invariant:** Opening an untrusted file activates document-level Protected View (`protected_view = True`) and latches document-level `policy_blocked` if any policy restriction applies, so banner order or dismissal can never bypass policy. Dismissing or closing the banner (`dismiss_active`) hides the bar but **never** enables editing: the document stays strictly read-only until the user explicitly invokes document-level `enable_editing()` (either via the banner's `Enable Editing` button or via Backstage Info after banner dismissal). If `policy_blocked = True`, `enable_editing()` refuses the transition, keeps `protected_view = True`, and displays a clear policy refusal notice.

### Task pane docking, resizing and Word measured widths

Task panes dock into `shell.region.taskPaneDock` on the left, right or bottom edge (or float as an owned tool window), using `size.taskPaneDefaultWidth` (`320 px`) as the default width for newly docked panes without a saved width.

- **Measured Word pane widths (`D02 T01 §32`, `design/inventory/word/panes.json`):** Every Word pane width from the parity inventory is honoured as its initial width: `word.panes.navigation` (`350 px`, left), `word.panes.clipboard` (`272 px`, left), `word.panes.reviewing-vertical` (`270 px`, left), `word.panes.reviewing-horizontal` (`1920 x 270 px`, bottom), `word.panes.styles` (`211 px`, floating), `word.panes.selection` (`250 px`, right), `word.panes.format-shape` (`285 px`, right), and `word.panes.editor` (`350 px`, right). App-specific pane measurements for Grid, Stage, Flow, Plan and Mail are owned by `§8` to `§12`.
- **Floors and two-pane competition:** No docked side pane may resize narrower than `211 px` (matching `word.panes.styles`), and `documentArea` is always protected by a `360 px` minimum width. When both a left pane and a right pane are open and their combined width exceeds `window_w - 360`, `compute_shell_layout` clamps both proportionally down to `211 px`; if `window_w - 360` is below `422 px` (`2 * 211 px`), the secondary pane automatically tab-stacks behind the primary dock so the `360 px` document floor is never violated.
- **Keyboard operation and focus return:** Pressing `F6` cycles into an open task pane; the pane header exposes a keyboard-accessible Move/Size/Close menu (`Alt+-` or header menu button) and `Escape` or `Ctrl+Space` + `C` closes the pane and returns focus to the prior document caret position.

## Ribbon

The ribbon is the shared command surface across every Rizonesoft Office application (`shell.region.tabrow` at `y=48, h=30` bound to `size.tabRowHeight`, `shell.region.ribbon` at `y=78, h=100` bound to `size.ribbonAreaHeight`, and `shell.tabrow.tabs` hosting built-in and contextual tabs). Every group occupies `size.ribbonGroupHeight` (`96 px`) with `spacing.1` (`4 px`) inner padding, `radius.sm` (`4 px`) control corners, `typography.body` (`9 pt` Selawik) for labels, `typography.caption` for group footers, and the six universal interactive states (`rest`, `hover`, `pressed`, `checked`, `disabled`, `focus`) mapped to `design/tokens/tokens.json` colour and Windows forced-colours roles (`color.theme.*.surface.subtle`, `color.theme.*.surface.selection`, `color.theme.*.text.primary`, `color.theme.*.text.disabled`, `color.theme.*.border.focus`).

### Control types, sizes, states and tokens

Every one of the 22 `controlType` values defined in `design/inventory/schema.json` is specified below across `large`, `medium` and `small` sizes (or its applicable non-ribbon/container role). Every one of the 18 `controlType` values captured in `design/inventory/` cites at least one matching-type inventory record ID directly inside this chapter (verified by `scripts/check-ribbon-spec.py` and `scripts/inventory-report.py --cited-in design/SPEC.md --control-types`).

| `controlType` | L/M/S (`px`) | Key tokens (`tokens.json`) | Matching-type ID |
| --- | --- | --- | --- |
| `button` | `42x76`/`64x24`/`24x24` | `ribbonControlLargeHeight`, `radius.sm` | `word.home.font.clear-formatting` |
| `splitButton` | `42x76`/`74x24`/`38x24` | `ribbonControlLargeHeight`, `border.subtle` | `word.home.clipboard.paste` |
| `dropdown` | `58x76`/`96x24`/`48x24` | `ribbonControlSmallHeight`, `elevation.flyout` | See dropdown note below |
| `gallery` | `463x60`/`160x60`/`42x69` | `surface.base`, `border.default`, `flyout` | `word.home.styles.styles` |
| `galleryItem` | `108x56`/`72x40`/`48x24` | `surface.base`, `surface.selection` | `word.home.styles.styles.normal` |
| `comboBox` | n/a/`125x24`/`60x24` | `ribbonControlSmallHeight`, `surface.base` | `word.home.font.font` |
| `checkBox` | n/a/`88x24`/`53x24` | `ribbonControlSmallHeight`, `border.strong` | `word.view.show.ruler` |
| `radioButton` | n/a/`88x24`/`57x24` | `ribbonControlSmallHeight`, `border.strong` | See radioButton note below |
| `toggleButton` | `42x76`/`64x24`/`24x24` | `surface.selection`, `border.focus` | `word.home.font.bold` |
| `spinner` | n/a/`72x24`/`52x19` | `surface.base`, `border.default` | `word.layout.paragraph.indent-left` |
| `dialogLauncher` | n/a/n/a/`16x16` | `spacing.4`, `border.focus` | `word.home.font.font-fontdialog` |
| `menu` | `57x76`/`74x24`/`36x24` | `elevation.flyout`, `size.menuItemHeight` | `word.home.editing.select` |
| `dynamicMenu` | `57x76`/`74x24`/`36x24` | Same as `menu`; runtime-populated | Schema-defined (uncaptured) |
| `colorPicker` | `42x76`/`64x24`/`39x24` | `surface.elevated`, `flyout` | Schema (`word.home.font.font-color`) |
| `editBox` | n/a/`140x24`/`40x19` | `surface.base`, `border.default` | `word.mailings.preview-results.record` |
| `label` | `497x48`/`80x24`/`15x17` | `typography.body`, `typography.caption` | `shell.keytips.file` |
| `separator` | `1x76`/`1x24`/`220x3` | `border.subtle`, `spacing.1` | `word.menus.text-selected.separator` |
| `box` | Fluid (2 or 3 rows) | `spacing.0-5`, `spacing.1` | Schema layout container |
| `buttonGroup` | Inline `24x24` cluster | `border.subtle`, `radius.sm` | Schema inline button cluster |
| `listBox` | `160x984`/`160x180`/`120x96` | `surface.base`, `surface.selection` | `shell.backstage.navList` |
| `slider` | n/a/`140x24`/`100x21` | `border.strong`, `radius.pill` | `shell.statusbar.zoomSlider` |
| `tab` | `92x30`/`63x31`/`48x30` | `size.tabRowHeight`, `typography.bodyStrong` | `word.panes.navigation.headings` |

- **Long matching-type citations:** `dropdown` cites `word.backstage.states.saved.save-as.pick-a-folder.save-as-type`; `radioButton` cites `word.dialogs.page-setup.margins.portrait`.

- **State matrix (all 22 types):** `rest` uses transparent or `surface.base` fill with `text.primary`; `hover` uses `surface.subtle` (`motion.duration.fast`, `motion.easing.standard`); `pressed` deepens fill and shifts border to `border.strong`; `checked` (for `toggleButton`, `checkBox`, `radioButton`, active `galleryItem` and active `tab`) applies `surface.selection` with app accent indicator (`>= 3.0:1` contrast); `disabled` uses `text.disabled` with zero hover/press feedback and exposes its unavailable reason tooltip; `focus` draws a `2 px` `border.focus` ring (`Highlight` in Windows forced colours).
- **Split-button contract (`SplitButtonModel`):** Clicking the primary face of a `splitButton` (such as `word.home.clipboard.paste` or `shell.qat.undo`) invokes its default command exactly once without opening its dropdown. Clicking the separate dropdown chevron (or pressing `Alt+Down`) opens the menu without invoking the primary command, and pressing `Escape` closes the menu and restores keyboard focus to the split button.
- **Dialog launcher contract (`DialogLauncherModel`):** Every `16 x 16` `dialogLauncher` sits in the bottom-right corner of its group (`word.home.clipboard.office-clipboard` -> `word.panes.clipboard`, `word.home.font.font-fontdialog` -> `word.dialogs.font`, `word.home.paragraph.paragraph` -> `word.dialogs.paragraph`, `word.home.styles.styles-stylespane` -> `word.panes.styles`, `word.layout.page-setup.page-setup` -> `word.dialogs.page-setup`, `word.layout.paragraph.paragraph` -> `word.dialogs.paragraph`, `word.references.footnotes.footnote-and-endnote` -> `word.dialogs.footnote-and-endnote`, `word.review.tracking.track-changes-options` -> `word.dialogs.track-changes-options`). Activating a launcher opens its target dialog or task pane, and dismissing that dialog returns keyboard focus to the originating launcher.

### Galleries and live preview

In-ribbon galleries (`word.home.styles.styles`, `463 x 60 px` at `fhd-100` inside `word.home.styles`, holding `1` visible row of `108 x 56 px` `galleryItem` tiles such as `word.home.styles.styles.normal`, `word.home.styles.styles.heading-1` and `word.home.styles.styles.heading-2`) render three right-edge controls stacked vertically (`20 px` wide): `Scroll Up`, `Scroll Down` and `More` (expand drop-down).

- **Live preview and rollback (`GalleryModel`):** Hovering or arrow-keying across successive items in the in-ribbon strip or expanded drop-down updates the live document preview without modifying committed document state, selection range or the undo stack. Pressing `Escape` or moving pointer focus outside the gallery cancels all previews immediately, leaving document state, selection and undo history completely unchanged and returning focus to the document.
- **Single-commit activation:** Pressing `Enter` or clicking a gallery item commits that style exactly once as a single atomic undoable change, closes the expanded popup, preserves the active document selection and returns focus to the document.

### Measured group collapse and general scaling algorithm

Live measurements of Microsoft Word (`16.0.20625.20142`, `fhd-100` display profile) were captured with `scripts/capture-ui.py --measure-widths` and retained in `design/spec/ribbon-scaling-measurements.json`. Note that Word build `16.0.20625.20142` omits the `Editor` group present in `16.0.20527.20150` and displays `Adobe Acrobat` and `Assistance` on `Home`; `Insert` matches `design/inventory/word/ribbon.json` 10/10.

Measured **Word Home** collapse sequence (`design/spec/ribbon-scaling-measurements.json`):

| Group | `1920 px` | `1366 px` | `1024 px` | `800 px` |
| --- | --- | --- | --- | --- |
| Clipboard | `84 px` (`large`) | `84 px` (`large`) | `84 px` (`large`) | `84 px` (`large`) |
| Font | `312 px` (`large`) | `235 px` (`medium`) | `55 px` (`collapsed`) | `55 px` (`collapsed`) |
| Paragraph | `251 px` (`large`) | `193 px` (`medium`) | `71 px` (`collapsed`) | `71 px` (`collapsed`) |
| Styles | `479 px` (`large`) | `58 px` (`collapsed`) | `58 px` (`collapsed`) | `58 px` (`collapsed`) |
| Editing | `95 px` (`large`) | `55 px` (`collapsed`) | `55 px` (`collapsed`) | `55 px` (`collapsed`) |
| Adobe Acrobat | `254 px` (`large`) | `254 px` (`large`) | `254 px` (`large`) | `70 px` (`collapsed`) |
| Voice | `58 px` (`large`) | `58 px` (`large`) | `58 px` (`large`) | `58 px` (`large`) |
| Sensitivity | `73 px` (`large`) | `73 px` (`large`) | `73 px` (`large`) | `73 px` (`large`) |
| Add-ins | `62 px` (`large`) | `62 px` (`large`) | `62 px` (`large`) | `62 px` (`large`) |
| Assistance | `58 px` (`large`) | `58 px` (`large`) | `58 px` (`large`) | `79 px` (`large`) |

Independent **Word Insert** proof measurement (`design/spec/ribbon-scaling-measurements.json`):

| Group | `1920 px` | `1024 px` | Group | `1920 px` | `1024 px` |
| --- | --- | --- | --- | --- | --- |
| Pages | `146 px` (`large`) | `55 px` (`collapsed`) | Comments | `74 px` (`large`) | `74 px` (`large`) |
| Tables | `58 px` (`large`) | `58 px` (`large`) | Header & Footer | `163 px` (`large`) | `132 px` (`medium`) |
| Illustrations | `367 px` (`large`) | `218 px` (`medium`) | Text | `330 px` (`large`) | `55 px` (`collapsed`) |
| Media | `58 px` (`large`) | `58 px` (`large`) | Symbols | `113 px` (`large`) | `62 px` (`collapsed`) |
| Links | `173 px` (`large`) | `55 px` (`collapsed`) | eSignature | `76 px` (`large`) | `76 px` (`large`) |

Home and Insert group IDs in `design/inventory/word/ribbon.json`: `word.home.clipboard`, `word.home.font`, `word.home.paragraph`, `word.home.styles`, `word.home.editing`, `word.home.voice`, `word.home.sensitivity`, `word.home.add-ins`; `word.insert.pages`, `word.insert.tables`, `word.insert.illustrations`, `word.insert.media`, `word.insert.links`, `word.insert.comments`, `word.insert.header-footer`, `word.insert.text`, `word.insert.symbols`, `word.insert.esignature`.

Visible controls per group across all six live captures (direct command access under compaction, validated against `design/spec/ribbon-scaling-measurements.json` by `scripts/check-ribbon-spec.py`):

- **Home `1920 px` (48 direct controls):** Clipboard: `word.home.clipboard.paste`, `word.home.clipboard.cut`, `word.home.clipboard.copy`, `word.home.clipboard.format-painter`, `word.home.clipboard.office-clipboard`; Font: `word.home.font.font`, `word.home.font.font-size`, `word.home.font.grow-font`, `word.home.font.shrink-font`, `word.home.font.change-case`, `word.home.font.clear-formatting`, `word.home.font.bold`, `word.home.font.italic`, `word.home.font.underline`, `word.home.font.strikethrough`, `word.home.font.subscript`, `word.home.font.superscript`, `word.home.font.text-effects-and-typography`, `word.home.font.text-highlight-color`, `word.home.font.font-color`, `word.home.font.font-fontdialog`; Paragraph: `word.home.paragraph.bullets`, `word.home.paragraph.numbering`, `word.home.paragraph.multilevel-list`, `word.home.paragraph.decrease-indent`, `word.home.paragraph.increase-indent`, `word.home.paragraph.sort`, `word.home.paragraph.show-all`, `word.home.paragraph.align-left`, `word.home.paragraph.center`, `word.home.paragraph.align-right`, `word.home.paragraph.justify`, `word.home.paragraph.line-and-paragraph-spacing`, `word.home.paragraph.shading`, `word.home.paragraph.borders`, `word.home.paragraph.paragraph`; Styles: `word.home.styles.styles`, `word.home.styles.styles-stylespane`; Editing: `word.home.editing.find`, `word.home.editing.replace`, `word.home.editing.select`; Adobe Acrobat: `word.home.adobe-acrobat.create-pdf-and-share-link`, `word.home.adobe-acrobat.create-pdf-and-share-via-outlook`, `word.home.adobe-acrobat.request-signatures`; Voice: `word.home.voice.dictate`; Sensitivity: `word.home.sensitivity.sensitivity`; Add-ins: `word.home.add-ins.add-ins`; Assistance: `word.home.assistance.editor`
- **Home `1366 px` (46 direct controls):** Clipboard: `word.home.clipboard.paste`, `word.home.clipboard.cut`, `word.home.clipboard.copy`, `word.home.clipboard.format-painter`, `word.home.clipboard.office-clipboard`; Font: `word.home.font.font`, `word.home.font.font-size`, `word.home.font.grow-font`, `word.home.font.shrink-font`, `word.home.font.change-case`, `word.home.font.clear-formatting`, `word.home.font.bold`, `word.home.font.italic`, `word.home.font.underline`, `word.home.font.strikethrough`, `word.home.font.subscript`, `word.home.font.superscript`, `word.home.font.text-effects-and-typography`, `word.home.font.text-highlight-color`, `word.home.font.font-color`, `word.home.font.font-fontdialog`; Paragraph: `word.home.paragraph.bullets`, `word.home.paragraph.numbering`, `word.home.paragraph.multilevel-list`, `word.home.paragraph.decrease-indent`, `word.home.paragraph.increase-indent`, `word.home.paragraph.sort`, `word.home.paragraph.show-all`, `word.home.paragraph.align-left`, `word.home.paragraph.center`, `word.home.paragraph.align-right`, `word.home.paragraph.justify`, `word.home.paragraph.line-and-paragraph-spacing`, `word.home.paragraph.shading`, `word.home.paragraph.borders`, `word.home.paragraph.paragraph`; Styles: `word.home.styles.styles`, `word.home.styles.styles-stylespane`; Editing: `word.home.editing.editing`; Adobe Acrobat: `word.home.adobe-acrobat.create-pdf-and-share-link`, `word.home.adobe-acrobat.create-pdf-and-share-via-outlook`, `word.home.adobe-acrobat.request-signatures`; Voice: `word.home.voice.dictate`; Sensitivity: `word.home.sensitivity.sensitivity`; Add-ins: `word.home.add-ins.add-ins`; Assistance: `word.home.assistance.editor`
- **Home `1024 px` (17 direct controls):** Clipboard: `word.home.clipboard.paste`, `word.home.clipboard.cut`, `word.home.clipboard.copy`, `word.home.clipboard.format-painter`, `word.home.clipboard.office-clipboard`; Font: `word.home.font.font`; Paragraph: `word.home.paragraph.paragraph`; Styles: `word.home.styles.styles`, `word.home.styles.styles-stylespane`; Editing: `word.home.editing.editing`; Adobe Acrobat: `word.home.adobe-acrobat.create-pdf-and-share-link`, `word.home.adobe-acrobat.create-pdf-and-share-via-outlook`, `word.home.adobe-acrobat.request-signatures`; Voice: `word.home.voice.dictate`; Sensitivity: `word.home.sensitivity.sensitivity`; Add-ins: `word.home.add-ins.add-ins`; Assistance: `word.home.assistance.editor`
- **Home `800 px` (15 direct controls):** Clipboard: `word.home.clipboard.paste`, `word.home.clipboard.cut`, `word.home.clipboard.copy`, `word.home.clipboard.format-painter`, `word.home.clipboard.office-clipboard`; Font: `word.home.font.font`; Paragraph: `word.home.paragraph.paragraph`; Styles: `word.home.styles.styles`, `word.home.styles.styles-stylespane`; Editing: `word.home.editing.editing`; Adobe Acrobat: `word.home.adobe-acrobat.adobe-acrobat`; Voice: `word.home.voice.dictate`; Sensitivity: `word.home.sensitivity.sensitivity`; Add-ins: `word.home.add-ins.add-ins`; Assistance: `word.home.assistance.editor`
- **Insert `1920 px` (29 direct controls):** Pages: `word.insert.pages.cover-page`, `word.insert.pages.blank-page`, `word.insert.pages.page-break`; Tables: `word.insert.tables.table`; Illustrations: `word.insert.illustrations.pictures`, `word.insert.illustrations.shapes`, `word.insert.illustrations.icons`, `word.insert.illustrations.3d-models`, `word.insert.illustrations.smartart`, `word.insert.illustrations.chart`, `word.insert.illustrations.screenshot`; Media: `word.insert.media.online-videos`; Links: `word.insert.links.link`, `word.insert.links.bookmark`, `word.insert.links.cross-reference`; Comments: `word.insert.comments.comment`; Header & Footer: `word.insert.header-footer.header`, `word.insert.header-footer.footer`, `word.insert.header-footer.page-number`; Text: `word.insert.text.text-box`, `word.insert.text.quick-parts`, `word.insert.text.wordart`, `word.insert.text.drop-cap`, `word.insert.text.signature-line`, `word.insert.text.date-time`, `word.insert.text.object`; Symbols: `word.insert.symbols.equation`, `word.insert.symbols.symbol`; eSignature: `word.insert.esignature.esignature-fields`
- **Insert `1024 px` (18 direct controls):** Pages: `word.insert.pages.pages`; Tables: `word.insert.tables.table`; Illustrations: `word.insert.illustrations.pictures`, `word.insert.illustrations.shapes`, `word.insert.illustrations.icons`, `word.insert.illustrations.3d-models`, `word.insert.illustrations.smartart`, `word.insert.illustrations.chart`, `word.insert.illustrations.screenshot`; Media: `word.insert.media.online-videos`; Links: `word.insert.links.links`; Comments: `word.insert.comments.comment`; Header & Footer: `word.insert.header-footer.header`, `word.insert.header-footer.footer`, `word.insert.header-footer.page-number`; Text: `word.insert.text.text`; Symbols: `word.insert.symbols.symbols`; eSignature: `word.insert.esignature.esignature-fields`

- **General scaling algorithm (`scripts/lib/ribbon_spec.py::solve_ribbon_layout`):** Compute available horizontal budget as `available = client_width - max(36, min(180, int(client_width * 0.15)))` (accounting for the `12 px` left margin and right-edge `shell.ribbonDisplay.button` breathing reserve). Start every group at its widest (`large`) variant. While `sum(widths) > available`, select the lowest-priority-number remaining width-reducing transition across all groups (tier 10: in-ribbon galleries collapse first; tier 20: secondary multi-control groups collapse right-to-left; tier 30: core editing/content groups compress to `medium`; tier 40: core editing/content groups collapse to dropdown; tier 50: add-in multi-control groups collapse; single-control groups have no step-down because collapsing saves zero width). Ties within a tier break strictly right-to-left (for example, at `1400 px` on Home, `Paragraph` compresses to `medium` before `Font`). **Group state versus control button variant:** group state (`large`, `medium`, `small`, `collapsed`) names the group's expansion level in the ribbon strip (a single-control group with no collapse transition stays in group state `large` even if its inner button changes layout variant), whereas button variant names the individual button's geometry (`42 x 76` vertical `large` button versus `63 x 24` horizontal `medium` button). This stateless solver matches Word `16.0.20625.20142` across all six captures (preserving `48 -> 46 -> 17 -> 15` direct controls on Home and `29 -> 18` on Insert) with one deliberate improvement: at `800 px`, Word keeps `Assistance` in group state `large` while changing its inner `Editor` button variant to `63 x 24` horizontal `medium` (widening the group from `58 px` to `79 px`); Rizonesoft Office forbids width-increasing transitions and keeps both group state `large` and button variant `42 x 76` vertical `large` (`58 px`, saving `21 px` while preserving all `15` direct controls).
- **Extreme narrow overflow and restoration:** When even all-collapsed groups exceed `available`, the solver moves rightmost groups one by one into a `24 px` right-edge overflow chevron (`RibbonTab -> OverflowChevron(Alt+Right) -> Menu(<group>)`) until `sum(visible_widths) + 24 <= available`, guaranteeing zero clipping and a keyboard route to every displaced command. Growing the window again re-runs the stateless solver from `large`, restoring every group and control automatically. Later apps (`§8` to `§12`) prove this algorithm on their own Home tab and amend it here if needed.

### Contextual tab sets and KeyTips

- **Contextual tab sets (`ContextualTabModel`):** All 16 Word `contextualTab` records in `design/inventory/word/ribbon.json` group into 13 contextual sets rendered with a `2 px` top colour band (`color.palette.app.*.accent`) and set label above the tab strip: Table Tools (`word.table-design`, `word.table-layout`), Picture Tools (`word.picture-format`), Drawing Tools (`word.shape-format`), Header & Footer Tools (`word.header-footer`), Equation Tools (`word.equation`), Chart Tools (`word.chart-design`, `word.format`), SmartArt Tools (`word.smartart-design`, `word.format-tabsmartarttoolsformat`), Graphics Tools (`word.graphics-format`), 3D Model Tools (`word.3d-model`), Outlining (`word.outlining`), Print Preview (`word.print-preview`), Background Removal (`word.background-removal`), and Immersive Reader (`word.immersive-reader`). Selecting a matching object appends its contextual set to `shell.tabrow.tabs` without stealing document focus; when selection loses its context, the contextual set disappears, focus remains in the document, and if a contextual tab was active the ribbon returns to the last active non-contextual tab (or `word.home` if none).
- **KeyTips (`KeyTipModel`):** Pressing `Alt` activates `shell.keytips.layer` (`0, 0, 1920 x 92`) and displays high-contrast badge overlays (`shell.keytips.autosave`, `shell.keytips.save`, `shell.keytips.undo`, `shell.keytips.redo`, `shell.keytips.documentTitle`, `shell.keytips.search`, `shell.keytips.account`, `shell.keytips.file`, `shell.keytips.comments`, `shell.keytips.editingMode`, `shell.keytips.share`) plus one- or two-character tab badges (for example `H` for `word.home`, `JT`/`JL` for Table Tools). Entering a tab displays group and control KeyTips; typing a multi-character prefix filters matching badges, an invalid continuation produces a non-destructive refusal with zero command invocations, and `Escape` steps back one layer at a time (clear prefix -> collapsed/overflow container -> tab -> root -> dismissed returning focus to the document). KeyTips targeting commands inside a collapsed group open that group's flyout and display its child badges; KeyTips targeting commands in Simplified or narrow overflow enter the overflow KeyTip layer and invoke the command directly, returning focus to the document.

### Classic versus Simplified Ribbon

Rizonesoft Office builds both Classic (three-row `100 px` `size.ribbonAreaHeight`) and Simplified (single-row `40 px` strip with a right-aligned `More commands` overflow button) modes from the start (owner decision 2026-10-20, `D02 T01 §2`), switched live via `shell.ribbonDisplay.button` (and persisted per app through `D03 T01 §13` without modifying the independent `ribbon_mode` visibility setting or `qat_visible` flag; verified in `RibbonLayoutPreferences`).

- **Derivation authority for apps without a reference Simplified capture:** Desktop Word build `16.0.20527.20150` / `16.0.20625.20142` has no `SingleLineRibbonToggle` (`design/inventory/REFERENCE.md`, D02 T01 §5), so `design/inventory/word/ribbon-simplified.json` does not exist. Under `AGENTS.md` Autonomy (recorded with reversal cost in `docs/phase-runs/2026-12-01-phase-2.md`, distinct from measured Word behaviour), `scripts/lib/ribbon_spec.py::derive_simplified_tab` deterministically derives each Word tab's Simplified layout from `design/inventory/word/ribbon.json`: up to `12` primary commands (`PRIMARY_ROW_BUDGET`, taking the first applicable control per group first, then remaining controls in inventory order) sit on the single `40 px` row, and every remaining applicable control sits in the `More commands` overflow menu grouped by its parent group in exact inventory order, guaranteeing every applicable command appears in `primary + overflow` **exactly once**. Apps with a reference Simplified capture (Outlook) cite `ribbon-simplified.json` in their own chapter (`§8` to `§12`).
- **Word tab coverage (all 11 main tabs + 16 contextual tabs cited from `design/inventory/word/ribbon.json`):** Main tabs `word.home`, `word.insert`, `word.draw`, `word.design`, `word.layout`, `word.references`, `word.mailings`, `word.review`, `word.view`, `word.developer`, `word.help`; contextual tabs `word.table-design`, `word.table-layout`, `word.picture-format`, `word.shape-format`, `word.header-footer`, `word.equation`, `word.chart-design`, `word.format`, `word.smartart-design`, `word.format-tabsmartarttoolsformat`, `word.graphics-format`, `word.3d-model`, `word.outlining`, `word.print-preview`, `word.background-removal`, `word.immersive-reader`.

### Command model, Undo/Redo history list and QAT pinning

- **Shared command state (`RibbonCommandRegistry`):** Every ribbon control, QAT button (`shell.qat.*`) and `Alt+Q` search result (`shell_layout.SearchFlyoutModel`) binds to a single `CommandState` keyed by stable command ID (`idMso` or record ID) carrying `enabled`, `checked` and `unavailable_reason`. When a command is unavailable (such as formatting in a read-only document), ribbon, QAT and `Alt+Q` search all present the identical `unavailable_reason` and record zero invocations on activation. Document shortcuts keep their document owner: `Ctrl+K` always resolves to `word.command.hyperlink` (`shell_layout.resolve_shortcut`).
- **Undo and Redo split-button history (`UndoRedoHistory`):** Word captures `shell.qat.undo` as a `splitButton` (`shell.qat.undo.dropdown`) and `shell.qat.redo` as a `button` labeled `Repeat` (`RedoOrRepeat`), whereas Excel captures `excel.shell.qat.redo` as a `splitButton`. In Rizonesoft Office, `shell.qat.redo`'s primary button preserves full Word semantics: after a repeatable edit it shows `Repeat` and repeats that action as a new undo unit; after an undo it shows `Redo` and reapplies the top redo entry; when neither is available it disables with `Nothing to redo or repeat`. As a deliberate product improvement (`docs/product-principles.md`), Rizonesoft Office upgrades `shell.qat.redo` across all six apps to include a multi-step Redo history split-button dropdown matching `shell.qat.undo`. Hovering `N` entries in either history dropdown previews the `N`-step document state without mutating the document or stacks; pressing `Escape` cancels the preview with both stacks intact; clicking or pressing `Enter` commits exactly those `N` entries; and any new edit after an undo clears the redo branch.
- **Quick Access Toolbar pinning (`QatPinStore`):** Any ribbon command can be pinned to or unpinned from `shell.titlebar.qat` via its context menu or `shell.qat.customize`. Pinned IDs persist in exact user order via `D03 T01 §13` (atomic temp-file-then-replace) and reload cleanly preserving the order of all surviving pins.

## Status bar

The status bar sits at the bottom edge of every Rizonesoft Office window (`shell.statusbar.bar`, `y=1010`, height `22 px` bound to `size.statusbarHeight`, `design/inventory/shell/chrome.json`). It pairs a document-state left zone (`shell.statusbar.leftZone`) with a view-and-zoom right zone (`shell.statusbar.rightZone`) and lets each user customise visible indicators per app through a right-click context menu (`shell.statusbar.customizeMenu`). This chapter specifies the shared frame, overflow policy, Word's complete 48-record status bar inventory (`design/inventory/word/statusbar.json`, `word.statusbar`, `word.statusbar.left`, `word.statusbar.right`, `word.statusbar.customize`), and the shared Zoom dialog (`word.view.zoom.zoom`); each later app's surface chapter (`§8` to `§12`) specifies its own status bar items, defaults and zoom range.

### Shared frame, zone reconciliation and narrow-window overflow

At the `fhd-100` reference profile (`1920 x 1032`), the shared shell baseline records `shell.statusbar.bar` (`0, 1010, 1920 x 22`), `shell.statusbar.leftZone` (`0, 1010, 1482 x 22`), `shell.statusbar.rightZone` (`1482, 1010, 438 x 22`), `shell.statusbar.displaySettings` (`1482, 1011, 82 x 21`), `shell.statusbar.viewSwitcher` (`1620, 1011, 120 x 21`), `shell.statusbar.zoomOut` (`1741, 1011, 18 x 21`), `shell.statusbar.zoomSlider` (`1759, 1011, 100 x 21`), `shell.statusbar.zoomIn` (`1859, 1011, 18 x 21`), `shell.statusbar.zoomPercent` (`1877, 1011, 43 x 21`), and `shell.statusbar.customizeMenu` (`1482, 400, 320 x 610`).

- **Reconciling `x=1482` vs Word `x=1441`:** In Word's measured capture (`design/inventory/word/statusbar.json`), `word.statusbar.right.display-settings` starts at `x=1441` (`114 px` wide) followed by `word.statusbar.right.focus` at `x=1555` (`62 px`), whereas the shared shell baseline starts `shell.statusbar.rightZone` at `x=1482` (`82 px` Display Settings without Focus). The shared frame therefore defines `rightZone` dynamically from the right edge (`x = window_w`) leftward by the sum of enabled right-zone item widths, while `leftZone` claims the remaining width up to `rightZone.x` with an `8 px` minimum gap between zones.
- **Overflow priority and fallback reachability (`scripts/lib/statusbar_spec.py::compute_statusbar_layout`):** When `leftZone` and `rightZone` items would collide on narrow windows (`1024 px`, `800 px`, `600 px`), items never overlap or clip mid-label. `word.statusbar.right.zoom-2` (Zoom percentage button) stays pinned at the right edge; optional right-zone items yield first in order (`Display Settings`, `Focus`, `Read Mode`, `Print Layout`, `Web Layout`, `Zoom Out`, `Zoom` slider, `Zoom In`), followed by left-zone indicators right-to-left (`Accessibility Checker`, `Macro Recording`, `Text Predictions`, `Language`, `Coauthoring Mode`, `Word Count`, `Page Number`). Every displaced item maps in `DISPLACED_FALLBACKS` to a concrete fallback route (`word.statusbar.right.display-settings` remains reachable via `Alt+Q` search `"Display Settings"` in `shell.titlebar.search` and Backstage Options Display `word.options.display` in `§5`; view buttons via the View ribbon tab and `Alt+Q`; zoom via `Ctrl+=`, `Ctrl+-`, `Ctrl+0` and `word.view.zoom.zoom`), while document `Ctrl+K` remains bound to `word.command.hyperlink`.

### Word visible status bar items (in inventory order)

Every blank-document `statusItem` in `design/inventory/word/statusbar.json` (24 items across `word.statusbar.left` and `word.statusbar.right`, captured under `D02 T01 §33` and `§39`) carries its exact `controlType`, live value, activation behaviour, reversal and unavailable reason:

| Inventory ID | Role | Bounds (`fhd-100`) | Action / live value / reversal |
| --- | --- | --- | --- |
| `word.statusbar.left.formatted-page-number` | `button` | `4, 1011, 52 x 21` | Formatted page; opens Go To (`§7`) |
| `word.statusbar.left.section` | `button` | `56, 1011, 64 x 21` | Section number; opens Go To (`§7`) |
| `word.statusbar.left.page-number` | `button` | `120, 1011, 71 x 21` | `Page X of Y`; opens Navigation (`§7`) |
| `word.statusbar.left.vertical-page-position` | `button` | `191, 1011, 60 x 21` | Vertical cursor position (`At X`) |
| `word.statusbar.left.line-number` | `button` | `251, 1011, 47 x 21` | Line number; opens Go To (`§7`) |
| `word.statusbar.left.column` | `button` | `298, 1011, 66 x 21` | Column number; opens Go To (`§7`) |
| `word.statusbar.left.word-count` | `label` | `367, 1011, 57 x 21` | Live count; opens Word Count (`§7`) |
| `word.statusbar.left.character-count-with-spaces` | `button` | `424, 1011, 75 x 21` | Char count; opens Word Count (`§7`) |
| `word.statusbar.left.coauthoring-mode` | `button` | `502, 1011, 32 x 21` | Lock/sync; disabled on local files |
| `word.statusbar.left.language` | `button` | `537, 1011, 132 x 21` | Proofing lang; opens Language (`§7`) |
| `word.statusbar.left.track-changes` | `button` | `672, 1011, 110 x 21` | Track Changes On/Off toggle (`§7`) |
| `word.statusbar.left.text-predictions` | `button` | `782, 1011, 116 x 21` | On/Off; toggles Text Predictions |
| `word.statusbar.left.overtype` | `button` | `901, 1011, 43 x 21` | Insert / Overtype mode toggle |
| `word.statusbar.left.macro-recording` | `button` | `944, 1011, 32 x 21` | Record Macro; disabled if locked |
| `word.statusbar.left.accessibility-checker` | `button` | `976, 1011, 159 x 21` | Live status; opens Accessibility |
| `word.statusbar.right.display-settings` | `button` | `1441, 1011, 114 x 21` | Display Settings; yields 1st |
| `word.statusbar.right.focus` | `button` | `1555, 1011, 62 x 21` | Toggles Focus mode; `Esc` exits |
| `word.statusbar.right.read-mode` | `button` | `1620, 1011, 40 x 21` | Read Mode; `Esc`/Print reverses |
| `word.statusbar.right.print-layout` | `button` | `1660, 1011, 40 x 21` | Print Layout (default view, `§7`) |
| `word.statusbar.right.web-layout` | `button` | `1700, 1011, 40 x 21` | Web Layout; Print Layout reverses |
| `word.statusbar.right.zoom-out` | `button` | `1741, 1011, 18 x 21` | Zoom -10 pts (`word.shortcut.zoom-out`) |
| `word.statusbar.right.zoom` | `slider` | `1759, 1011, 100 x 21` | Slider 10% to 500%, 100% detent |
| `word.statusbar.right.zoom-in` | `button` | `1859, 1011, 18 x 21` | Zoom +10 pts (`word.shortcut.zoom-in`) |
| `word.statusbar.right.zoom-2` | `button` | `1877, 1011, 43 x 21` | Live `%`; opens `word.view.zoom.zoom` |

- **View selection and reversal:** `word.statusbar.right.read-mode`, `word.statusbar.right.print-layout` and `word.statusbar.right.web-layout` form a mutually exclusive radio-like view group; selecting Read Mode or Web Layout highlights that button and clicking Print Layout (or pressing `Escape` in Read Mode / Focus) reverses back to Print Layout.
- **Unavailable actions:** Items whose command is unavailable in the current state (such as `word.statusbar.left.coauthoring-mode` routing to `shell.titlebar.autosave` on a local file or `word.statusbar.left.macro-recording` in Protected View) stay readable as status indicators with a tooltip naming why the action is disabled rather than failing silently, and `Alt+Q` fallback results evaluate the same availability predicate at open and activation time.

### Customize Status Bar menu (`word.statusbar.customize`) and persistence

Right-clicking `word.statusbar` or focusing the status bar via `F6` (`word.shortcut.next-pane`) and pressing `Shift+F10` or the Context Menu key opens `word.statusbar.customize` (`itemCount: 28`, 8 separator-divided groups matching `scripts/lib/word_statusbar.py::MENU`). Each row displays the item's label on the left, its checkmark on the far left, and its live document value on the right (where applicable). Pressing `Space` or `Enter` toggles the checkmark immediately without closing the menu so multiple items can be toggled in one visit; pressing `Escape` closes the menu and returns keyboard focus to the prior status bar control or document.

Per owner decision 48 (`todo/02-interface/TODO-01-parity-inventory.md`, `D02 T01 §39`), Word's factory defaults are not recorded; **Rizonesoft Office sets its own startup defaults** to the 15 `checked` items in the table below (matching the captured profile in `design/inventory/word/statusbar.json`), while `D02 T01 §39` captures the placement and control types of the remaining unticked blank-document items and `D02 T01 §46` captures document-state conditional indicators. Preferences persist per user and per app through `D03 T01 §13` using atomic temp-file-then-replace writes (`scripts/lib/statusbar_spec.py::StatusBarPreferences`), read back on startup so every toggle survives restart and toggling back restores the prior bar display.

| Menu item ID | Captured | Affected control / condition |
| --- | --- | --- |
| `word.statusbar.customize.formatted-page-number` | `unchecked` | `word.statusbar.left.formatted-page-number` |
| `word.statusbar.customize.section` | `unchecked` | `word.statusbar.left.section` |
| `word.statusbar.customize.page-number` | `checked` | `word.statusbar.left.page-number` |
| `word.statusbar.customize.vertical-page-position` | `unchecked` | `word.statusbar.left.vertical-page-position` |
| `word.statusbar.customize.line-number` | `unchecked` | `word.statusbar.left.line-number` |
| `word.statusbar.customize.column` | `unchecked` | `word.statusbar.left.column` |
| `word.statusbar.customize.word-count` | `checked` | `word.statusbar.left.word-count` |
| `word.statusbar.customize.character-count-with-spaces` | `unchecked` | `word.statusbar.left.character-count-with-spaces` |
| `word.statusbar.customize.coauthoring-mode` | `checked` | `word.statusbar.left.coauthoring-mode` |
| `word.statusbar.customize.spelling-and-grammar-check` | `checked` | Conditional: proofing icon (`D02 T01 §46`) |
| `word.statusbar.customize.language` | `checked` | `word.statusbar.left.language` |
| `word.statusbar.customize.label` | `unchecked` | Conditional: sensitivity label (`D02 T01 §46`) |
| `word.statusbar.customize.signatures` | `checked` | Conditional: signed doc only (`D02 T01 §47`) |
| `word.statusbar.customize.information-management-policy` | `unchecked` | Conditional: IRM policy (`D02 T01 §46`) |
| `word.statusbar.customize.permissions` | `unchecked` | Conditional: restricted perms (`D02 T01 §46`) |
| `word.statusbar.customize.track-changes` | `unchecked` | `word.statusbar.left.track-changes` |
| `word.statusbar.customize.text-predictions` | `checked` | `word.statusbar.left.text-predictions` |
| `word.statusbar.customize.caps-lock` | `unchecked` | Conditional: Caps Lock on (`D02 T01 §46`) |
| `word.statusbar.customize.overtype` | `unchecked` | `word.statusbar.left.overtype` |
| `word.statusbar.customize.selection-mode` | `unchecked` | Conditional: Extend Selection (`D02 T01 §46`) |
| `word.statusbar.customize.macro-recording` | `checked` | `word.statusbar.left.macro-recording` |
| `word.statusbar.customize.accessibility-checker` | `checked` | `word.statusbar.left.accessibility-checker` |
| `word.statusbar.customize.upload-status` | `checked` | Conditional: cloud upload (`D02 T01 §46`) |
| `word.statusbar.customize.document-updates-available` | `checked` | Conditional: peer updates (`D02 T01 §46`) |
| `word.statusbar.customize.focus` | `checked` | `word.statusbar.right.focus` |
| `word.statusbar.customize.view-shortcuts` | `checked` | 3 buttons: Read, Print, Web Layout |
| `word.statusbar.customize.zoom-slider` | `checked` | 3 controls: Zoom Out, Zoom slider, Zoom In |
| `word.statusbar.customize.zoom` | `checked` | `word.statusbar.right.zoom-2` |

### Zoom slider, percentage button and shared Zoom dialog (`word.view.zoom.zoom`)

- **Word range and stepping (`10%` to `500%`):** Word supports integer zoom from `10` to `500` percent (`scripts/lib/statusbar_spec.py::ZoomController`). `word.statusbar.right.zoom-out` (`word.shortcut.zoom-out`, `Ctrl+-`) and `word.statusbar.right.zoom-in` (`word.shortcut.zoom-in`, `Ctrl+=`) step by `10` percentage points and clamp at `10%` and `500%`. `word.statusbar.right.zoom` (`slider`) maps `10%` at left, a `100%` center detent (`98%` to `102%` snaps to `100%`), and `500%` at right. `word.shortcut.zoom100` (`Ctrl+0`) and `word.view.zoom.100` reset directly to `100%`, and `word.shortcut.document.zoom-with-the-mouse-wheel` (`Ctrl+Wheel`) zooms smoothly within `10%..500%`. Each later app's surface chapter (`§8` to `§12`) states its own zoom range and presets.
- **Shared Zoom dialog (`word.view.zoom.zoom`):** Clicking `word.statusbar.right.zoom-2` (percentage `button`) or the ribbon's View > Zoom (`word.view.zoom.zoom`, alongside `word.view.zoom.one-page`, `word.view.zoom.multiple-pages`, `word.view.zoom.page-width`) opens the same modal Zoom dialog seeded with the active document's current zoom percentage when the active view is Print Layout, Web Layout or Draft (in Read Mode, `word.view.zoom.zoom` is disabled with an inline/tooltip explanation). The dialog offers presets (`200%`, `100%`, `75%`), fit modes (`Page width`, `Text width`, `Whole page`, `Many pages` via `apply_dialog_fit_mode`), and a custom `Percent` spin/edit box validated to whole integers `10..500`: malformed (`125%%`), huge, out-of-range or non-numeric entries show an inline validation error without closing the dialog. Pressing `OK` applies the chosen zoom or fit mode and immediately synchronizes the document canvas, `word.statusbar.right.zoom` slider, and `word.statusbar.right.zoom-2` button label; pressing `Cancel` or `Escape` closes the dialog leaving the active document zoom and fit mode unchanged.


## Backstage

Backstage (the File tab, `shell.tabrow.file`, `Alt+F`) hosts the product-wide document lifecycle: Home, New, Open, Info, Save, Save As, Print, Share, Export, Close, Account and Options. The shared frame is measured from `design/inventory/shell/chrome.json` (`shell.backstage.*`) and Word's 295 captured Backstage records (`design/inventory/word/backstage.json`, D02 T01 §6), 1,363 state-capture records across 8 document states (`design/inventory/word/backstage-states.json`, D02 T01 §36, §47), and 429 Options records (`design/inventory/word/options.json`, D02 T01 §31). Each later app's surface chapter (`§8` to `§12`) cites its own per-app Backstage additions, Print/Export variants and Options categories; `§14` confirms all six apps.

### Frame and navigation

The Backstage view covers the full client window rather than opening a modal File dialog (`scripts/lib/backstage_spec.py::compute_backstage_frame`). At `1920 x 1032` (`fhd-100`), `shell.backstage.frame` (`0, 0, 1920 x 1032`) hosts `shell.backstage.titlebar` (`42, 0, 939 x 48`, height `size.titlebarHeight` `48 px`), the left navigation rail `shell.backstage.navBar` (`0, 48, 160 x 984`, width `size.backstageNavWidth` `160 px`) containing `shell.backstage.navList` (`listBox`, `0, 48, 160 x 984`) and the top back button `shell.backstage.back` (`button`, `0, 48, 160 x 45`), and `shell.backstage.contentPane` (`160, 48, 1760 x 984`).

| Shell / Word ID | Kind / Type | KeyTip | Bounds (`fhd-100`) | Role / Owner |
| --------------- | ----------- | ------ | ------------------ | ------------ |
| `shell.backstage.frame` | `region` | none | `0, 0, 1920 x 1032` | Full-window Backstage container (`§5`) |
| `shell.backstage.titlebar` | `region` | none | `42, 0, 939 x 48` | Title bar (`size.titlebarHeight`, `§3`) |
| `shell.backstage.navBar` | `region` | none | `0, 48, 160 x 984` | Left rail (`size.backstageNavWidth`) |
| `shell.backstage.navList` | `listBox` | none | `0, 48, 160 x 984` | Vertical navigation list (`§5`) |
| `shell.backstage.back` | `button` | `Esc` | `0, 48, 160 x 45` | Close Backstage; restore focus (`§5`) |
| `shell.backstage.contentPane` | `region` | none | `160, 48, 1760 x 984` | Active page content (`window_w - nav_w`) |
| `word.backstage.home` | `backstagePage` | `H` | `0, 93, 160 x 40` | Home page (21 records) |
| `word.backstage.new` | `backstagePage` | `N` | `0, 133, 160 x 40` | New document & templates (6 records) |
| `word.backstage.open` | `backstagePage` | `O` | `0, 173, 160 x 40` | Open & recent locations (12 records) |
| `word.backstage.info` | `backstagePage` | `I` | `0, 229, 160 x 40` | Info, protection & properties (41) |
| `word.backstage.save` | `backstagePage` | `S` | `0, 269, 160 x 40` | Save active doc / route Save As (1) |
| `word.backstage.save-as` | `backstagePage` | `A` | `0, 309, 160 x 40` | Save As folder & format picker (39) |
| `word.backstage.print` | `backstagePage` | `P` | `0, 405, 160 x 40` | Print settings & preview (60 records) |
| `word.backstage.share` | `backstagePage` | `Z` | `0, 445, 160 x 40` | Share & email handoff (32 records) |
| `word.backstage.export` | `backstagePage` | `E` | `0, 541, 160 x 40` | PDF/XPS & Change File Type (20) |
| `word.backstage.close` | `button` | `C` | `0, 581, 160 x 40` | Close active document (1 record) |
| `word.backstage.account` | `backstagePage` | `D` | `0, 936, 160 x 40` | Account, theme & product info (61) |
| `word.backstage.options` | `button` | `T` | `0, 976, 160 x 40` | Opens modal Options dialog (1 record) |

- **Narrow-window navigation collapse:** Below `800 px` window width, `shell.backstage.navBar` collapses from `160 px` to a `48 px` icon-only rail with tooltips and vertical scroll so `shell.backstage.contentPane` keeps at least `552 px` at `600 px`, and every navigation item down to the last entry (`word.backstage.options`) remains keyboard- and pointer-reachable.
- **Keyboard routes, focus restoration and shortcuts (`scripts/lib/backstage_spec.py::BackstageNavigator`):** Clicking `shell.tabrow.file` or pressing `Alt+F` opens Backstage on Home (or Info when opened from an existing saved document via `Alt+F, I`) and records the originating focus target. Each KeyTip (`H`, `N`, `O`, `I`, `S`, `A`, `P`, `Z`, `E`, `C`, `D`, `T`) switches to or invokes its page/action. Pressing `Esc` inside a nested modal (Options, Save As overwrite prompt, Delete All Unsaved Documents confirmation, Printer Properties, Page Setup) closes only that nested modal and restores focus to its Backstage trigger; pressing `Esc` or activating `shell.backstage.back` from Backstage returns to the document and restores focus to the originating control. Captured shortcuts route deterministically: `word.shortcut.open-using-backstage` (`Ctrl+O`) opens Backstage Open; `word.shortcut.open` (`Ctrl+F12`) opens the OS file picker directly; `word.shortcut.new-default` (`Ctrl+N`) creates a blank document immediately; `word.shortcut.save` (`Ctrl+S`) runs Save; `word.shortcut.save-as` (`F12`) opens the Save As dialog; `word.shortcut.print` (`Ctrl+P`) opens Backstage Print; `word.shortcut.doc-close` (`Ctrl+W`) runs Close; `Alt+Q` (`shell.titlebar.search`) evaluates the same live availability and refusal predicate as Backstage actions; and document `Ctrl+K` remains bound to `word.shortcut.hyperlink` (`word.command.hyperlink`). Later apps (`§8` to `§12`) register app-specific Backstage pages (such as Outlook's `Open & Export` or `Manage Rules`) between `Export` and `Close` without changing the shared frame or top-level KeyTips.

### Home, New and Open

Home (`word.backstage.home`), New (`word.backstage.new`) and Open (`word.backstage.open`) provide document creation, template browsing, and file reopening (`scripts/lib/backstage_spec.py::HomeNewOpenModel`) rather than falling back to a bare OS file dialog.

- **Home (`word.backstage.home`, 21 records):** Contains `word.backstage.home.new` (`word.backstage.home.new.new`, `more-templates`, `templates` listBox) and `word.backstage.home.open` (`recent`, `favorites`, `shared-with-me`, `search-for-a-file`, `recent-2` listBox, `more-documents`). **Copilot drafting disposition (separate from Decision 48):** Word's 9 captured Copilot prompt controls (`word.backstage.home.draft-with-copilot-create-prompt`, `add-content`, `dictation`, `create` [disabled at rest], `draft-a-training-manual`, `draft-a-report`, `draft-a-research-proposal`, `draft-a-standard-operating-procedure`, `draft-a-contract`) are vendor-locked Microsoft Copilot UI and are omitted in Rizonesoft Office, replaced by the clean Start/Templates header showing Blank Document and pinned templates; any future optional AI drafting feature is owned by a separate domain outside Backstage.
- **New (`word.backstage.new`, 6 records):** Contains `word.backstage.new.new` (`search-for-online-templates`, `start-searching`, `suggested-searches` listBox) plus the Blank Document card and local/online template gallery. Activating Blank Document or any local template creates an untitled dirty-false document immediately. When online templates are unreachable (offline or remote error), New displays local/bundled templates with a non-blocking offline banner and a Retry action rather than failing blank.
- **Open (`word.backstage.open`, 12 records):** Left places list `word.backstage.open.open` (`recent`, `shared-with-me`, `onedrive`, `show-more`, `this-pc`, `add-a-place`, `browse`) pairs with `word.backstage.open.recent-documents` (`search-for-a-file`) and `word.backstage.open.recover-unsaved-documents`. Activating `browse` opens the OS file picker; cancelling the picker leaves Backstage Open active with no error and no document change. Connected places (`onedrive`, `shared-with-me`, `add-a-place`) surface partial or failed remote fetches with an inline retry action while keeping local Recent/This PC usable.
- **List actions, sort, search and persistence:** Recent lists support sorting by `name` (ascending/descending) and `date-modified` (newest first), with pinned entries always grouped above unpinned entries. **Pin / Unpin** toggles pin state; **Remove from list** removes the entry from Recent/Pinned without deleting the file on disk; **Open file location** opens the parent folder in the OS file manager with the file selected, or refuses with an inline notice naming the missing path if the file was moved or deleted; **Activate missing file** refuses with an inline notice offering Remove from list or Browse; **Search** filters case-insensitively across title and path, showing explicit empty-list (first-time user) and no-match states. Pin, unpin and remove-from-list persist atomically via temp-file-then-replace (owned by `D03 T01 §13`) and survive application restart.

### Info, Save, Save As, Share and Close

Info (`word.backstage.info`, 41 records), Save (`word.backstage.save`, 1), Save As (`word.backstage.save-as`, 39), Share (`word.backstage.share`, 32) and Close (`word.backstage.close`, 1) govern document state, persistence, protection and collaboration (`scripts/lib/backstage_spec.py::DocumentLifecycleModel`).

| Document state (`backstage-states.json`) | Key Backstage override / alert | Disabled nav / actions |
| ---------------------------------------- | ------------------------------ | ---------------------- |
| `saved` | `location-information-2` (`upload`, `share`, `copy-path`) | None (`save` is a direct button) |
| `read-only` | `alert-read-only-document` with Save As action | In-place Save routes to Save As |
| `read-only-recommended` | Protect Document alert explaining read-only | In-place Save warns / routes Save As |
| `final` | Protect Document `Marked as Final` (`Edit Anyway`) | `save`, `page-setup` disabled |
| `compatibility` | `alert-compatibility-mode` (`Convert` / `UpgradeDocument`) | None |
| `personal-information-removed` | Info alert allowing personal info on save | None |
| `protected-view` | `alert-protected-view` on Info and Print | `save-as`, `share`, `export`, `print.print.*` |
| `signed` | `GroupSignatures` (`View Signatures`) on Info | `save`, Print settings |

- **Info (`word.backstage.info`, 41 records):**
  - **Properties (`word.backstage.info.properties`):** `title`, `tags`, `comments`, and `author` (`verify-names`, `browse-address-book`) are editable and mark the document dirty; `size`, `pages`, `words`, `total-editing-time`, and `last-modified-by` (`last-modified-by`, `verify-names`, `browse-address-book` disabled at rest) are read-only computed fields; `show-all-properties` expands extended metadata.
  - **Protect Document (`word.backstage.info.protect-document.protect-document`):** `always-open-read-only`, `encrypt-with-password`, `restrict-editing`, `restrict-access`, `add-a-digital-signature` (certificate signing owned by `§7` / `D03 T01 §13`), and `mark-as-final`. Marking a document Final sets read-only lock and disables `word.backstage.save`; activating `Edit Anyway` reverses the Final state and re-enables editing and `Save`.
  - **Inspect Document (`word.backstage.info.inspect-document.check-for-issues`):** `inspect-document` reports hidden metadata/comments/revisions and removes only user-selected categories; `check-accessibility` opens Accessibility Checker (`word.review.accessibility.check-accessibility.check-accessibility`); `check-compatibility` reports legacy-format issues.
  - **Version History (`word.backstage.info.version-history.version-history`):** Disabled with explanation on unsaved documents; on saved/cloud documents lists prior snapshots and restoring a version preserves current unsaved work (prompting to save or open as a comparison copy before replacing).
  - **Manage Document (`word.backstage.info.manage-document.manage-document` and `manage-document-2`):** `recover-unsaved-documents` lists auto-recovered drafts (or an explicit empty state when none exist) and opens a selected recovery copy without deleting other recovery copies. `delete-all-unsaved-documents` requires a separate explicit destructive confirmation dialog: cancelling preserves every recovery copy intact, and only explicit confirmation deletes all recovery copies.
- **Protected View policy enforcement (`design/SPEC.md` Shell alignment):** Dismissing the shell's Protected View banner (`shell.region.messageBar`) never enables editing. Both Info's `Enable Editing` (`word.backstage.states.protected-view.info.alert-protected-view`) and Print's `Enable Printing` (`word.backstage.states.protected-view.print.alert-protected-view`) consult the document-level Protected View policy even after banner dismissal: policy-allowed documents transition cleanly, whereas policy-blocked documents refuse with a visible policy reason naming why activation is blocked. `Enable Printing` unlocks printing only and never grants editing permission or unlocks `save-as`, `share` or `export`.
- **Save, Save As and Close refusal paths:**
  - **Save (`word.backstage.save`):** On an unsaved document routes to Save As; on a read-only file or read-only directory refuses in-place overwrite and prompts Save As to a writable path; on disk-full, locked-file or OS I/O error reports the exact error, leaves the document open and dirty, preserves the previous on-disk file intact, and permits retry; disabled in `final`, `protected-view` and `signed`.
  - **Save As (`word.backstage.save-as`, 39 records):** `saving-features` (`recent`, `onedrive`, `show-more`, `share`, `copy-link` [disabled unsaved], `this-pc`, `add-a-place`, `browse`), `pick-a-folder` (`navigate-up` [disabled at root], `enter-file-name-here`, `save-as-type` with all 17 captured formats from `.docx`/`.docm`/`.doc`/`.dotx`/`.dotm`/`.dot`/`.pdf`/`.xps`/`.mht`/`.htm`/`.rtf`/`.txt`/`.xml`/`.odt`, `sensitivity` [disabled when no policy], `save` [disabled while filename empty], `learn-more`, `more-options`, `new-folder`), `sort-by-name-sorted-ascending`, `sort-by-date-modified`, and `items`. Empty or invalid filenames are refused inline before I/O; colliding target paths prompt explicit Replace / Cancel confirmation (Cancel aborts with no overwrite); lossy formats (`.txt`, `.rtf`, `.doc`, `.odt`) show a format-loss warning before write; the active document path and clean state update **only after** confirmed write success.
  - **Close (`word.backstage.close`):** Clean documents close immediately. Modified documents show a 3-choice prompt (`Save`, `Don't Save`, `Cancel`): `Cancel` aborts close and returns focus to the document; `Don't Save` discards unsaved edits and closes; `Save` waits for confirmed write success, so any write failure (disk full, locked file, read-only) or cancelled Save As keeps the document open and dirty, preserves the previous file, and permits retry.
- **Share (`word.backstage.share`, 32 records):** Reconciles with `shell.tabrow.share`, `shell.tabrow.share.copy-link` and `shell.tabrow.share.manage-access`. `share-with-people` (`save-to-cloud`) and `create-pdf-and-share-link` require a signed-in cloud-backed document (refusing local or signed-out documents with an inline explanation offering Save to Cloud or Email attachment). `email` (`send-as-attachment`, `send-a-link` [disabled on local files], `create-pdf-and-share-via-outlook`, `send-as-pdf`, `send-as-xps`) hands off the chosen representation to Rizonesoft Mail (`§12`) or the OS mail client, surfacing cancel or provider-failure states cleanly without losing document state; `send-as-internet-fax` and `present-online` (`service-agreement`, `present-online`) are dispositioned as unsupported legacy cloud services with a clear notice pointing to PDF export or local screen-sharing. Granted links can be revoked through `shell.tabrow.share.manage-access`.

### Print

The Print page (`word.backstage.print`, 60 records; `scripts/lib/backstage_spec.py::PrintAndExportModel`) combines a `250 px` settings column (`word.backstage.print.print`, `200, 106, 250 x 924`) with a live `1407 px` preview pane (`word.backstage.print.print-preview`, `511, 106, 1407 x 924`).

- **Word Print controls:** Primary `word.backstage.print.print.print` (`82 x 86`), `copies` (`spinner`), `printer.which-printer` (`dropdown`), `printer-properties` (`button`), and `settings` (`print-what` with 12 choices including `print-all-pages`, `print-selection` [disabled when selection empty], `print-current-page`, `custom-print`, `document-info`, `list-of-markup`, `styles`, `autotext-entries`, `key-assignments`, `print-markup`, `only-print-odd-pages`, `only-print-even-pages`; `pages` editBox; `two-sided-printing` [4 choices]; `collation` [2]; `orientation` [Portrait/Landscape]; `page-size`; `margins` [7 choices]; `pages-per-sheet` [7 choices]; `page-setup` button). Preview controls: `previous-page`, `current-page`, `next-page`, `75%` zoom button, `zoom-out`, `zoom-in`, `zoom-to-page`.
- **Validation, preview and job agreement:** `copies < 1` or non-integer values are refused inline; invalid page ranges (`"5-2"`, `"0"`, `"abc"`, or pages exceeding `total_pages`) are refused inline; missing or offline printers disable Print with a status message; Protected View disables `word.backstage.print.print.*` behind `alert-protected-view` until explicit `Enable Printing` (subject to document-level policy). `previous-page` is disabled on page 1 and `next-page` on the last page; `current-page` clamps/rejects out-of-range jumps; preview zoom updates between `10%` and `500%` and `zoom-to-page` fits one page. Every accepted setting change (page range, orientation, copies, duplex, collation, margins, pages-per-sheet) immediately updates the preview metadata and submits the exact matching print job payload.
- **Per-app Print variation boundary (`§8` to `§12`):** The shared Print frame, `copies`, `printer` selector, `printer-properties`, and `print-preview` navigation/zoom remain identical across all six apps. Each later app's surface chapter varies only the `settings` group (`word.backstage.print.print.settings` counterpart): Grid (`§8`) adds active sheets / entire workbook / print area / fit-to-pages scaling; Stage (`§9`) adds slides / handouts / notes / outline and colour mode; Flow (`§10`) adds tiled pages and drawing scale; Plan (`§11`) adds Gantt timescale date range; Mail (`§12`) adds memo / table print styles.

### Export

The Export page (`word.backstage.export`, 20 records; `scripts/lib/backstage_spec.py::PrintAndExportModel`) provides `word.backstage.export.publishing-features` with two tasks:

- **Create PDF/XPS Document (`create-pdf-xps-document`, `create-a-pdf-xps-document`, `create-pdf-or-xps`, `create-pdf-xps`):** Prompts for destination path and format (`.pdf` or `.xps`), refuses overwrite without explicit confirmation, handles cancel and I/O write failure cleanly, writes the chosen output format, and **keeps the original source document active** with its original path and format unchanged.
- **Change File Type (`change-file-type`, `document-file-types`, `other-file-types`, `save-as`):** Offers Word's fixed format cards (`document-docx`, `word-97-2003-document-doc`, `opendocument-text-odt`, `template-dotx`, `plain-text-txt`, `rich-text-format-rtf`, `single-file-web-page-mht-mhtml`, `save-as-another-file-type`). Choosing a type and clicking `save-as` routes through Save As validation (destination, overwrite prompt, format-loss warning, write failure) and switches the active document path/format only after confirmed write success.
- **Per-app Export variation boundary (`§8` to `§12`):** Shared PDF/XPS export stays in `publishing-features`; each later app (`§8` to `§12`) varies its Change File Type formats and app-specific export tasks (e.g. Grid `.xlsx`/`.csv`/`.ods`, Stage `.pptx`/video/handouts, Flow `.vsdx`/`.svg`, Plan `.mpp`/`.xml`, Mail `.eml`/`.mbox`).

### Account

The Account page (`word.backstage.account`, 61 records; `scripts/lib/backstage_spec.py::AccountAndOptionsStore`) pairs theme and local profile preferences with Rizonesoft Office product information.

- **Theme selector (`word.backstage.account.office-theme.office-theme`):** Exposes all five captured choices (`use-system-setting`, `colorful`, `dark-gray`, `black`, `white`), reads and writes the exact same persisted preference store (`D03 T01 §13`) as `word.options.general.personalize-your-copy-of-microsoft-office.office-theme`, and resolves live tokens through `D02 T02 §1`'s `resolve_theme_preference`.
- **Shell account flyout (`shell.titlebar.account`) and Account control dispositions:** Clicking `shell.titlebar.account` opens the account flyout showing the active profile when signed in (with `Switch account`, `Sign out`, and `Account settings` linking to `word.backstage.account`) or a `Sign in` / `Local profile` prompt when signed out (never an unlinked stub). Product controls disposition every captured `word.backstage.account.*` group:
  - `user-information`, `the-signed-in-account` (`change-photo`, `about-me`, `sign-out`, `switch-account`): local/connected profile actions when a cloud provider is configured, or local-only profile card when signed out.
  - `account-privacy` (`manage-settings`): opens local telemetry/privacy preferences (Rizonesoft Office defaults to zero telemetry; owned by `D03 T01 §13`).
  - `office-background` (15 decorative header patterns `no-background`..`underwater`): optional decorative chrome texture defaulting to `no-background` (`§3` / `D03 T01 §13`).
  - `connected-services` (`add-a-service`: `storage`, `other-sites`, `office-store`): maps `storage` and `other-sites` to open storage connectors (WebDAV/Nextcloud/OneDrive, `D03 T01 §13`); `office-store` is replaced by the open extension directory (`get-add-ins`).
  - `product-information`, `about-word`, `what-s-new`: displays Rizonesoft Write version, build hash, GPL-3.0-or-later licence, `THIRD-PARTY-NOTICES.md`, and local changelog.
  - `subscription-product-for-the-signed-in-account` (`manage-account`, `switch-license`, `update-license`): `replaced-by-product` (decision 48, `D02 T01 §37`); Rizonesoft Office is free and open-source with no paid licence activation.
  - `microsoft-365-and-office-updates` (`update-options`: `update-now`, `disable-updates`, `view-updates`, `about-updates`): `replaced-by-product` (decision 48) with Rizonesoft Office's open release-channel updater (`D03 T01 §13`).

### Options

Activating `word.backstage.options` (`T`), or routing from a displaced status-bar item such as `Display Settings` (`word.options.display`, `§6`), opens the shared modal Options dialog (`word.options`, `824 x 646`, `word.options.ok` at `656, 611, 75 x 24`, `word.options.cancel` at `740, 611, 75 x 24`; `scripts/lib/backstage_spec.py::AccountAndOptionsStore`).

| Word Options category (`word.options.*`) | Bounds (`fhd-100`) | Settings | Owner chapter / consumer |
| ---------------------------------------- | ------------------ | -------- | ------------------------ |
| `word.options.general` | `10, 12, 139 x 27` | 17 | `§1` (Theme), `§3` (UI/Start), `D03 T01 §13` |
| `word.options.display` | `10, 39, 139 x 27` | 16 | `§6` (Display Settings route), `§7` (Write) |
| `word.options.proofing` | `10, 66, 139 x 27` | 22 | `§7` (Write proofing & AutoCorrect) |
| `word.options.save` | `10, 93, 139 x 27` | 22 | `§3` (AutoSave), `§5` (Save defaults), `D03 T01 §13` |
| `word.options.language` | `10, 120, 139 x 27` | 12 | `§7` (Proofing language), `D03 T01 §13` |
| `word.options.accessibility` | `10, 147, 139 x 27` | 11 | `§13` (Accessibility), `§1` (High contrast) |
| `word.options.advanced` | `10, 174, 139 x 37` | 112 | `§7` (Write editing/display/print/compat) |
| `word.options.customize-ribbon` | `10, 211, 139 x 27` | 16 | `§4` (Ribbon customisation) |
| `word.options.quick-access-toolbar` | `10, 238, 139 x 37` | 15 | `§3` & `§4` (QAT pinning) |
| `word.options.add-ins` | `10, 275, 139 x 27` | 8 | `D03 T01 §13` (Extension manager) |
| `word.options.trust-center` | `10, 302, 139 x 27` | 2 | `§3` & `§5` (Protected View & security) |

- **253 captured settings coverage:** All 253 `setting` records across Word's 11 `dialogTab` categories (`17 + 16 + 22 + 22 + 12 + 11 + 112 + 16 + 15 + 8 + 2 = 253`, plus 43 `group` headings, 119 `menuItem` choices, 11 `dialogTab` entries, `word.options`, `word.options.ok`, and `word.options.cancel` = 429 records) are owned by the chapters in the table above and stored through `D03 T01 §13`'s settings service.
- **Transactional commit, rollback and cross-entry theme sync:** Opening Options snapshots the persisted store into a staging buffer across all visited tabs. Pressing `word.options.ok` writes the staged changes atomically via temp-file-then-replace; if the write fails (read-only/disk-full), Options stays open with an error notice and preserves the previously persisted store intact. Pressing `word.options.cancel` or `Esc` discards every staged edit across every visited tab and restores focus to the opener. Changing `word.options.general.personalize-your-copy-of-microsoft-office.office-theme` and pressing `OK` immediately updates `word.backstage.account.office-theme.office-theme` (and vice versa), and reopening either selector after restart reads back the same saved choice for all five theme values.
- **App category extension contract (`§8` to `§12`):** Every app inherits the shared frame (`word.options` geometry, `OK`/`Cancel` transaction, and shared categories `General`, `Save`, `Language`, `Accessibility`, `Advanced`, `Customize Ribbon`, `Quick Access Toolbar`, `Add-ins`, `Trust Center`) and registers its app-specific categories in order via `AccountAndOptionsStore.register_app_categories(app, categories)` (for example Grid's `Formulas` and `Data` in `§8`, or Mail's `Mail`, `Calendar`, `People` and `Tasks` in `§12`).

## Accessibility

Every Rizonesoft Office application meets WCAG 2.2 Level AA across keyboard operation, screen-reader semantics, Windows forced colours (`High contrast`) and DPI/text scaling (`100%`, `150%`, `200%`). All accessibility invariants are validated by `scripts/check-accessibility-spec.py` and exercised in `scripts/tests/test_accessibility_spec.py`.

### WCAG 2.2 AA compliance matrix

| SC | Shell / Write behaviour | Test procedure | Pass condition |
| --- | --- | --- | --- |
| `1.1.1` | Icon controls named; separators hidden | `build_accessible_node` | `name` set; `ariaHidden=True` |
| `1.3.1` | Regions, headings, groups exposed | Inspect UIA roles | Every region has semantic role |
| `1.4.1` | States use border/icon, not colour only | Check message bar/toggle | Distinct in monochrome |
| `1.4.3` | Body text `>= 4.5:1` on all themes | `scripts/check-tokens.py` | Exit `0`, all `>= 4.5:1` |
| `1.4.4` | UI scales at `100%`, `150%`, `200%` | `evaluate_scaling_layout` | Zero clipping, readable labels |
| `1.4.10` | Reflow `320` / `256` CSS px (2D canvas exempt) | Test `320 px` & `200%` | Zero 2D scroll on chrome |
| `1.4.11` | Controls, focus, accents `>= 3.0:1` | `scripts/check-tokens.py` | UI borders/accents `>= 3.0:1` |
| `1.4.12` | `1.5x` line, `2x` para, `0.12em`/`0.16em` | Apply all 4 overrides | No clipped or lost text |
| `1.4.13` | Hover previews dismissible | Press `Esc` on gallery | Preview reverts, `0` edits |
| `2.1.1` | All shell/ribbon/Backstage keyboardable | Drive F6/KeyTips/keys | Every command key-reachable |
| `2.1.2` | No focus trap in panes/menus/dialogs | Press `Esc` or `F6` | Focus exits cleanly |
| `2.1.4` | KeyTips active only inside `Alt` layer | Type in document | Text unaffected by KeyTips |
| `2.4.3` | Deterministic F6 and intra-region order | Step `F6`/`Shift+F6` | Exact cycle and wraparound |
| `2.4.6` | Clear tab, group, pane, dialog titles | Check inventory labels | Descriptive non-empty labels |
| `2.4.7` | `2 px` `border.focus` (`Highlight` HC) | Focus controls | Visible `2 px` ring always |
| `2.4.11` | Overlays never obscure focused control | Check bar/pane layout | Focused rect unobstructed |
| `2.5.3` | Accessible name contains visible label | Compare `name`/`label` | Visible label in `name` |
| `2.5.8` | Targets `>= 24x24` (`16x16` spaced) | Check `tokens.json` | Meets `24x24` or spacing |
| `3.2.1` | Focus never triggers activation | Move with `Tab`/Arrows | Zero unintended actions |
| `3.2.2` | Options stage until `OK` (`§5`) | Edit then `Cancel` | Store unchanged on `Cancel` |
| `3.3.1` | Invalid inputs explain error | Submit bad value/chord | Explicit refusal message |
| `3.3.2` | Inputs have visible labels | Check control nodes | Label bound to control |
| `4.1.2` | All 22 `controlType`s expose UIA/ARIA | `check-accessibility-spec` | All 22 mapped with patterns |
| `4.1.3` | AutoSave/PV/disabled reasons announced | Check status/disabled | `ariaDescribedBy` + status |

### F6 region cycling, focus order and KeyTips

- **F6 and Shift+F6 region cycle (`FocusCycleModel`, `word.shortcut.next-pane`, `word.shortcut.prev-pane`):** Pressing `F6` cycles forward through active window regions with wraparound, and `Shift+F6` cycles in reverse: in a normal Write window, `shell.region.documentArea` -> `shell.region.statusbar` -> `shell.region.ribbon` -> `shell.region.documentArea`; when conditional regions are open, `shell.region.messageBar` and each docked task pane (such as `word.panes.navigation`, `word.panes.styles`, `word.panes.clipboard`) join the cycle after `shell.region.ribbon` in dock order. Hidden or closed regions leave the cycle immediately; closing the currently focused pane returns focus to `shell.region.documentArea` (`document.caret`). `Alt+F6` (`word.shortcut.dialog.back-to-the-document-from-a-dialog`) toggles between a modeless dialog (such as Find and Replace) and the document. Each later app (`§8` to `§12`) appends its own F6 cycle order.
- **Intra-region navigation and overlay focus return:** Within `shell.region.ribbon`, `shell.region.statusbar` and `shell.tabrow.tabs`, roving `Tab` / `Arrow` navigation moves between controls without trapping focus. Opening any flyout, context menu or modal dialog pushes the originating `(region, element)` onto the focus stack; dismissing it with `Escape` or `Cancel` restores focus to that exact originating element (or to `document.caret` if the originating pane was closed).
- **KeyTips and collapsed-group access (`shell.keytips.layer`, `ribbon_spec.KeyTipModel`):** Pressing `Alt` or `F10` activates `shell.keytips.layer`, displaying root badges (`shell.keytips.*`) and tab badges including contextual tabs (`JT`/`JL` for Table Tools). Invalid or unavailable targets refuse activation with zero invocations and an audible/visual cue; `Escape` steps back one layer at a time and restores document focus. When ribbon compaction collapses a group (for example `word.home.font` at `1024 px` or `200%` scaling), typing its KeyTip sequence (`Alt -> H -> Z1 -> 1`) opens the collapsed group flyout and invokes `word.home.font.bold`, returning focus to the document.

### Accessible names, UIA control types and ARIA roles

Every one of the 22 `controlType` values in `design/inventory/schema.json` maps to its Windows UI Automation `ControlType`, UIA control patterns, ARIA role and accessible name source (`scripts/lib/accessibility_spec.py::CONTROL_ACCESSIBILITY_MAP` and `build_accessible_node`):

| `controlType` | UIA `ControlType` | UIA patterns | ARIA role and states | Accessible name source |
| --- | --- | --- | --- | --- |
| `button` | `Button` | `Invoke` | `button`, `aria-disabled` | Visible label or `aria-label` |
| `splitButton` | `SplitButton` | `Invoke`, `ExpandCollapse` | `button` + menu `button` | Label; `<label> options` |
| `dropdown` | `ComboBox` | `ExpandCollapse`, `Selection` | `combobox`, `aria-expanded` | Visible or associated label |
| `gallery` | `List` | `Selection`, `ExpandCollapse`, `Scroll` | `listbox`, `aria-expanded` | Group or gallery label |
| `galleryItem` | `ListItem` | `SelectionItem`, `Invoke` | `option`, `aria-selected` | Item label |
| `comboBox` | `ComboBox` | `Value`, `ExpandCollapse` | `combobox`, `aria-expanded` | Associated label |
| `checkBox` | `CheckBox` | `Toggle` | `checkbox`, `aria-checked` | Visible label |
| `radioButton` | `RadioButton` | `SelectionItem` | `radio`, `aria-checked` | Visible label |
| `toggleButton` | `Button` | `Toggle` | `button`, `aria-pressed` | Visible label or tooltip |
| `spinner` | `Spinner` | `RangeValue`, `Value` | `spinbutton`, `aria-valuenow` | Associated label |
| `dialogLauncher` | `Button` | `Invoke` | `button`, `aria-haspopup` | Explicit `<Group> Settings` |
| `menu` | `MenuItem` | `ExpandCollapse` | `menuitem`, `aria-haspopup` | Visible label |
| `dynamicMenu` | `MenuItem` | `ExpandCollapse` | `menuitem`, `aria-haspopup` | Visible label |
| `colorPicker` | `SplitButton` | `Invoke`, `ExpandCollapse` | `button` + grid popup | Label + active colour name |
| `editBox` | `Edit` | `Value`, `Text` | `textbox`, `aria-readonly` | Associated label |
| `label` | `Text` | none | `none` / `label` | Text content |
| `separator` | `Separator` | none | `separator` (`aria-hidden`) | None (decorative) |
| `box` | `Group` | none | `group` | Container label or none |
| `buttonGroup` | `Group` | none | `group` | Cluster label |
| `listBox` | `List` | `Selection`, `Scroll` | `listbox`, `aria-selected` | Associated label |
| `slider` | `Slider` | `RangeValue` | `slider`, `aria-valuenow` | Label + percentage |
| `tab` | `TabItem` | `SelectionItem` | `tab`, `aria-selected` | Tab label |

- **Disabled reasons and decorative elements:** Disabled interactive controls remain focusable in keyboard traversal where discoverability matters, expose `aria-disabled="true"` plus `aria-describedby` pointing to the exact unavailable reason string (matching `RibbonCommandRegistry` and `SearchFlyoutModel`), and never invoke. Decorative icons inside labeled buttons and visual `separator` lines set `IsControlElement=False` (UIA) and `aria-hidden="true"` (ARIA) so screen readers never announce redundant graphics.

### Shortcut system and user remapping

- **Inventory source and later-app owners:** Write's default binding table loads all 353 records across 9 scopes (`document`, `ribbon`, `print-preview`, `read-mode`, `table`, `ime`, `outline`, `task-pane`, `dialog`) from `design/inventory/word/shortcuts.json` (`D02 T01 §17`). Remaining apps own their own `design/inventory/<app>/shortcuts.json` inventories in `§8` (Excel), `§9` (PowerPoint), `§10` (Visio), `§11` (Project) and `§12` (Outlook).
- **Scope precedence and shell invariants (`ShortcutRouter`):** Keystrokes resolve from narrowest active scope outward (`dialog` > `ime` > `task-pane` > `ribbon` > `table` > `print-preview`/`read-mode`/`outline` > `document` > `shell`). `Escape` cancels an in-progress chord or overlay. `Alt+Q` always focuses `shell.titlebar.search`, while document-focused `Ctrl+K` (`word.shortcut.hyperlink`) always invokes `word.command.hyperlink` (`design/SPEC.md` Shell chapter) and is never hijacked by search. Reserved shell chords (`Alt+F4`, `Alt+Space`, `F6`, `Shift+F6`, `Alt+Q`) cannot be overwritten by user remapping.
- **Keyboard user remapping (`ShortcutRemapStore`):** A keyboard user opens Backstage `Options -> Customize Ribbon -> Keyboard shortcuts: Customize...`, selects a category and command to inspect its current chord, presses a new chord to assign or activates `Remove` to clear it, presses `Cancel` to discard staged edits, or activates `Reset All` to restore defaults. Overrides persist atomically through `D03 T01 §13` and are read on startup by `ShortcutRouter`: reassigned chords invoke their new target, removed chords become `unbound`, and refused reserved/conflicting assignments leave the prior binding untouched.

### High contrast and text scaling (100%, 150%, 200%)

- **High contrast (Windows forced colours):** When Windows High Contrast / forced colours is active, `design_tokens.resolve_theme_preference` activates `high-contrast` without mutating the user's `savedPreference` and binds every surface, text, border and icon to `$extensions.com.rizonesoft.office.highContrastRoles` in `design/tokens/tokens.json` (`border.focus = Highlight`, `surface.selection = Highlight`, `text.onSelection = HighlightText`, `text.disabled = GrayText`, `text.primary = CanvasText`, `border.default = ButtonBorder`). Leaving forced colours and reloading restores the exact `savedPreference` (`white`, `colorful`, `dark-gray`, `black` or `use-system-setting`).
- **DPI and text scaling (`evaluate_scaling_layout`):** On a `1920 x 1080` display, `100%` (`1920` logical px), `150%` (`1280` logical px) and `200%` (`960` logical px) feed their effective logical width directly into `§4`'s `ribbon_spec.solve_ribbon_layout` (at `200%` / `960` logical px, `Font`, `Paragraph`, `Styles` and `Editing` collapse cleanly into dropdown buttons with zero horizontal clipping). Every scale preserves readable labels, visible `2 px` focus rings and keyboard access (`KeyTips` and overflow chevron) to every collapsed or overflowed command.

## Word

Rizonesoft Write (`rizonesoft-write`, `docs/brand/NAMES.md`) is the word processor of Rizonesoft Office. It inherits the shared shell (`## Shell`), ribbon (`## Ribbon`), status bar (`## Status bar`), Backstage (`## Backstage`), and accessibility (`## Accessibility`) contracts while specifying every Word-owned tab, contextual tab, document canvas element, view, task pane, and dialog from `design/inventory/word/` (`ribbon.json`: 11 tabs, 16 contextual tabs, 143 groups, 581 controls, 7,934 menu items; `panes.json`: 8 panes, 53 controls, 5 groups, 5 menu items; `dialogs.json`: 22 dialogs, 38 dialog tabs, 472 settings; plus `word.options` in `options.json`). Complete parentage, inventory ordering, measured `fhd-100` bounds, contextual-tab activation rules, and `Alt+Q` (`shell.titlebar.search`) / document `Ctrl+K` (`word.command.hyperlink`) shortcut preservation are enforced by `scripts/lib/word_surface_spec.py` and `scripts/check-word-spec.py`.

### Word ribbon tabs, contextual tabs and groups

Every main tab (11) and contextual tab (16) in `design/inventory/word/ribbon.json` appears below with all 143 groups in exact inventory order, measured `fhd-100` width (`height` = `96 px` per `size.ribbonGroupHeight`), control count, representative primary control ID, and behaviour owner. All 581 controls and 7,934 menu items are bound to their parent groups in exact `order` by `word_surface_spec.validate_word_ribbon_inventory()` (`scripts/lib/word_surface_spec.py`), and contextual tabs appear only when their activation context holds (`ContextualTabStateModel`).

#### `word.home` (Home)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.home.clipboard` | Clipboard | `84x96` | 5 | Write formatting/editing |
| `word.home.font` | Font | `312x96` | 16 | Write formatting/editing |
| `word.home.paragraph` | Paragraph | `251x96` | 15 | Write formatting/editing |
| `word.home.styles` | Styles | `587x96` | 2 | Write formatting/editing |
| `word.home.editing` | Editing | `95x96` | 3 | Write formatting/editing |
| `word.home.voice` | Voice | `58x96` | 1 | Write formatting/editing |
| `word.home.sensitivity` | Sensitivity | `73x96` | 1 | Write formatting/editing |
| `word.home.editor` | Editor | `58x96` | 1 | Write formatting/editing |
| `word.home.add-ins` | Add-ins | `62x96` | 1 | Write formatting/editing |

Lead controls in group order: `word.home.clipboard.paste`, `word.home.font.font`, `word.home.paragraph.bullets`, `word.home.styles.styles`, `word.home.editing.find`, `word.home.voice.dictate`, `word.home.sensitivity.sensitivity`, `word.home.editor.editor`, `word.home.add-ins.add-ins`.

#### `word.insert` (Insert)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.insert.pages` | Pages | `146x96` | 3 | Write insert/objects |
| `word.insert.tables` | Tables | `58x96` | 1 | Write insert/objects |
| `word.insert.illustrations` | Illustrations | `367x96` | 7 | Write insert/objects |
| `word.insert.media` | Media | `58x96` | 1 | Write insert/objects |
| `word.insert.links` | Links | `173x96` | 3 | Write insert/objects |
| `word.insert.comments` | Comments | `74x96` | 1 | Write insert/objects |
| `word.insert.header-footer` | Header & Footer | `163x96` | 3 | Write insert/objects |
| `word.insert.text` | Text | `330x96` | 7 | Write insert/objects |
| `word.insert.symbols` | Symbols | `113x96` | 2 | Write insert/objects |
| `word.insert.esignature` | eSignature | `76x96` | 1 | Write insert/objects |

Lead controls in group order: `word.insert.pages.cover-page`, `word.insert.tables.table`, `word.insert.illustrations.pictures`, `word.insert.media.online-videos`, `word.insert.links.link`, `word.insert.comments.comment`, `word.insert.header-footer.header`, `word.insert.text.text-box`, `word.insert.symbols.equation`, `word.insert.esignature.esignature-fields`.

#### `word.draw` (Draw)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.draw.undo` | Undo | `40x96` | 2 | Write ink/drawing |
| `word.draw.drawing-tools` | Drawing Tools | `490x96` | 2 | Write ink/drawing |
| `word.draw.stencils` | Stencils | `58x96` | 1 | Write ink/drawing |
| `word.draw.edit` | Edit | `95x96` | 1 | Write ink/drawing |
| `word.draw.convert` | Convert | `102x96` | 2 | Write ink/drawing |
| `word.draw.insert` | Insert | `64x96` | 1 | Write ink/drawing |
| `word.draw.replay` | Replay | `58x96` | 1 | Write ink/drawing |
| `word.draw.help` | Help | `58x96` | 1 | Write ink/drawing |

Lead controls in group order: `word.draw.undo.can-t-undo`, `word.draw.drawing-tools.drawing-tools`, `word.draw.stencils.ruler`, `word.draw.edit.format-background`, `word.draw.convert.ink-to-shape`, `word.draw.insert.drawing-canvas`, `word.draw.replay.ink-replay`, `word.draw.help.ink-help`.

#### `word.design` (Design)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.design.document-formatting` | Document Formatting | `1695x96` | 7 | Write themes/page bg |
| `word.design.page-background` | Page Background | `170x96` | 3 | Write themes/page bg |

Lead controls in group order: `word.design.document-formatting.themes`, `word.design.page-background.watermark`.

#### `word.layout` (Layout)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.layout.page-setup` | Page Setup | `346x96` | 8 | Write page layout |
| `word.layout.paragraph` | Paragraph | `278x96` | 13 | Write page layout |
| `word.layout.arrange` | Arrange | `368x96` | 8 | Write page layout |

Lead controls in group order: `word.layout.page-setup.margins`, `word.layout.paragraph.indent-left`, `word.layout.arrange.position`.

#### `word.references` (References)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.references.table-of-contents` | Table of Contents | `182x96` | 3 | Write citations/TOC |
| `word.references.footnotes` | Footnotes | `201x96` | 5 | Write citations/TOC |
| `word.references.citations-bibliography` | Citations & Bibliography | `255x96` | 5 | Write citations/TOC |
| `word.references.captions` | Captions | `211x96` | 4 | Write citations/TOC |
| `word.references.index` | Index | `161x96` | 3 | Write citations/TOC |
| `word.references.table-of-authorities` | Table of Authorities | `231x96` | 3 | Write citations/TOC |

Lead controls in group order: `word.references.table-of-contents.table-of-contents`, `word.references.footnotes.insert-footnote`, `word.references.citations-bibliography.insert-citation`, `word.references.captions.insert-caption`, `word.references.index.mark-entry`, `word.references.table-of-authorities.mark-citation`.

#### `word.mailings` (Mailings)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.mailings.create` | Create | `117x96` | 2 | Write mail merge |
| `word.mailings.start-mail-merge` | Start Mail Merge | `217x96` | 3 | Write mail merge |
| `word.mailings.write-insert-fields` | Write & Insert Fields | `366x96` | 7 | Write mail merge |
| `word.mailings.preview-results` | Preview Results | `218x96` | 8 | Write mail merge |
| `word.mailings.finish` | Finish | `65x96` | 1 | Write mail merge |

Lead controls in group order: `word.mailings.create.envelopes`, `word.mailings.start-mail-merge.start-mail-merge`, `word.mailings.write-insert-fields.highlight-merge-fields`, `word.mailings.preview-results.preview-results`, `word.mailings.finish.finish-merge`.

#### `word.review` (Review)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.review.proofing` | Proofing | `233x96` | 4 | Write proofing/review |
| `word.review.speech` | Speech | `58x96` | 1 | Write proofing/review |
| `word.review.accessibility` | Accessibility | `96x96` | 1 | Write proofing/review |
| `word.review.language` | Language | `125x96` | 2 | Write proofing/review |
| `word.review.comments` | Comments | `289x96` | 5 | Write proofing/review |
| `word.review.markup` | Markup | `213x96` | 5 | Write proofing/review |
| `word.review.tracking` | Tracking | `244x96` | 5 | Write proofing/review |
| `word.review.compare` | Compare | `69x96` | 1 | Write proofing/review |
| `word.review.protect` | Protect | `118x96` | 2 | Write proofing/review |
| `word.review.ink` | Ink | `58x96` | 1 | Write proofing/review |
| `word.review.onenote` | OneNote | `58x96` | 1 | Write proofing/review |

Lead controls in group order: `word.review.proofing.editor`, `word.review.speech.read-aloud`, `word.review.accessibility.check-accessibility`, `word.review.language.translate`, `word.review.comments.new-comment`, `word.review.markup.filter-all-markup`, `word.review.tracking.track-changes`, `word.review.compare.compare`, `word.review.protect.block-authors`, `word.review.ink.hide-ink`, `word.review.onenote.linked-notes`.

#### `word.view` (View)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.view.views` | Views | `219x96` | 5 | Write views/window |
| `word.view.immersive` | Immersive | `119x96` | 2 | Write views/window |
| `word.view.page-movement` | Page Movement | `102x96` | 2 | Write views/window |
| `word.view.show` | Show | `129x96` | 3 | Write views/window |
| `word.view.zoom` | Zoom | `214x96` | 5 | Write views/window |
| `word.view.window` | Window | `399x96` | 7 | Write views/window |
| `word.view.macros` | Macros | `59x96` | 1 | Write views/window |
| `word.view.sharepoint` | SharePoint | `73x96` | 1 | Write views/window |

Lead controls in group order: `word.view.views.read-mode`, `word.view.immersive.focus`, `word.view.page-movement.vertical`, `word.view.show.ruler`, `word.view.zoom.zoom`, `word.view.window.new-window`, `word.view.macros.macros`, `word.view.sharepoint.properties`.

#### `word.developer` (Developer)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.developer.code` | Code | `225x96` | 5 | Write macros/forms |
| `word.developer.add-ins` | Add-ins | `154x96` | 3 | Write macros/forms |
| `word.developer.controls` | Controls | `233x96` | 13 | Write macros/forms |
| `word.developer.mapping` | Mapping | `95x96` | 1 | Write macros/forms |
| `word.developer.protect` | Protect | `118x96` | 2 | Write macros/forms |
| `word.developer.templates` | Templates | `76x96` | 1 | Write macros/forms |

Lead controls in group order: `word.developer.code.visual-basic`, `word.developer.add-ins.add-ins`, `word.developer.controls.rich-text-content-control`, `word.developer.mapping.xml-mapping-pane`, `word.developer.protect.block-authors`, `word.developer.templates.document-template`.

#### `word.help` (Help)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.help.help` | Help | `308x96` | 5 | Shared help/feedback |

Lead controls in group order: `word.help.help.help`.

#### `word.table-design` (Table Design, contextual: caret or selection inside a table)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.table-design.table-style-options` | Table Style Options | `232x96` | 6 | Write tables |
| `word.table-design.table-styles` | Table Styles | `1104x96` | 2 | Write tables |
| `word.table-design.borders` | Borders | `252x96` | 7 | Write tables |

Lead controls in group order: `word.table-design.table-style-options.header-row`, `word.table-design.table-styles.table-styles`, `word.table-design.borders.border-styles`.

#### `word.table-layout` (Table Layout, contextual: caret or selection inside a table)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.table-layout.table` | Table | `169x96` | 3 | Write tables |
| `word.table-layout.draw` | Draw | `102x96` | 2 | Write tables |
| `word.table-layout.rows-columns` | Rows & Columns | `343x96` | 6 | Write tables |
| `word.table-layout.merge` | Merge | `146x96` | 3 | Write tables |
| `word.table-layout.cell-size` | Cell Size | `354x96` | 10 | Write tables |
| `word.table-layout.alignment` | Alignment | `195x96` | 11 | Write tables |
| `word.table-layout.data` | Data | `231x96` | 4 | Write tables |

Lead controls in group order: `word.table-layout.table.select`, `word.table-layout.draw.draw-table`, `word.table-layout.rows-columns.delete`, `word.table-layout.merge.merge-cells`, `word.table-layout.cell-size.autofit`, `word.table-layout.alignment.align-top-left`, `word.table-layout.data.sort`.

#### `word.picture-format` (Picture Format, contextual: inline or floating picture selected)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.picture-format.adjust` | Adjust | `466x96` | 8 | Write images |
| `word.picture-format.picture-styles` | Picture Styles | `728x96` | 5 | Write images |
| `word.picture-format.accessibility` | Accessibility | `66x96` | 1 | Write images |
| `word.picture-format.arrange` | Arrange | `368x96` | 8 | Write images |
| `word.picture-format.size` | Size | `195x96` | 8 | Write images |

Lead controls in group order: `word.picture-format.adjust.remove-background`, `word.picture-format.picture-styles.quick-styles`, `word.picture-format.accessibility.alt-text`, `word.picture-format.arrange.position`, `word.picture-format.size.crop`.

#### `word.shape-format` (Shape Format, contextual: drawing shape or text box selected)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.shape-format.insert-shapes` | Insert Shapes | `298x96` | 3 | Write shapes |
| `word.shape-format.shape-styles` | Shape Styles | `554x96` | 5 | Write shapes |
| `word.shape-format.wordart-styles` | WordArt Styles | `319x96` | 5 | Write shapes |
| `word.shape-format.text` | Text | `131x96` | 3 | Write shapes |
| `word.shape-format.accessibility` | Accessibility | `66x96` | 1 | Write shapes |
| `word.shape-format.arrange` | Arrange | `324x96` | 8 | Write shapes |
| `word.shape-format.size` | Size | `151x96` | 7 | Write shapes |

Lead controls in group order: `word.shape-format.insert-shapes.shapes`, `word.shape-format.shape-styles.quick-styles`, `word.shape-format.wordart-styles.quick-styles`, `word.shape-format.text.text-direction`, `word.shape-format.accessibility.alt-text`, `word.shape-format.arrange.position`, `word.shape-format.size.shape-height`.

#### `word.header-footer` (Header & Footer, contextual: header or footer editing active)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.header-footer.header-footer` | Header & Footer | `163x96` | 3 | Write headers/footers |
| `word.header-footer.insert` | Insert | `260x96` | 5 | Write headers/footers |
| `word.header-footer.navigation` | Navigation | `220x96` | 5 | Write headers/footers |
| `word.header-footer.options` | Options | `189x96` | 3 | Write headers/footers |
| `word.header-footer.position` | Position | `221x96` | 7 | Write headers/footers |
| `word.header-footer.close` | Close | `90x96` | 1 | Write headers/footers |

Lead controls in group order: `word.header-footer.header-footer.header`, `word.header-footer.insert.date-time`, `word.header-footer.navigation.go-to-header`, `word.header-footer.options.different-first-page`, `word.header-footer.position.header-position-from-top`, `word.header-footer.close.close-header-and-footer`.

#### `word.equation` (Equation, contextual: caret inside a math equation zone)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.equation.tools` | Tools | `114x96` | 2 | Write equations |
| `word.equation.conversions` | Conversions | `140x96` | 5 | Write equations |
| `word.equation.symbols` | Symbols | `647x96` | 1 | Write equations |
| `word.equation.structures` | Structures | `556x96` | 11 | Write equations |

Lead controls in group order: `word.equation.tools.equation`, `word.equation.conversions.unicode`, `word.equation.symbols.equation-symbols`, `word.equation.structures.fraction`.

#### `word.chart-design` (Chart Design, contextual: embedded chart object selected)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.chart-design.chart-layouts` | Chart Layouts | `127x96` | 2 | Shared charts |
| `word.chart-design.chart-styles` | Chart Styles | `802x96` | 2 | Shared charts |
| `word.chart-design.data` | Data | `219x96` | 4 | Shared charts |
| `word.chart-design.type` | Type | `77x96` | 1 | Shared charts |

Lead controls in group order: `word.chart-design.chart-layouts.add-chart-element`, `word.chart-design.chart-styles.change-colors`, `word.chart-design.data.switch-row-column`, `word.chart-design.type.change-chart-type`.

#### `word.format` (Format, contextual: embedded chart object selected)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.format.current-selection` | Current Selection | `161x96` | 3 | Shared chart format |
| `word.format.insert-shapes` | Insert Shapes | `168x96` | 2 | Shared chart format |
| `word.format.shape-styles` | Shape Styles | `554x96` | 5 | Shared chart format |
| `word.format.wordart-styles` | WordArt Styles | `319x96` | 5 | Shared chart format |
| `word.format.accessibility` | Accessibility | `66x96` | 1 | Shared chart format |
| `word.format.arrange` | Arrange | `368x96` | 8 | Shared chart format |
| `word.format.size` | Size | `151x96` | 7 | Shared chart format |

Lead controls in group order: `word.format.current-selection.chart-elements`, `word.format.insert-shapes.shapes`, `word.format.shape-styles.quick-styles`, `word.format.wordart-styles.quick-styles`, `word.format.accessibility.alt-text`, `word.format.arrange.position`, `word.format.size.shape-height`.

#### `word.smartart-design` (SmartArt Design, contextual: SmartArt diagram selected)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.smartart-design.create-graphic` | Create Graphic | `329x96` | 9 | Shared SmartArt |
| `word.smartart-design.layouts` | Layouts | `407x96` | 1 | Shared SmartArt |
| `word.smartart-design.smartart-styles` | SmartArt Styles | `818x96` | 2 | Shared SmartArt |
| `word.smartart-design.reset` | Reset | `61x96` | 1 | Shared SmartArt |

Lead controls in group order: `word.smartart-design.create-graphic.add-shape`, `word.smartart-design.layouts.change-layout`, `word.smartart-design.smartart-styles.change-colors`, `word.smartart-design.reset.reset-graphic`.

#### `word.format-tabsmartarttoolsformat` (Format, contextual: SmartArt diagram selected)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.format-tabsmartarttoolsformat.shapes` | Shapes | `179x96` | 4 | Shared SmartArt fmt |
| `word.format-tabsmartarttoolsformat.shape-styles` | Shape Styles | `554x96` | 5 | Shared SmartArt fmt |
| `word.format-tabsmartarttoolsformat.wordart-styles` | WordArt Styles | `319x96` | 5 | Shared SmartArt fmt |
| `word.format-tabsmartarttoolsformat.accessibility` | Accessibility | `66x96` | 1 | Shared SmartArt fmt |
| `word.format-tabsmartarttoolsformat.arrange` | Arrange | `368x96` | 8 | Shared SmartArt fmt |
| `word.format-tabsmartarttoolsformat.size` | Size | `151x96` | 7 | Shared SmartArt fmt |

Lead controls in group order: `word.format-tabsmartarttoolsformat.shapes.edit-in-2-d`, `word.format-tabsmartarttoolsformat.shape-styles.quick-styles`, `word.format-tabsmartarttoolsformat.wordart-styles.quick-styles`, `word.format-tabsmartarttoolsformat.accessibility.alt-text`, `word.format-tabsmartarttoolsformat.arrange.position`, `word.format-tabsmartarttoolsformat.size.shape-height`.

#### `word.graphics-format` (Graphics Format, contextual: SVG icon or vector graphic selected)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.graphics-format.change` | Change | `124x96` | 2 | Write vector graphics |
| `word.graphics-format.graphics-styles` | Graphics Styles | `568x96` | 5 | Write vector graphics |
| `word.graphics-format.accessibility` | Accessibility | `66x96` | 1 | Write vector graphics |
| `word.graphics-format.arrange` | Arrange | `368x96` | 8 | Write vector graphics |
| `word.graphics-format.size` | Size | `195x96` | 8 | Write vector graphics |

Lead controls in group order: `word.graphics-format.change.change-graphic`, `word.graphics-format.graphics-styles.graphics-styles`, `word.graphics-format.accessibility.alt-text`, `word.graphics-format.arrange.position`, `word.graphics-format.size.crop`.

#### `word.3d-model` (3D Model, contextual: 3D model object selected)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.3d-model.adjust` | Adjust | `121x96` | 2 | Write 3D models |
| `word.3d-model.3d-model-views` | 3D Model Views | `479x96` | 2 | Write 3D models |
| `word.3d-model.accessibility` | Accessibility | `66x96` | 1 | Write 3D models |
| `word.3d-model.arrange` | Arrange | `377x96` | 7 | Write 3D models |
| `word.3d-model.size` | Size | `195x96` | 8 | Write 3D models |

Lead controls in group order: `word.3d-model.adjust.3d-models`, `word.3d-model.3d-model-views.views`, `word.3d-model.accessibility.alt-text`, `word.3d-model.arrange.position`, `word.3d-model.size.pan-zoom`.

#### `word.outlining` (Outlining, contextual: Outline view active (`word.view.views.outline`))

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.outlining.outline-tools` | Outline Tools | `410x96` | 12 | Write Outline view |
| `word.outlining.master-document` | Master Document | `162x96` | 2 | Write Outline view |
| `word.outlining.close` | Close | `87x96` | 1 | Write Outline view |

Lead controls in group order: `word.outlining.outline-tools.promote-to-heading-1`, `word.outlining.master-document.show-document`, `word.outlining.close.close-outline-view`.

#### `word.print-preview` (Print Preview, contextual: Print Preview edit mode active)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.print-preview.print` | Print | `137x96` | 2 | Write Print Preview |
| `word.print-preview.page-setup` | Page Setup | `173x96` | 4 | Write Print Preview |
| `word.print-preview.zoom` | Zoom | `214x96` | 5 | Write Print Preview |
| `word.print-preview.preview` | Preview | `317x96` | 6 | Write Print Preview |

Lead controls in group order: `word.print-preview.print.print-preview-and-print`, `word.print-preview.page-setup.margins`, `word.print-preview.zoom.zoom`, `word.print-preview.preview.show-ruler`.

#### `word.background-removal` (Background Removal, contextual: Remove Background active on picture)

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.background-removal.refine` | Refine | `144x96` | 2 | Write image cutout |
| `word.background-removal.close` | Close | `128x96` | 2 | Write image cutout |

Lead controls in group order: `word.background-removal.refine.mark-areas-to-keep`, `word.background-removal.close.discard-all-changes`.

#### `word.immersive-reader` (Immersive Reader, contextual: Immersive Reader active (`word.view.immersive.immersive-reader`))

| Group ID | Label | `fhd-100` | Ctrls | Owner |
| --- | --- | --- | --- | --- |
| `word.immersive-reader.immersive-reader` | Immersive Reader | `300x96` | 6 | Write Immersive view |
| `word.immersive-reader.close` | Close | `107x96` | 1 | Write Immersive view |

Lead controls in group order: `word.immersive-reader.immersive-reader.column-width`, `word.immersive-reader.close.close-immersive-reader`.

### Document canvas, rulers, margins, comments and track changes

The Print Layout document canvas inside `shell.region.documentArea` renders pages on `color.theme.*.surface.base` with every geometry and colour bound to `design/tokens/tokens.json`:

| Canvas element | Dimensions (`fhd-100` / 96 DPI) | Token bindings |
| --- | --- | --- |
| Page sheet (Letter / A4) | `816 x 1056 px` / `794 x 1123 px` | `surface.canvas`, `border.default` |
| Page drop shadow | `offset 0, 2 px`, `blur 6 px` | `elevation.sm`, `border.subtle` |
| Inter-page vertical gap | `20 px` (`spacing.5`) | `surface.base` |
| Horizontal ruler | `height 20 px` (`spacing.5`), full width | `surface.subtle`, `surface.canvas`, `text.secondary` |
| Vertical ruler | `width 20 px` (`spacing.5`), canvas height | `surface.subtle`, `surface.canvas`, `text.secondary` |
| Page margins & indent markers | Default `96 px` (`1 in`), shaded on rulers | `surface.subtle`, `border.strong` |
| Text boundaries (optional) | `1 px` dashed around live text area | `border.subtle` |
| Selection highlight | Exact glyph run box, `0 px` radius | `selection.background`, `text.onSelection` |
| Comments margin | `280 px` right rail, `8 px` card radius | `surface.elevated`, `radius.md`, `border.default` |
| Track-changes balloons | `240 px` rail, `3 px` change bar | `surface.elevated`, `border.default`, `accent.write` |

### Word panes (`design/inventory/word/panes.json`)

All 8 Word task panes in `design/inventory/word/panes.json` inherit the docking and resizing rules of `## Shell` (`shell.region.taskPaneDock`). Each pane specifies its inventoried opener, default dock side, `fhd-100` bounds, complete child control inventory, empty/disabled states, and close path (clicking `close-pane` or pressing `Escape` when focused closes the pane and returns focus to `shell.region.documentArea` per `## Accessibility`).

- **`word.panes.navigation` (Navigation):** opened by `word.view.show.navigation-pane`, dock `left`, bounds `350x832 px`. Children (7): `word.panes.navigation.task-pane-options`, `word.panes.navigation.close-pane`, `word.panes.navigation.search-document`, `word.panes.navigation.search`, `word.panes.navigation.headings`, `word.panes.navigation.pages`, `word.panes.navigation.results`. States and close: Empty document shows 'No headings' prompt; search clear button disabled when query empty.
- **`word.panes.styles` (Styles):** opened by `word.home.styles.styles-stylespane`, dock `floating`, bounds `211x228 px`. Children (9): `word.panes.styles.task-pane-options`, `word.panes.styles.close-pane`, `word.panes.styles.styles`, `word.panes.styles.show-preview`, `word.panes.styles.disable-linked-styles`, `word.panes.styles.new-style`, `word.panes.styles.style-inspector`, `word.panes.styles.manage-styles`, `word.panes.styles.options`. States and close: Read-only document disables New Style and Manage Styles; selection highlights active style.
- **`word.panes.clipboard` (Clipboard):** opened by `word.home.clipboard.office-clipboard`, dock `left`, bounds `272x832 px`. Children (6): `word.panes.clipboard.task-pane-options`, `word.panes.clipboard.close-pane`, `word.panes.clipboard.paste-all`, `word.panes.clipboard.clear-all`, `word.panes.clipboard.clipboard-items`, `word.panes.clipboard.options`. States and close: Empty clipboard shows 'Clipboard empty' state and disables Paste All and Clear All.
- **`word.panes.reviewing-vertical` (Revisions):** opened by `word.review.markup.reviewing-pane.reviewing-pane-vertical`, dock `left`, bounds `270x832 px`. Children (5): `word.panes.reviewing-vertical.task-pane-options`, `word.panes.reviewing-vertical.close-pane`, `word.panes.reviewing-vertical.show-detailed-summary`, `word.panes.reviewing-vertical.refresh-reviewing-pane`, `word.panes.reviewing-vertical.revisions`. States and close: Zero revisions shows '0 Revisions' summary; clicking any revision jumps caret.
- **`word.panes.reviewing-horizontal` (Revisions):** opened by `word.review.markup.reviewing-pane.reviewing-pane-horizontal`, dock `bottom`, bounds `1920x270 px`. Children (5): `word.panes.reviewing-horizontal.task-pane-options`, `word.panes.reviewing-horizontal.close-pane`, `word.panes.reviewing-horizontal.show-detailed-summary`, `word.panes.reviewing-horizontal.refresh-reviewing-pane`, `word.panes.reviewing-horizontal.revisions`. States and close: Zero revisions shows '0 Revisions' summary; docked along bottom edge.
- **`word.panes.editor` (Editor):** opened by `word.home.editor.editor`, dock `right`, bounds `350x832 px`. Children (6): `word.panes.editor.task-pane-options`, `word.panes.editor.close-pane`, `word.panes.editor.corrections`, `word.panes.editor.refinements`, `word.panes.editor.document-statistics`, `word.panes.editor.give-feedback-to-microsoft`. States and close: Clean document shows 100% score and disabled refinement cards; offline mode runs local checks.
- **`word.panes.selection` (Selection):** opened by `word.layout.arrange.selection-pane`, dock `right`, bounds `250x832 px`. Children (7): `word.panes.selection.task-pane-options`, `word.panes.selection.close-pane`, `word.panes.selection.show-all`, `word.panes.selection.hide-all`, `word.panes.selection.bring-forward`, `word.panes.selection.send-backward`, `word.panes.selection.objects`. States and close: Document with no floating shapes shows empty list; Show All/Hide All toggle visibility.
- **`word.panes.format-shape` (Format Shape):** opened by `word.shape-format.shape-styles.format-object`, dock `right`, bounds `285x832 px`. Children (7): `word.panes.format-shape.task-pane-options`, `word.panes.format-shape.close-pane`, `word.panes.format-shape.fill-line`, `word.panes.format-shape.effects`, `word.panes.format-shape.layout-properties`, `word.panes.format-shape.fill`, `word.panes.format-shape.line`. States and close: No shape selected disables fill/line/effect tabs; selecting a shape activates live preview.

### Word views and chrome transitions

Rizonesoft Write implements all seven Word views (`WordViewController` in `scripts/lib/word_surface_spec.py`). Each view has distinct canvas geometry, chrome visibility, entry/exit commands, contextual tabs, and return-to-prior-view behaviour:

| View | Control ID | Shown | Hidden | Canvas & exit |
| --- | --- | --- | --- | --- |
| Print Layout | `word.view.views.print-layout` | all shell + rulers | none | Paged + shadows |
| Read Mode | `word.view.views.read-mode` | bar, doc, min status | tabrow, ribbon, rulers | 2-col; Esc exits |
| Web Layout | `word.view.views.web-layout` | shell + h-ruler | v-ruler | Viewport reflow |
| Outline | `word.view.views.outline` | shell + `word.outlining` | rulers | Tree; Close exits |
| Draft | `word.view.views.draft` | shell + h-ruler | v-ruler | Unpaged, no HF |
| Focus | `word.view.immersive.focus` | full doc + hover bar | chrome, rulers, status | Esc restores prior |
| Immersive Reader | `word.view.immersive.immersive-reader` | shell + ctx tab | rulers | Col/bg; Close |

### Word dialogs (`design/inventory/word/dialogs.json` and `word.options`)

All 22 Word dialogs in `design/inventory/word/dialogs.json` (plus `word.options` resolved through `design/inventory/word/options.json` and `## Backstage`) are specified below. Every dialog validates numeric/unit bounds inline before commit, applies changes atomically on `OK` (or modelessly for `word.dialogs.find-and-replace`), discards staged edits on `Cancel` or `Escape`, and restores focus to its opener control. Persistent defaults (`Set As Default` in Font, Paragraph, and Page Setup) write to `Normal.dotm` / `D03 T01 §13` and read back on restart. All 472 setting records across all 38 `dialogTab`s are validated against `design/inventory/word/dialogs.json` by `word_surface_spec.validate_word_dialogs_inventory()`.

| Dialog ID | `fhd-100` | Tabs / Settings | Persistence & notes |
| --- | --- | --- | --- |
| `word.dialogs.font` | `469x545` | 2t / 37s | Modal; Set As Default -> Normal.dotm |
| `word.dialogs.paragraph` | `445x585` | 2t / 32s | Modal; Set As Default -> Normal.dotm |
| `word.dialogs.page-setup` | `412x590` | 3t / 40s | Modal; Set As Default -> Normal.dotm |
| `word.dialogs.footnote-and-endnote` | `298x432` | 0t / 20s | Modal; Insert/Apply to section |
| `word.dialogs.track-changes-options` | `386x259` | 0t / 2s | Modal; persists to user prefs |
| `word.dialogs.insert-table` | `244x291` | 0t / 10s | Modal; remembers dimensions pref |
| `word.dialogs.symbol` | `541x419` | 2t / 13s | Modeless; inserts glyph at caret |
| `word.dialogs.index` | `583x496` | 1t / 14s | Modal; inserts INDEX field |
| `word.dialogs.table-of-contents` | `583x496` | 1t / 13s | Modal; inserts TOC field |
| `word.dialogs.bookmark` | `422x369` | 0t / 10s | Modeless; add/delete/go-to bookmark |
| `word.dialogs.find-and-replace` | `619x249` | 3t / 48s | Modeless; Alt+F6 toggles doc focus |
| `word.dialogs.mail-merge-recipients` | `428x395` | 0t / 11s | Modal; filters active data source |
| `word.dialogs.autocorrect` | `478x557` | 5t / 64s | Modal; Word Options child dialog |
| `word.dialogs.custom-dictionaries` | `600x271` | 0t / 12s | Modal; Word Options child dialog |
| `word.dialogs.grammar-settings` | `448x407` | 0t / 6s | Modal; Word Options child dialog |
| `word.dialogs.cut-copy-paste-settings` | `333x309` | 0t / 12s | Modal; Word Options child dialog |
| `word.dialogs.file-locations` | `681x495` | 1t / 5s | Modal; Word Options child dialog |
| `word.dialogs.web-options` | `475x373` | 5t / 26s | Modal; Word Options child dialog |
| `word.dialogs.customize-keyboard` | `695x481` | 0t / 12s | Modal; Word Options child dialog |
| `word.dialogs.rename` | `341x109` | 0t / 3s | Modal; Word Options child dialog |
| `word.dialogs.trust-center` | `840x685` | 13t / 66s | Modal; Word Options child dialog |
| `word.dialogs.com-add-ins` | `685x266` | 0t / 7s | Modal; Word Options child dialog |
| `word.options` | `960x680` | 11 categories | Resolved via `## Backstage` |

Dialog tab and opener bindings: `word.dialogs.font` (opened by `word.home.font.font-fontdialog`): `word.dialogs.font.font`, `word.dialogs.font.advanced`; `word.dialogs.paragraph` (opened by `word.home.paragraph.paragraph`): `word.dialogs.paragraph.indents-and-spacing`, `word.dialogs.paragraph.line-and-page-breaks`; `word.dialogs.page-setup` (opened by `word.layout.page-setup.page-setup`): `word.dialogs.page-setup.margins`, `word.dialogs.page-setup.paper`, `word.dialogs.page-setup.layout`; `word.dialogs.footnote-and-endnote` (opened by `word.references.footnotes.footnote-and-endnote-dialog`): single-page dialog; `word.dialogs.track-changes-options` (opened by `word.review.markup.change-tracking-options`): single-page dialog; `word.dialogs.insert-table` (opened by `word.insert.tables.table.insert-table`): single-page dialog; `word.dialogs.symbol` (opened by `word.insert.symbols.symbol.more-symbols`): `word.dialogs.symbol.symbols`, `word.dialogs.symbol.special-characters`; `word.dialogs.index` (opened by `word.references.index.insert-index`): `word.dialogs.index.index`; `word.dialogs.table-of-contents` (opened by `word.references.table-of-contents.table-of-contents.custom-table-of-contents`): `word.dialogs.table-of-contents.table-of-contents`; `word.dialogs.bookmark` (opened by `word.insert.links.bookmark`): single-page dialog; `word.dialogs.find-and-replace` (opened by `word.home.editing.replace`): `word.dialogs.find-and-replace.find`, `word.dialogs.find-and-replace.replace`, `word.dialogs.find-and-replace.go-to`; `word.dialogs.mail-merge-recipients` (opened by `word.mailings.start-mail-merge.edit-recipient-list`): single-page dialog; `word.dialogs.autocorrect` (opened by `word.options.proofing.autocorrect-options.autocorrect-options`): `word.dialogs.autocorrect.autocorrect`, `word.dialogs.autocorrect.math-autocorrect`, `word.dialogs.autocorrect.autoformat-as-you-type`, `word.dialogs.autocorrect.autoformat`, `word.dialogs.autocorrect.actions`; `word.dialogs.custom-dictionaries` (opened by `word.options.proofing.when-correcting-spelling-in-microsoft-office-programs.custom-dictionaries`): single-page dialog; `word.dialogs.grammar-settings` (opened by `word.options.proofing.when-correcting-spelling-and-grammar-in-word.settings`): single-page dialog; `word.dialogs.cut-copy-paste-settings` (opened by `word.options.advanced.cut-copy-and-paste.settings`): single-page dialog; `word.dialogs.file-locations` (opened by `word.options.advanced.general.file-locations`): `word.dialogs.file-locations.file-locations`; `word.dialogs.web-options` (opened by `word.options.advanced.general.web-options`): `word.dialogs.web-options.browsers`, `word.dialogs.web-options.files`, `word.dialogs.web-options.pictures`, `word.dialogs.web-options.encoding`, `word.dialogs.web-options.fonts`; `word.dialogs.customize-keyboard` (opened by `word.options.customize-ribbon.customize`): single-page dialog; `word.dialogs.rename` (opened by `word.options.customize-ribbon.rename`): single-page dialog; `word.dialogs.trust-center` (opened by `word.options.trust-center.microsoft-word-trust-center.trust-center-settings`): `word.dialogs.trust-center.trusted-publishers`, `word.dialogs.trust-center.trusted-locations`, `word.dialogs.trust-center.trusted-documents`, `word.dialogs.trust-center.trusted-add-in-catalogs`, `word.dialogs.trust-center.add-ins`, `word.dialogs.trust-center.activex-settings`, `word.dialogs.trust-center.macro-settings`, `word.dialogs.trust-center.protected-view`, `word.dialogs.trust-center.message-bar`, `word.dialogs.trust-center.file-block-settings`, `word.dialogs.trust-center.privacy-options`, `word.dialogs.trust-center.form-based-sign-in`, `word.dialogs.trust-center.protocol-settings`; `word.dialogs.com-add-ins` (opened by `word.options.add-ins.go`): single-page dialog.

## Mockup review

Each application's `1920 x 1080` vector mockup in `design/mockups/` is rendered to PNG in `<scratch>\mockup-overlay\` and overlaid at 50 percent opacity against a live Microsoft reference capture of the same window size (reference pixels stay in scratch and are never committed). Every shared shell region must align within `<= 2 px` on every edge (`|dx|, |dy|, |dw|, |dh| <= 2`).

- **Rizonesoft Write (`design/mockups/write.svg`):** SHA-256 `d3c21c271afe4cc27666d8519db3a78bd709f9cbf0e2efb8652b5ea6c50d975b`; `1920 x 1080` overlay composition built from a live `Microsoft Word 16.0.20625.20142` (`OpusApp`) capture via `PrintWindow` at `2880 x 1548` visible extended-frame pixels (`DWMWA_EXTENDED_FRAME_BOUNDS` on the `3840 x 2160` 150% DPI host, where `SPI_GETWORKAREA` is `(0, 0, 3840, 2088)` giving a `72 px` / `48 px` logical taskbar reserve), downsampled 2:3 to `1920 x 1032` logical pixels and placed at `(0, 0)` above the measured `48 px` taskbar reserve on the `1920 x 1080` canvas per the 2026-12-02 autonomy decision in `docs/phase-runs/2026-12-01-phase-2.md` (`BitBlt(GetDC(0))` and `Shell_TrayWnd` are inaccessible from the non-interactive capture session; all five shared shell regions in `design/inventory/shell/chrome.json` from `16.0.20527.20150` reside inside `y=0..1032`), overlaid 1:1 at `1920 x 1080` against `<scratch>\mockup-overlay\write-mockup.png` in `<scratch>\mockup-overlay\write-overlay.png` (and `<scratch>\mockup-overlay\word-reference-1920x1080.png`).

| App | Region ID | Mockup (`x,y,w,h`) | Capture (`x,y,w,h`) | Max edge delta |
| --- | --- | --- | --- | --- |
| Write | `shell.region.titlebar` | `0, 0, 1920, 48` | `0, 0, 1920, 48` | `0 px` |
| Write | `shell.region.tabrow` | `0, 48, 1920, 30` | `0, 48, 1920, 30` | `0 px` |
| Write | `shell.region.ribbon` | `0, 78, 1920, 100` | `0, 78, 1920, 100` | `0 px` |
| Write | `shell.region.documentArea` | `0, 178, 1920, 832` | `0, 178, 1920, 832` | `0 px` |
| Write | `shell.region.statusbar` | `0, 1010, 1920, 22` | `0, 1010, 1920, 22` | `0 px` |

Live raster pixel-transition verification on `<scratch>\mockup-overlay\word-reference-1920x1080.png` at `x=800` (measured at the first pixel row where each lower region's fill or 1 px separator border begins after 2:3 Lanczos downsampling from `2880 x 1548`): title-bar/tab-row antialiased blend at `y=49` (`+1 px` vs UIA `y=48`), tab-row/ribbon divider at `y=78` (`0 px`), ribbon lower 1 px border at `y=179` (`+1 px` vs UIA `y=178`), and status-bar top fill at `y=1010` (`0 px`), with every visible edge `<= 1 px` (within the `<= 2 px` tolerance).

## Sign-off

Per decision 3 of `docs/specs/2026-10-23-campaign-scope-design.md`, the pinned independent reviewer signs off each app's mockup against its surface chapter before implementation begins, and the owner audits the signed-off mockups later. Every row below records the exact date, reviewer and model from the review record, verdict, reviewed SVG SHA-256 digest, and review record path.

| App | Date | Reviewer | Verdict | SVG SHA-256 (12) | Review record |
| --- | --- | --- | --- | --- | --- |
| Write | 2026-12-02 | astra (codex) | approve | `d3c21c271afe` | `docs/reviews/02-interface/write-mockup-signoff.md` |
