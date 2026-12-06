---
name: Quantum Orbital Visualizer (web)
description: Hydrogen orbitals as light on a full-bleed dark plate, captioned like a journal figure.
colors:
  plate: "#0b0c0e"
  surface: "#111316"
  surface-2: "#16191d"
  rule: "#262a2f"
  rule-strong: "#3a3f46"
  ink: "#e9e6df"
  ink-2: "#aeb2b6"
  ink-3: "#868b91"
  positive: "#ffb352"
  negative: "#6bb8ff"
typography:
  display:
    fontFamily: "'STIX Two Text', 'STIX Two', Cambria, serif"
    fontSize: "2.75rem"
    fontWeight: 500
    lineHeight: 1.02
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
    lineHeight: 1.5
  caption:
    fontFamily: "'STIX Two Text', Cambria, serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.35
  label:
    fontFamily: "'Atkinson Hyperlegible Next Variable', system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.25
rounded:
  sm: "2px"
  md: "4px"
spacing:
  s1: "4px"
  s2: "8px"
  s3: "12px"
  s4: "16px"
  s5: "24px"
  s6: "32px"
  s7: "48px"
motion:
  ease-out: "cubic-bezier(0.23, 1, 0.32, 1)"
  ease-in-out: "cubic-bezier(0.77, 0, 0.175, 1)"
  ease-drawer: "cubic-bezier(0.32, 0.72, 0, 1)"
components:
  segment:
    backgroundColor: "transparent"
    textColor: "{colors.ink-2}"
    rounded: "{rounded.md}"
    height: "36px"
  segment-selected:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.plate}"
  button:
    backgroundColor: "{colors.surface-2}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    height: "36px"
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.plate}"
---

# Design System: Quantum Orbital Visualizer (web)

## Overview

The canvas is the hero. The orbital fills the whole window as light on a dark photographic
plate, the way Harvey White's 1931 long exposures of orbital models looked in the Physical
Review. Everything else is set around it with a journal's restraint: a numbered caption
that carries the run's real numbers, small numbered figures in the margin, and plain
controls.

Two registers, kept apart:

- **The plate is cinematic.** Points are additive light in a half-float buffer, tone mapped
  like film (1 − e^(−x)), with a depth cue and a little bloom that reads as glow from dense
  regions, not as an effect. Morphs, time evolution and the photon emission all happen here.
- **The text and UI are a journal page.** STIX for anything a reader reads, quiet labels,
  hairline rules, no decoration. The UI never competes with the plate.

Mode: Operate. Standard web controls; the world lends type, palette, density and one
signature move.

**Signature move: the live caption.** "Fig. 1 2 000 000 positions from |ψ|², sampled in
380 ms on 4 workers." The caption, the scale bar and the metrics (fps, GPU ms, GPU name)
are real measurements of this run, not decoration.

Refused: neon dashboards, glass panels, starfields, purple "quantum" gradients, monospace
costume, eyebrow labels over headings, hero metrics.

## Colors

The data colours do the real work. Everything else is neutral and warm-grey.

- **Plate** `#0b0c0e`: the canvas field, the desktop app's clear colour.
- **Surface** `#111316` / **Surface 2** `#16191d`: selected cards, buttons, the mobile sheet.
- **Rule** `#262a2f` / **Rule strong** `#3a3f46`: hairlines, borders, hover borders.
- **Ink** `#e9e6df`: primary text, selected segments (inverted to plate on ink).
- **Ink 2** `#aeb2b6`: captions and secondary text. **Ink 3** `#868b91`: labels, units, notes.
- **Positive** `#ffb352` / **Negative** `#6bb8ff`: the bright ends of the desktop phase
  colours. In a superposition the hue turns with the phase of ψ in OKLab, and is exactly
  these two colours at phase 0 and π.

### Named rules

- Orange and blue mean the sign (or phase) of ψ and nothing else. No UI state borrows them.
- The photon swatch is the only other hue: the wavelength's own colour, from a CIE fit.
- Never pure black or white.

## Typography

STIX Two Text was commissioned by the STM publishers for journals; its math italic and
Greek make ψ, ⟨r⟩ and a₀ look typeset. It carries the state name, captions, figure text,
readout values and the explanation. Atkinson Hyperlegible Next carries labels, buttons,
segment values and metrics. Its zero is slashed, which suits controls but not prose, so
numbers inside sentences stay in STIX.

| Role | Face | Size |
| --- | --- | --- |
| State name (h1) | STIX 500 | 2.5rem, "Hydrogen" lead in ink 3 |
| Tour step | STIX 500 / STIX | 1.75rem title, 1.1875rem text, measure ≤ 34ch |
| Drawer headings | STIX 600 | 1.375rem |
| Explanation | STIX | 1.0625rem, measure ≤ 68ch |
| Captions, readout | STIX | 0.9375–1rem, tabular figures |
| Labels, buttons | Atkinson 500 | 0.875–0.9375rem |
| Figure numbers, metrics | Atkinson 600 / 400 | 0.8125rem |

## Layout

