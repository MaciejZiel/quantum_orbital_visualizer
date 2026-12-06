---
name: Quantum Orbital Visualizer (web)
description: Hydrogen orbitals as point clouds, set like a figure plate in a physics journal.
colors:
  plate: "#0b0c0e"
  plate-rule: "#2a2e33"
  plate-text: "#d9dcd6"
  paper: "#eef0ec"
  paper-2: "#e3e6e1"
  ink: "#16191d"
  ink-2: "#4a5058"
  rule: "#c4c9c2"
  positive: "#ffb352"
  negative: "#6bb8ff"
  positive-ink: "#9a4f00"
  negative-ink: "#1f5fa8"
  danger-ink: "#a3261b"
typography:
  display:
    fontFamily: "'STIX Two Text', 'STIX Two', Cambria, serif"
    fontSize: "2.25rem"
    fontWeight: 500
    lineHeight: 1.05
    letterSpacing: "-0.01em"
  title:
    fontFamily: "'STIX Two Text', Cambria, serif"
    fontSize: "1.375rem"
    fontWeight: 600
    lineHeight: 1.2
  body:
    fontFamily: "'STIX Two Text', Cambria, serif"
    fontSize: "1.0625rem"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "'Atkinson Hyperlegible Next Variable', system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 500
    lineHeight: 1.25
  data:
    fontFamily: "'Atkinson Hyperlegible Next Variable', system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.3
rounded:
  none: "0px"
  sm: "2px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "40px"
components:
  segment:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    height: "36px"
  segment-selected:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    height: "36px"
---

# Design System: Quantum Orbital Visualizer (web)

## Overview

The page is a figure plate from a physics journal. The orbital sits on a dark photographic
plate, the way Harvey White's 1931 long-exposure photographs of orbital models sat on the
page of the Physical Review, and everything else is set on the page around it: a caption
that numbers and describes the figure, a second figure with the radial distribution, and
the controls in the margin.

Dark plate, light page. The plate is dark because the points are added light and need a
dark field. The page is light because a reader takes it in at a desk in a lit room, and
captions read best as ink on paper. The split is the composition: one hard edge between
plate and page, no panels floating over the canvas.

Mode: Operate. The canvas is the hero, the controls are standard web controls, and the
world lends only type, palette, density and one signature move.

**Signature move: the live caption.** The figure is captioned like a journal figure,
"Fig. 1. 3d xz (n = 3, l = 2, m = 1) ...", and the caption carries the run's real numbers:
how many positions have landed, how long the workers took, the true size via a scale bar on
the plate. While a new state is sampling, the count in the caption climbs as the plate fills.

Refused: the dark dashboard with neon glow, glass panels over a starfield, purple
"quantum" gradients, cream lab-notebook paper with a typewriter face, monospace costume.

## Colors

Restrained, with the data colours doing the real work.

### Primary

- **Ink** `#16191d` on **Paper** `#eef0ec`: all text and controls on the page. Selected
  segments invert to paper-on-ink, like a filled box on a printed form.

### Neutral

- **Plate** `#0b0c0e`: the canvas field, the desktop app's clear colour.
- **Plate text** `#d9dcd6` and **plate rule** `#2a2e33`: scale bar and axis labels drawn on
  the plate.
- **Ink 2** `#4a5058`: secondary text on paper (7:1).
- **Rule** `#c4c9c2`: hairlines between groups.

### Data

- **Positive** `#ffb352` / **Negative** `#6bb8ff`: the bright ends of the desktop phase
  colours, used on the plate and in legend swatches.
- **Positive ink** `#9a4f00` / **Negative ink** `#1f5fa8`: the same hues dark enough for
  text and chart strokes on paper (≥ 4.5:1).

### Named Rules

- Orange and blue mean the sign of ψ and nothing else. No UI state borrows them.
- Never pure black or white.

## Typography

STIX Two Text is the face the STM publishers (APS, AIP and others) commissioned for
journals; its math italic and Greek make ψ, ⟨r⟩ and a₀ look typeset rather than typed. It
carries headings, captions and the explanation. Atkinson Hyperlegible Next carries labels,
buttons and numbers: legible at small sizes, with clear 1/l/I and 0/O, tabular figures in
data.

### Hierarchy

- Display, 2.25rem STIX: the current state, "3d xz".
- Title, 1.375rem STIX semibold: section heads in the margin.
- Body, 1.0625rem STIX: caption and explanation, measure ≤ 68ch.
- Label, 0.9375rem Atkinson medium: control names, buttons.
- Data, 0.9375rem Atkinson with `tabular-nums`: counts, timings, fps.

## Layout

- ≥ 900 px wide: page column on the left (360–400 px), plate fills the rest, full height.
  The caption sits on the page under the state title, not on the plate.
- < 900 px: plate on top (62svh), page below it, scrolling.
- Spacing steps 4/8/16/24/40. Groups tight (8), sections apart (24–40).

## Elevation & Depth

Flat. No shadows. Separation by hairline rules and the plate edge.

## Shapes

Square segments, 2 px radius on standalone buttons, focus ring 2 px ink with 2 px offset
(paper-coloured on the plate).

## Components

- **Segmented radio groups** for n, l, m and point count: native radio inputs, one square
  cell per allowed value, so the valid range is visible as the set of cells.
- **Presets**: a wrapping row of the same segments, labelled with the orbital name.
- **Stepper** for Z: minus, value, plus.
- **Caption** (signature): numbered, STIX body, live counts in tabular Atkinson.
- **Radial figure**: SVG, analytic r²R² as an ink line, sampled histogram as bars, radial
  nodes marked.

## Do's and Don'ts

### Do:

- Put every number on the page next to its unit and where it came from.
- Keep the plate free of UI except the scale bar and the axis triad.

### Don't:

- Overlay translucent panels on the canvas.
- Add glows, gradients, or motion that is not a state change or the user's own camera.
