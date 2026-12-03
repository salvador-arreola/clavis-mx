---
name: Clavis
description: Electronic invoices that carry their own CoDi charge and reconcile themselves.
colors:
  ledger-ink-navy: "#1e3a5f"
  vault-night-navy: "#14294a"
  ink: "#0f172a"
  slate-muted: "#475569"
  cool-paper: "#f4f7fa"
  card-white: "#ffffff"
  hairline: "#d5dde6"
  field-stroke: "#7f8ea1"
  navy-wash: "#e6edf5"
  settled-green: "#047857"
  settled-green-bg: "#d9f2e6"
  amber-pending: "#854d0e"
  amber-pending-bg: "#fdf0cc"
  alarm-red: "#b91c1c"
  alarm-red-bg: "#fde4e4"
  focus-blue: "#2563eb"
typography:
  display:
    fontFamily: "IBM Plex Sans, system-ui, sans-serif"
    fontSize: "clamp(2.6rem, 7vw, 4.6rem)"
    fontWeight: 700
    lineHeight: 1
    letterSpacing: "-0.045em"
  headline:
    fontFamily: "IBM Plex Sans, system-ui, sans-serif"
    fontSize: "2rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.02em"
  title:
    fontFamily: "IBM Plex Sans, system-ui, sans-serif"
    fontSize: "1.3rem"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.02em"
  body:
    fontFamily: "IBM Plex Sans, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "IBM Plex Sans, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.5
  figure:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
    fontSize: "1.6rem"
    fontWeight: 600
    lineHeight: 1.2
    fontFeature: "tnum"
rounded:
  tag: "2px"
  control: "4px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "20px"
  xl: "48px"
components:
  button-primary:
    backgroundColor: "{colors.ledger-ink-navy}"
    textColor: "{colors.card-white}"
    rounded: "{rounded.control}"
    padding: "8px 16px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.vault-night-navy}"
  button-secondary:
    backgroundColor: "{colors.card-white}"
    textColor: "{colors.ledger-ink-navy}"
    rounded: "{rounded.control}"
    padding: "8px 16px"
    height: "44px"
  button-secondary-hover:
    backgroundColor: "{colors.navy-wash}"
  input:
    backgroundColor: "{colors.card-white}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "8px 12px"
    height: "44px"
  tag-pending:
    backgroundColor: "{colors.navy-wash}"
    textColor: "{colors.ledger-ink-navy}"
    rounded: "{rounded.tag}"
    padding: "2px 9px"
  tag-paid:
    backgroundColor: "{colors.settled-green-bg}"
    textColor: "{colors.settled-green}"
    rounded: "{rounded.tag}"
    padding: "2px 9px"
  tag-partial:
    backgroundColor: "{colors.amber-pending-bg}"
    textColor: "{colors.amber-pending}"
    rounded: "{rounded.tag}"
    padding: "2px 9px"
  tag-overdue:
    backgroundColor: "{colors.alarm-red-bg}"
    textColor: "{colors.alarm-red}"
    rounded: "{rounded.tag}"
    padding: "2px 9px"
  panel:
    backgroundColor: "{colors.card-white}"
    padding: "20px"
---

# Design System: Clavis

## Overview

**Creative North Star: "The Swiss Ledger"**

Clavis looks like a well-kept accounting ledger set with Swiss typographic discipline. Ink-navy carries all structure
and every action. Figures sit in tabular monospace so columns of money line up. Every money state carries its own mark.
Most of the surface is cool paper and white cards separated by hairlines, so the eye goes straight to amounts, folios
and states.

Density is moderate and calm: one clear task per area, 44 px targets, and generous gaps between groups rather than
boxes inside boxes. Brand shows in the details: tabular figures, the status glyphs, a dashed stub on the invoice and
the Cerradura C mark (`assets/brand/`). It does not come from decoration. The landing gets more scale and contrast, but in
the same language.

**Key Characteristics:**
- One brand hue (navy) for structure and actions. Green, amber and red are reserved for money states.
- IBM Plex Sans for words, IBM Plex Mono with tabular figures for money, folios and codes.
- Near-square corners (4 px controls, 2 px tags), 1 px hairlines and tonal backgrounds.
- Subtle layering: surfaces are mostly flat, and soft shadows lift only objects that float above the page.
- Every status is readable without color: a glyph and a word come with it.

## Colors

A cool, ink-on-paper palette: one deep navy, blue-grey neutrals, and three state colors that each mean exactly one
thing.

