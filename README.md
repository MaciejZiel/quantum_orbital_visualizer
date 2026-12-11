# Quantum Orbital Visualizer

[![CI](https://github.com/MaciejZiel/quantum_orbital_visualizer/actions/workflows/ci.yml/badge.svg)](https://github.com/MaciejZiel/quantum_orbital_visualizer/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/MaciejZiel/quantum_orbital_visualizer)](LICENSE)

Hydrogen orbitals drawn as clouds of points. Each point is a position drawn at random from
|ψ|², so dense regions are where the electron is likely to be and the dark gaps are the
nodes. Orange means ψ > 0 and blue means ψ < 0.

It started as a desktop app (Python, PySide6, ModernGL), which is still here. The browser
version in [`web/`](web) uses the same physics and adds what the desktop app cannot do:
a short guided tour, superpositions of two states that evolve in time, the photon they
emit, and a button that measures where the electron is.

**Open it: [quantum.maciejzielinski.dev](https://quantum.maciejzielinski.dev/)**

![The page loads, the cloud condenses out of dust, and the Explore tour starts: a dozen single positions of a 2p electron, then two million of them, then a 3d orbital, then 3d + 2p decaying with the 656 nm Balmer α line lit](docs/web.gif)

## The browser version

The cloud fills the page. On first load the camera flies in while the points condense out
of loose dust; when you leave it alone it turns slowly. The controls sit in two rails
tucked into the screen edges: hover or focus a rail to look in, or pin both with
**Pin panels**.

**Explore** is a guided tour in seven steps, and the cloud follows each one: a dozen single
positions of one electron, the probability cloud they build up, shape and sign, nodes seen
in a slice, a superposition breathing, the photon it emits, and the four visible Balmer
lines.

**H₂⁺** puts one electron around two protons. The bonding orbital σ is
1s<sub>A</sub> + 1s<sub>B</sub> and piles charge between them; the antibonding σ* is
1s<sub>A</sub> − 1s<sub>B</sub> and has a node in the middle. The protons fly in from 9 a₀
when the mode opens, a slider sets their distance, and the energy curve beside it follows.
This is the LCAO approximation, and the page says so: it puts the bond at 2.49 a₀ and
1.76 eV, while the exact answer is 2.00 a₀ and 2.79 eV. The cloud is the hydrogen 1s
sample, half of it moved onto each proton and thinned by rejection to (ψ<sub>A</sub> ±
ψ<sub>B</sub>)², the same trick as for superpositions.

**Measure position** draws one position from |ψ|² (from the points already sampled, with
the same acceptance test the shader uses for a superposition). The cloud falls into that
point with a flash, the page prints its distance from the nucleus, and the cloud spreads
out again. It is one sample of the distribution, not a simulation of the measurement
itself.

Pick n, l and m, or one of the presets. The cloud morphs into the new state: point i of the
new cloud uses the same random numbers as point i of the old one, so it slides from its
place in one distribution to the same place in the other.

Switch to **Superposition** and the page draws ψ(t) = a ψ<sub>A</sub> + b ψ<sub>B</sub>
e<sup>−iΔE t/ħ</sup>. If the two energies differ, the density sloshes back and forth once
per beat. If the two states also differ by Δl = ±1, the centre of charge swings with it.
That oscillating dipole is what radiates light, and the panel shows the photon: its energy,
its wavelength on the visible spectrum next to the Balmer lines, the dipole matrix element
and the lifetime of the upper state on that channel. **Emit a photon** lets the upper state
decay on screen. For 2p + 3d it is Hα, 656 nm, the red line of hydrogen.

Three small figures follow the cloud: the radial probability r²R² (with the sampled radii
as bars), the angular part |Y<sub>lm</sub>| as a surface that turns with the camera, and a
slice through the nucleus that shows where ψ = 0. The whole view is in the URL, so a link
opens the same state, for example
[`#p=2,1,1+4,2,1`](https://quantum.maciejzielinski.dev/#p=2,1,1+4,2,1)
for Hβ.

Drag to turn the cloud, right-drag or Shift-drag to pan, scroll or pinch to zoom,
double-click to reset. The wheel zooms smoothly towards the cursor, from a whole 7s cloud
down to the inside of one lobe; points grow a little as you close in so a close view stays
dense. On the keyboard: arrows turn, Shift with arrows pans, + and − zoom, 0 resets, M
measures. The View panel sets the point count (500 000 to 4 000 000; 2 000 000 on a
desktop, 500 000 on a phone), the point size and the brightness.

### How it works

- Web Workers sample the cloud. Each coordinate has its own inverse-CDF table: r from
  r²R<sub>nl</sub>², cos θ from the associated Legendre function squared, φ from cos² or
  sin² of mφ. These are the same tables as the desktop app.
- The first 131 072 points are drawn while the rest arrive. The workers hand over their
  Float32Arrays without copying.
- WebGL2 draws every point as an additive sprite into a half-float buffer. The buffer is
  tone mapped like film exposure (1 − e<sup>−x</sup>), with a little bloom and a depth cue.
- A superposition is sampled once, half from each state. Each frame, a point is kept with
  probability |ψ(t)|² divided by a bound on the mixture density. That is exact rejection
  sampling of |ψ(t)|². Every point has a fixed random number, so points stay put and only
  appear or vanish where the density moves.
- Energies, wavelengths, dipole matrix elements and lifetimes are computed in the page.
  The dipole moment is a numerical integral; the lifetime uses the Einstein A coefficient.

### Conventions

- Lengths in Bohr radii a₀. Energies E<sub>n</sub> = −Z²/2n² hartree, with an infinitely
  heavy nucleus. With the proton's real mass Hα is 656.5 nm; the page says 656.1 nm.
- Wavelengths are in vacuum.
- Real orbitals: m > 0 uses cos mφ, m < 0 uses sin |m|φ. There is no Condon–Shortley phase,
  so p<sub>x</sub> is positive on +x.
- Colour is the sign of ψ. In a superposition ψ is complex and the hue turns with its phase
  relative to state A. At phase 0 and π the colours are exactly the desktop orange and blue.
- Drawn sizes grow with the cube root of the real size. The scale bar shows the real size.

### Measured speed

On my laptop (Core i5-13500H with Iris Xe graphics, Linux), production build, headless
Chromium on the GPU at 1440×900 and 1×, median of three loads, measured with
`npm run measure`:

| Scene | Points | Sampling | Frame rate | GPU time per frame |
| --- | ---: | ---: | ---: | ---: |
| 3d xz | 500 000 | 532 ms | 60 fps | 2.8 ms |
| 3d xz | 1 000 000 | 570 ms | 60 fps | 4.1 ms |
| 3d xz | 2 000 000 | 805 ms | 60 fps | 6.2 ms |
| 3d xz | 4 000 000 | 1453 ms | 60 fps | 10.4 ms |
| 2p z + 3d z², time running | 2 000 000 | 870 ms | 60 fps | 6.4 ms |
| 2p z + 3d z², time running | 4 000 000 | 1352 ms | 60 fps | 11.1 ms |

These are with the default point size, which is larger than in the first version of the
page, at the start zoom. 8 000 000 points ran at 43 fps (20.4 ms of GPU time), so the page
stops at 4 000 000. Zoomed far into a lobe the sprites cover more of the screen and the
GPU time grows.

Sampling time runs from the request to the last point, on four workers, on a freshly
loaded page. The display refresh rate caps the frame rate. GPU time comes from
`EXT_disjoint_timer_query`; it varies by a few milliseconds between runs, and the machine
had other work running.

### Tests and build

The TypeScript port is checked against values the Python code writes out
(`web/scripts/make_fixtures.py` → `web/src/physics/fixtures/golden.json`): Laguerre and
Legendre polynomials, R<sub>nl</sub>, Y<sub>lm</sub>, the inverse-CDF tables, point clouds
from the same uniform numbers, phase colours and the camera matrices. Further tests check
⟨r⟩ and ⟨r²⟩ against closed forms, the superposition's centre of charge at t = 0 and half a
beat, Hα and Lyman α wavelengths, dipole matrix elements against closed forms, the 2p
lifetime (1.6 ns), and the URL format.

```bash
cd web
npm ci
npm test            # Vitest
npm run typecheck   # tsc --noEmit
npm run dev         # http://localhost:5173
npm run build       # static site in web/dist
```

CI (`.github/workflows/ci.yml`) runs the tests and the build on every push and pull request.

Not tested automatically: the WebGL drawing and the UI. I checked them by hand and with
headless Chromium screenshots at 1440 and 390 px wide. I have run the page in Chromium on
Linux only. It needs WebGL2; without it the page says so and still shows the radial plot.

### Stack

Vite, React 19 and TypeScript; raw WebGL2, no 3D library. The renderer needs a few things
a scene graph gets in the way of: one big vertex buffer filled in batches, additive blending
into a float target, and two small extra passes. React only handles the panels and never
renders per frame. Fonts (STIX Two Text and Atkinson Hyperlegible Next) are bundled, so the
page makes no third-party requests.

## The desktop app

The original. It draws the same clouds with ModernGL and has a NumPy software renderer as a
fallback.

![Rotating 2s, 3d z², 3d xz and 4f z³ clouds, orange where ψ > 0 and blue where ψ < 0](docs/orbitals.gif)

![The app showing 3d xz: two orange and two blue lobes, with the control panel on the left](docs/screenshot.jpg)

### How the sampling works

The wavefunction separates into a radial part and an angular part,
ψ = R<sub>nl</sub>(r) · Y<sub>lm</sub>(θ, φ), so each coordinate can be drawn on its own:

- r from r² R<sub>nl</sub>², with R built from the associated Laguerre polynomial
  (three-term recurrence) and normalised in closed form,
- cos θ from the associated Legendre polynomial P<sub>l</sub><sup>|m|</sup> squared,
- φ from cos²(mφ) for m > 0 and sin²(|m|φ) for m < 0.

Each density is tabulated on a grid (8192 points for r, 4096 for θ and φ), turned into a
cumulative distribution, and inverted with `np.interp` against uniform random numbers.
That is `orbital_sampler.py`; 120k points take 50–150 ms on my laptop depending on load.

Colour shows the sign of ψ at each point: orange where it is positive, blue where it is
negative, so you can see which lobes have opposite phase and where 2s flips sign across its
node. Lightness comes from |ψ|², relative to the 90th percentile of the cloud. The legend in
the panel says the same. The real Y<sub>lm</sub> are written without the Condon–Shortley
(−1)<sup>m</sup>, so p<sub>x</sub> is positive on +x, d<sub>xz</sub> on the +x+z side, and
so on.

Both renderers add points on top of each other, so a fixed brightness per point would wash
out compact orbitals and leave large ones dim. `exposure.py` bins the cloud on the three axis
planes and takes the densest cell (99.9th percentile); each renderer sets the per-point
brightness so that cell lands just under white.

### What the tests check

The tests compare the sampler with results that have closed forms (lengths in Bohr radii):

- ⟨r⟩ = (3n² − l(l+1)) / 2Z and ⟨r²⟩ = n²(5n² + 1 − 3l(l+1)) / 2Z² for eight states
  from 1s to 7s, from 200k samples each (within 1% and 2%),
- R<sub>nl</sub> integrates to 1 and has n − l − 1 nodes; samples avoid the 3s node,
- every Y<sub>lm</sub> up to l = 4 is normalised, pairs are orthogonal, and the low ones
  match their textbook formulas,
- p<sub>x</sub>, p<sub>y</sub>, p<sub>z</sub> lie along their axes, and d<sub>xy</sub> is
  d<sub>x²−y²</sub> turned by 45°,
- lightness follows the density for m < 0 as well as m > 0 (it used to be inverted),
- hue matches the sign of ψ, including the change across the 2s node,
- the brightest pixels of the software image stay below white for 1s, 3d and 7s,
- invalid (n, l, m) such as l = n or |m| > l raise a `ValueError`,
- presets set the right state from any starting state, and the point slider waits until
  you stop dragging before it resamples.

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

The widget tests run with `QT_QPA_PLATFORM=offscreen`; CI runs them on Python 3.12 and
3.13. The OpenGL drawing itself is not tested automatically; I checked it by hand on a HiDPI
Wayland session (screenshots above).

### Running it

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run qov
```

`python run_qov.py` runs it from the checkout without installing; on Linux it tries the
Wayland plugin first and falls back to xcb if Qt cannot open a window there.

The app draws with OpenGL 3.3 (ModernGL point sprites, additive blending). If it cannot
get a context, it switches to a NumPy rasteriser that draws at most 12k points. The bottom
of the panel names the renderer and point count ("OpenGL · 120k points"); its tooltip shows
the GPU or, for the fallback, why OpenGL was not used. `QOV_FORCE_SOFTWARE=1` starts in the software renderer.

Controls: left drag orbits, right or middle drag pans, the wheel zooms. "New seed" draws a
different sample of the same state.

### Limitations

- One electron only: hydrogen and hydrogen-like ions (the Z field). No many-electron atoms,
  spin, fine structure or time evolution (the browser version adds two-state superpositions).
- I draw the real orbitals (p<sub>x</sub>, d<sub>xz</sub>, ...), where the sign of m
  picks cos or sin. The complex e<sup>imφ</sup> states with definite L<sub>z</sub> would
  all look like rings around the z axis.
- Sizes on screen are not to scale. Real orbitals range from about 5 a₀ (1s) to 120 a₀
  (7s); I scale each one by the cube root of its size, so 7s is drawn 3× wider than 1s,
  not 26×. The ⟨r⟩ in the panel is the exact value.
- Brightness is relative within one orbital, so it cannot be compared between states.
- The software renderer is a fallback: 12k points and about 30 ms per frame while moving.
- The UI stops at n = 7. I have only run it on Linux (Mesa, Intel Iris Xe); Windows and
  macOS are untested.

### Layout

```text
web/                    The browser version (Vite, React, TypeScript, WebGL2)
  src/physics/          R_nl, Y_lm, tables, sampler, energies and dipoles, with tests
  src/sampling/         Worker pool and the sampling worker
  src/render/           Camera, WebGL2 renderer, insets, frame loop
  src/ui/               Panels, figures, spectrum
  scripts/              Python fixture export, speed measurement
src/quantum_orbital_visualizer/
  orbital_sampler.py    R_nl, Y_lm, inverse-CDF sampling, colours
  exposure.py           Peak projected density, used to set brightness
  orbital_parameters.py State dataclass and presets
  camera.py             Orbit camera shared by both renderers
  interaction.py        Mouse orbit/pan/zoom and auto-rotation
  renderer_widget.py    ModernGL renderer (QOpenGLWidget)
  viewport_widget.py    Renderer choice, software rasteriser, fallback
  control_panel.py      Quantum numbers, presets, view and appearance controls
  main_window.py        Window layout and styles
  icons/                Spin box and combo box arrows
run_qov.py              Launcher for running from a checkout
tests/                  Physics, sampler, camera, widget and launcher tests
```

## License

MIT, see [LICENSE](LICENSE).
