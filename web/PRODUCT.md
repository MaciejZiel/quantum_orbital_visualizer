# Product

<!-- impeccable:product-schema 1 -->

Facts below come from the repository (README, `src/`) and the owner's written brief for the
browser version. Lines marked *(inferred)* were not confirmed in an interview.

## Platform

web

## Stack

Vite + React 19 + TypeScript, raw WebGL2 for drawing, Web Workers for sampling. Chosen by the
developer under a delegated brief; reasons are in the README.

## Users

- Recruiters and engineers who open the GitHub Pages link from the repository, usually on a
  laptop, sometimes on a phone. They decide in about a minute whether the author can build
  and explain something real. *(inferred from the brief: "this repo is for recruiters")*
- Students and curious readers who want to see what an orbital looks like and why the
  lobes have different colours.

## Product Purpose

Draw hydrogen orbitals as clouds of points sampled from |ψ<sub>nlm</sub>|², the same physics
as the desktop app, in a browser tab with no install, and go one step further than the
desktop app: superpositions of two states evolving in time, and the photon they emit.
Success: changing n, l or m never freezes the page, two million points orbit at 60 fps on an
integrated GPU, and a reader can tell from the page alone what the colours and brightness
mean and why a 2p + 3d superposition glows red.

## Positioning

The cloud is not an artist's blob: every point is a position drawn from the exact
probability density, by the same inverse-CDF tables as the Python app, and the tests check
the TypeScript port against values the Python code writes out. The page can show its own
proof (sampled radii against the analytic r²R²).

## Operating Context

Opened from a README link or a portfolio list, read for a minute, poked at (presets, n/l/m,
drag to orbit), then closed. No account, no data leaves the browser.

## Capabilities and Constraints

- States up to n = 7, l from 0 to n − 1, m from −l to l, nuclear charge Z from 1 to 10.
- Real orbitals (p<sub>x</sub>, d<sub>xz</sub>, ...): the sign of m picks cos or sin.
  No Condon–Shortley phase, so p<sub>x</sub> is positive on +x.
- Colour = sign of ψ (orange ψ > 0, blue ψ < 0), lightness = |ψ|² relative to the cloud's
  90th percentile. These meanings are fixed by the desktop app and must not change.
- Drawn size grows with the cube root of real size; the true size must be stated.
- Needs WebGL2. Without it the page must say so and still explain the physics.
- One electron only: no many-electron atoms or spin. Time evolution only for a superposition
  of two bound states, ψ(t) = aψ<sub>A</sub> + bψ<sub>B</sub>e<sup>−iΔE t/ħ</sup>, with Bohr
  energies (infinitely heavy nucleus).
- In a superposition the hue turns with the phase of ψ relative to state A; it is exactly
  the desktop orange and blue at phase 0 and π.

## Evidence on Hand

- Python test suite (`tests/`) and the fixture script `web/scripts/make_fixtures.py`.
- Desktop screenshot and GIF in `docs/`.
- No users, metrics or testimonials exist; none may be invented.

## Product Principles

1. The physics is the authority: every visual meaning traces back to a formula in the code.
2. Show, then explain in one short paragraph; never a wall of text over the canvas.
3. Interaction never waits on computation.
4. Claims on the page are only those the repository can back with a test or a measurement.

## Accessibility & Inclusion

Phase colours are an orange/blue pair that stays distinct for the common colour-vision
deficiencies, and the legend names them in words. Keyboard control of every input and of the
camera; respects `prefers-reduced-motion` (no auto-rotation, no morphs, time starts paused).