- **≥ 900 px:** the canvas is fixed and full-bleed and the cloud fills most of it. A top
  bar holds the masthead (left) and Explore, the mode switch, Pin panels and How this works
  (right). Two rails, controls on the left (344 px) and figures on the right (332 px), start
  tucked into the screen edges with a small tab each; hovering or focusing a rail slides it
  in (420 ms drawer curve) with its gradient scrim, and Pin panels keeps both open. A bottom
  bar holds the caption, Measure position above the scale bar, and the metrics. Soft dark
  bands behind the top and bottom bars keep their text legible when the cloud fills the
  frame. "How this works" opens a drawer from the right.
- **Explore:** the rails give way to the tour, in the left column, vertically centred; the
  plate keeps the centre. Back, step dots and Next sit under the text.
- **H₂⁺:** the left rail holds the orbital switch (σ / σ*), the proton distance slider and a
  short note; the right rail holds the energy curve (Fig. 2) with a dot that follows the
  protons on screen, and the LCAO-versus-exact note. Protons are small warm-white markers.
- **< 900 px:** masthead at the top with Explore beside it, caption, scale bar and Measure
  over the plate, and a bottom sheet with State, Figures and About tabs. The tour replaces
  the sheet with its own bottom card.
- A rail that overflows scrolls, and fades out at the bottom until it is scrolled to the end.
- The linked figures (angular glyphs, slice plane) are WebGL, drawn on a transparent canvas
  layered above the panels and clipped to the rail or sheet that holds them.
- Spacing scale 4/8/12/16/24/32/48. Inside a group 6–12, between groups 24, rail padding 32.

## Elevation & depth

Flat UI. Depth lives only on the plate (depth cue, bloom). Separation by hairlines, scrims
and the drawer's own surface.

## Shapes

4 px radius on segments, buttons, chips and cards; 2 px on figure frames. Focus ring: a
2 px ink outline with offset, or an inset ring on the canvas.

## Components

- **Segmented radio groups** for n, l, m, mode, points and cut: native radios, a sliding
  indicator (240 ms ease-out) under the checked cell. Forbidden values are visible and
  disabled, so the valid range is the set of enabled cells.
- **State cards** (superposition): ψA and ψB with their names. Pressing one opens its n/l/m
  editor below; pressing it again closes it.
- **Chips** for presets and pairs, with a note on the right (line name, wavelength).
- **Readout**: a two-column definition list in STIX, then a 380–750 nm spectrum with the
  Balmer lines and the photon marker.
- **Figures**: Fig. 2 radial r²R² (analytic line, sampled histogram, nodes, ⟨r⟩); Fig. 3
  angular glyph(s); Fig. 4 slice plane with ψ = 0 contours. In a superposition Fig. 3 holds
  both glyphs and the slice.
- **Caption** (signature): numbered, live counts and timings.

## Motion

Every motion is a state change or the user's own hand.

| What | Duration | Easing |
| --- | --- | --- |
| Orbital morph (same point count) | 900 ms | ease-out expo, per point by quantile |
| Cloud fade (point count changed) | 450 ms | ease-out |
| Reset view | 650 ms | ease-in-out |
| Flick inertia | τ = 0.3 s | exponential |
| State name enter | 320–420 ms | ease-out, blur 6 px and 6 px rise → 0 |
| Segment indicator | 240 ms | ease-out |
| Press | 160 ms | scale 0.97 (0.98 on cards) |
| Drawer | 420 ms in / 300 ms out | ease-drawer |
| Sheet | 460 ms in / 300 ms out | ease-drawer |
| Editor reveal | 220 ms | ease-out, 6 px rise |
| Photon emission | e^(−t/2.2 s), 11 s | physical decay |
| First load: camera fly-in / condense from dust | 2800 / 2400 ms | ease-out cubic |
| Idle orbit | 9°/s, eases in over 2.5 s after 2.5 s without input | smoothstep |
| Wheel zoom | τ = 90 ms, towards the cursor | exponential in log zoom |
| Rail peek | 420 ms in | ease-drawer |
| Tour step text | 380–480 ms, 60 ms stagger | ease-out, 8 px rise |
| Tour reveal (point count) | 1.2–4.5 s, longer for bigger jumps | ease-in-out in log count |
| Measurement: collapse / hold / spread | 380 ms / 1.4 s / 1.1 s | ease-in / – / ease-out expo |

Hover styles only under `(hover: hover) and (pointer: fine)`. Keyboard actions on the canvas
are not animated beyond the camera itself.

**Reduced motion:** no fly-in or condense, no morphs (the new cloud replaces the old), no
auto-rotate, wheel zoom and tour reveals jump, a measurement shows the point without the
collapse and spread, transitions
limited to opacity and colour, the radial curve does not tween. Time evolution is the content,
so it stays, but starts paused: it runs when the user presses Run.

## Do's and don'ts

### Do

- Put every number next to its unit and where it came from.
- Keep the plate free of UI except the scale bar.
- Let figures update live with the plate (glyphs turn with the camera, the slice and the
  radial curve breathe with the beat).

### Don't

- Put translucent glass panels over the canvas or use glows in the UI.
- Animate anything that is not a state change, the user's camera, or physics.
