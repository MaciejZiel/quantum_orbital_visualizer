# Quantum Orbital Visualizer

A desktop app that draws hydrogen orbitals as clouds of points. Each point is a position
drawn at random from |ψ<sub>nlm</sub>|², so dense regions are where the electron is likely
to be and the gaps are the nodes. Pick n, l and m (or a preset), and the cloud is resampled;
drag to orbit around it.

![Rotating 2p z, 3d z², 3d xz, 4f z³ and 5d z² clouds](docs/orbitals.gif)

![The app showing the 7s orbital with its six radial nodes](docs/screenshot.jpg)

## How the sampling works

The wavefunction separates into a radial part and an angular part,
ψ = R<sub>nl</sub>(r) · Y<sub>lm</sub>(θ, φ), so each coordinate can be drawn on its own:

- r from r² R<sub>nl</sub>², with R built from the associated Laguerre polynomial
  (three-term recurrence) and normalised in closed form,
- cos θ from the associated Legendre polynomial P<sub>l</sub><sup>|m|</sup> squared,
- φ from cos²(mφ) for m > 0 and sin²(|m|φ) for m < 0.

Each density is tabulated on a grid (8192 points for r, 4096 for θ and φ), turned into a
cumulative distribution, and inverted with `np.interp` against uniform random numbers.
That is `orbital_sampler.py`; 120k points take 50–150 ms on my laptop depending on load.

Colour and point size come from |ψ|² evaluated at each sampled point, on a ramp from violet
(sparse) through coral to pale yellow (dense).

## What the tests check

The tests compare the sampler with results that have closed forms (lengths in Bohr radii):

- ⟨r⟩ = (3n² − l(l+1)) / 2Z and ⟨r²⟩ = n²(5n² + 1 − 3l(l+1)) / 2Z² for eight states
  from 1s to 7s, from 200k samples each (within 1% and 2%),
- R<sub>nl</sub> integrates to 1 and has n − l − 1 nodes; samples avoid the 3s node,
- every Y<sub>lm</sub> up to l = 4 is normalised, pairs are orthogonal, and the low ones
  match their textbook formulas,
- p<sub>x</sub>, p<sub>y</sub>, p<sub>z</sub> lie along their axes, and d<sub>xy</sub> is
  d<sub>x²−y²</sub> turned by 45°,
- brightness follows the density for m < 0 as well as m > 0 (it used to be inverted),
- invalid (n, l, m) such as l = n or |m| > l raise a `ValueError`,
- presets set the right state from any starting state, and the point slider waits until
  you stop dragging before it resamples.

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

The widget tests run with `QT_QPA_PLATFORM=offscreen`. The OpenGL drawing itself is not
tested automatically; I checked it by hand on a HiDPI Wayland session (screenshots above).

## Running it

Needs Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run qov
```

`python run_qov.py` runs it from the checkout without installing; on Linux it tries the
Wayland plugin first and falls back to xcb if Qt cannot open a window there.

The app draws with OpenGL 3.3 (ModernGL point sprites, additive blending). If it cannot
get a context, it switches to a NumPy rasteriser that draws at most 12k points, and the
panel says so and why. `QOV_FORCE_SOFTWARE=1` starts in the software renderer.

Controls: left drag orbits, right or middle drag pans, the wheel zooms. "New seed" draws a
different sample of the same state.

## Limitations

- One electron only: hydrogen and hydrogen-like ions (the Z field). No many-electron atoms,
  spin, fine structure or time evolution.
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

## Layout

```text
src/quantum_orbital_visualizer/
  orbital_sampler.py    R_nl, Y_lm, inverse-CDF sampling, colours
  orbital_parameters.py State dataclass and presets
  camera.py             Orbit camera shared by both renderers
  interaction.py        Mouse orbit/pan/zoom and auto-rotation
  renderer_widget.py    ModernGL renderer (QOpenGLWidget)
  viewport_widget.py    Renderer choice, software rasteriser, fallback
  control_panel.py      Quantum numbers, presets, view and appearance controls
  main_window.py        Window layout and styles
run_qov.py              Launcher for running from a checkout
tests/                  Physics, sampler, camera, widget and launcher tests
```

## License

MIT, see [LICENSE](LICENSE).
