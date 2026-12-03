# Clavis — logo guidelines

## 1. The logo

**Idea:** a C that is also a keyhole seen from the side. *Clavis* is Latin for "key": the payment fits each invoice
exactly. A disc, a round hole left of centre, and a straight slot that opens to the right edge.

| Version | File | Use it for |
|---|---|---|
| Horizontal (primary) | `logo/clavis-horizontal-navy.svg` | headers, documents, the landing |
| Stacked | `logo/clavis-stacked-navy.svg` | square spaces, slides, social posts |
| Symbol | `logo/clavis-symbol-navy.svg` | avatars, app icon, anywhere the name is already visible |
| Symbol, small sizes | `logo/clavis-symbol-small-navy.svg` | 16–32 px: the hole and the slot are opened up so they don't close |
| Wordmark | `logo/clavis-wordmark-navy.svg` | where a symbol would repeat itself (e.g. next to the app icon) |

Every version comes in `-navy`, `-black` and `-white`. The white versions are drawn slightly thinner, because light
shapes on dark backgrounds look heavier. Use them only on dark backgrounds. PNGs for tools that can't take SVG are in
`png/`; the web icon set (favicon, apple-touch icon, manifest icons and the `<head>` snippet) is in `web-icons/`.

## 2. Clear space

Keep a clear zone around the logo equal to the **diameter of the symbol's hole** on every side. That is about a third
of the symbol's height. The zone scales with the logo.

## 3. Minimum size

| Version | Screen | Print |
|---|---|---|
| Horizontal | 96 px wide | 25 mm wide |
| Symbol | 16 px, with the small-size file | 6 mm |

## 4. Colour

| Name | HEX | RGB | CMYK (approx.) | Pantone (closest) | On white |
|---|---|---|---|---|---|
| Clavis navy | `#1e3a5f` | 30 58 95 | 68 39 0 63 | 534 C | 11.5 : 1 |
| Deep navy | `#14294a` | 20 41 74 | 73 45 0 71 | 2767 C | 14.5 : 1 |

The CMYK values are converted from RGB and the Pantone matches are the nearest ones. Check both against a printed swatch
before going to print.

**Approved pairs:** navy on white or light grey · white on navy or deep navy · black on white · white on black. On
photos, use the white or black version over a calm area. Navy on black doesn't work: the symbol disappears.

## 5. Typography

The wordmark is **IBM Plex Sans SemiBold** with tracking at −2%, converted to outlines. Don't retype it. The app and
landing use IBM Plex Sans and IBM Plex Mono. Both are under the SIL Open Font License, which allows logo use.

## 6. Don'ts

Don't stretch, squash or rotate the logo (rotated, the symbol stops reading as a C). Don't recolour it outside the
palette. Don't add shadows, outlines, gradients or effects. Don't close or fill the hole or the slot. Don't change the
size or spacing between the symbol and the wordmark. Don't place it on busy backgrounds without a solid area behind it.

## 7. Files and sources

- `source/build_kit.py` regenerates every SVG in `logo/` from the symbol's geometry and the Plex Sans font:
  `python build_kit.py <path to ibm-plex-sans-latin-600-normal.woff>` (needs `fonttools`).
- `source/presentation.json` and `presentation/` hold the presentation board: rationale, sizes and mockups.
- No trademark search has been made. Run a professional search before registering the mark.