### Primary
- **Ledger Ink Navy** (#1e3a5f): the brand and action color. Used for primary buttons, links, the logo, headings on
  the landing, active filters, and the default "por cobrar" tag.
- **Vault Night Navy** (#14294a): the pressed and hover state of primary buttons, and full-bleed dark bands such as
  the landing's "statement" section and the login aside.

### Tertiary
- **Settled Green** (#047857, on #d9f2e6): paid and settled money. Used for paid tags, confirmed payments and the
  settled invoice stub.
- **Amber Pending** (#854d0e, on #fdf0cc): partial payments, simulated (sandbox) notices and warnings that need
  attention but aren't failures.
- **Alarm Red** (#b91c1c, on #fde4e4): overdue invoices, overpayments to refund, errors and destructive outcomes.

### Neutral
- **Ink** (#0f172a): body text.
- **Slate Muted** (#475569): secondary text, labels for definitions, and table headers.
- **Cool Paper** (#f4f7fa): the page background, and selected rows.
- **Card White** (#ffffff): cards, panels, inputs and the invoice document.
- **Hairline** (#d5dde6): dividers, card borders and row separators.
- **Field Stroke** (#7f8ea1): input and secondary-button borders, and the invoice's dashed stub line.
- **Navy Wash** (#e6edf5): tinted areas such as the new-invoice form, info notices, the active filter and the
  pending tag.
- **Focus Blue** (#2563eb): the keyboard focus ring only.

### Named Rules
**The Green Means Paid Rule.** Settled Green appears only where money is settled. It is never used for a button,
generic success, a link or decoration.

**The One Hue Rule.** Navy is the only brand hue. New UI takes structure and emphasis from navy and the neutrals,
never from a new accent.

## Typography

**Display Font:** IBM Plex Sans (with system-ui, sans-serif)
**Body Font:** IBM Plex Sans (with system-ui, sans-serif)
**Label/Mono Font:** IBM Plex Mono (with ui-monospace, monospace)

**Character:** an engineered grotesque paired with its own monospace. It reads like a technical form: plain words,
exact numbers. The loaded weights are 400, 500, 600 and 700 for Sans, and 400 and 600 for Mono.

### Hierarchy
- **Display** (700, clamp(2.6rem, 7vw, 4.6rem), 1, −0.045em): the landing's hero headline only, in navy.
- **Headline** (700, 2rem, 1.15): page titles in the app ("Cobranza"). The payment page uses 2.6rem.
- **Title** (700, 1.3rem, 1.15): panel headings such as the invoice detail. Landing section heads use
  clamp(1.75rem, 4vw, 2.5rem).
- **Body** (400, 1rem, 1.5): all running text. Long text is capped at 60–65ch, and the landing lead at 34em.
- **Label** (600, 0.875rem): status tags, small print and table headers (500, 0.9rem, muted). Form labels use 500 at
  1rem.
- **Figure** (Mono 600, tabular): dashboard totals at 1.6rem, amounts in tables and forms, folios and codes.

### Named Rules
**The Tabular Money Rule.** Every amount, folio, UUID, CLABE and tracking key is set in Plex Mono with tabular
figures (the `num` class or `<code>`), so digits align in columns.

**The Two Families Rule.** Only IBM Plex Sans and IBM Plex Mono. No third family, including on the landing.

## Layout

The content column is a single centered wrapper (max-width 1120px) with side gutters of at least 16px that also clear
the safe areas. The app is mobile-first and widens at fixed points:
- **760px:** the new-invoice form becomes a 4-column grid and the invoice list becomes a real table.
- **1000px:** the selected invoice opens a 340px detail panel beside the list.
- **900px:** the login gains its navy aside.

Spacing runs on a loose 4px base: 4–8px inside controls, 16–20px between fields and inside panels (1.25rem), and
48px or more between landing sections (4–4.5rem). Groups are laid out with grid or flex and `gap`, not margins.
Reading text is capped at 60–65ch.

## Elevation & Depth

The incumbent is flat: depth comes from tonal steps (cool paper → white card → navy wash) and 1px hairlines. Subtle
layering is allowed. Soft, low-contrast shadows may lift surfaces that genuinely float above the page, such as the
invoice shown as an object on the landing, popovers, menus and dialogs. Panels in the normal flow stay flat. Today
only one shadow exists.

### Shadow Vocabulary
- **Document lift** (`box-shadow: 0 18px 40px -24px rgb(20 41 74 / .45)`): the invoice document on the landing. A
  long, soft drop tinted with Vault Night Navy, never grey-black. New floating layers should derive from it: same tint,
  shorter offset.

### Named Rules
**The Float-Only Shadow Rule.** A shadow means "this sits above the page". Cards, panels, tables and forms in the
normal flow get hairlines, not shadows.

## Shapes

Near-square, printed-form geometry:
- **Corners:** controls (buttons, inputs, filter pills) round to 4px, and status tags to 2px. Cards and panels have
  square corners with a 1px hairline border.
- **Dividers:** hairlines carry structure. Rows, the invoice's definition list and dashboard groups are separated by
  1px rules.
- **Recurring forms:**
  - the invoice's 2px dashed tear line above the payment stub;
  - the 2px navy top rule on the landing's numbered steps;
  - the 8px circular status glyph.
- **Logo:** the only full circle, the Cerradura C (`assets/brand/`).

## Components

### Buttons
Precise and plain, like controls on a printed form.
- **Shape:** gently squared (4px), at least 44px tall, 600 weight, 1rem.
- **Primary:** navy fill with white text. Hover moves to Vault Night Navy.
- **Secondary:** white with a 1px field-stroke border and navy text. Hover adds a navy wash and a navy border, and
  pressing shows a hairline fill.
- **Disabled:** 55% opacity and a not-allowed cursor.
- **Link button:** underlined navy text (offset 3px), 600 weight, with a 44px touch height. Used for secondary actions
  such as "Crear cuenta" and the folio links.
- **Transitions:** background and border color only, 0.18s.

### Status Tags (signature component)
The ledger's state marks. Each tag pairs a word with an 8px glyph whose shape encodes the state, so the state reads
even in greyscale:
- **Por cobrar:** navy on navy wash, hollow ring.
- **Pagada:** green on green wash, filled dot.
- **Parcial:** amber on amber wash, half-filled dot.
- **Vencida:** red on red wash, dotted ring.
- **De más:** red on red wash.
- **Cancelada:** muted on cool paper, dashed ring and struck-through text.

Tags use the 2px radius, 0.875rem at 600 weight, and padding of 2px by 9px.

### Inputs / Fields
- **Style:** white fill, 1px field-stroke border, 4px radius, at least 44px tall, 8px by 12px padding. Labels sit
  above the field in 500 weight, with a 0.35rem gap.
- **Amounts:** set in Plex Mono.
- **Focus:** the global 3px Focus Blue outline, offset 2px.
- **Error:** an Alarm Red message below the form, with `role="alert"`.

### Cards / Containers
- **Panels and lists:** white background, 1px hairline border, square corners, 20px padding. They stay flat in the
  normal flow.
- **Tinted sections:**
  - **Navy wash:** the new-invoice form and info notices.
  - **Amber wash:** demo and sandbox notices.
  - **Cool paper:** the push and reminder blocks inside a panel.

### Navigation
- **Top bar:** the brand mark (26px Cerradura C plus "Clavis" in 600) on the left and actions on the right. There is
  no persistent sidebar.
- **Invoice filters:** a row of pill buttons with counts. The active one gets navy text on navy wash in 600; inactive
  ones are muted and turn cool paper on hover.

### Invoice Document (signature component)
The landing's sample invoice is the product's emblem:
- **Body:** a white sheet with the document lift, a folio header and a definition list on hairlines.
- **Stub:** separated by a 2px dashed tear line and tinted navy wash. It holds the QR.
- **Paid state:** the stub turns settled-green wash and the QR fades to 35%.

## Do's and Don'ts

### Do:
- **Do** take structure and actions from Ledger Ink Navy (#1e3a5f), with hover on Vault Night Navy (#14294a).
- **Do** set every amount, folio, UUID, CLABE and tracking key in IBM Plex Mono with tabular figures.
- **Do** give every money state a glyph and a word, as in the status tags, in addition to its color.
- **Do** keep controls at least 44px tall with 4px corners, and separate areas with 1px hairlines (#d5dde6).
- **Do** reserve shadows for layers that float above the page, tinted with Vault Night Navy, as in the document lift.
- **Do** keep motion short and explanatory: arrivals rise 6px over 0.28s on `cubic-bezier(0.16, 1, 0.3, 1)`, state
  changes fade, and the one authored moment is the settle (a paid row flashes Settled Green and its tag stamps in).
- **Do** show a spinner and a present-tense label ("Timbrando factura…") on the button that waits on the server; never
  just grey it out.
- **Do** honor `prefers-reduced-motion`: movement becomes a fade, while color changes and spinners (slower) remain,
  because they carry state.

### Don't:
- **Don't** use green outside paid or settled money. No green buttons, links or generic success states.
- **Don't** communicate a state by color alone.
- **Don't** add decorative gradients, glows, glassmorphism, frosted blur or decorative illustration. The half-dot of
  the partial tag is a state glyph, not decoration.
- **Don't** introduce a typeface other than IBM Plex Sans and IBM Plex Mono.
- **Don't** introduce a second brand hue or recolor the Cerradura C outside the palette in `assets/brand/README.md`.
