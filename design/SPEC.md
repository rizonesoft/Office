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
