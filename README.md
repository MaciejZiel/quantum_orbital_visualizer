# Quantum Orbital Visualizer

Interactive desktop visualizer for hydrogen-like atomic orbitals built with Python, PySide6, NumPy, and ModernGL.

The application renders particle-based orbital clouds, lets you explore different quantum states, and falls back to a software preview mode when an OpenGL context is not available.

## Highlights

- Interactive 3D orbital viewport with orbit, pan, zoom, and auto-rotation
- Preset hydrogen states plus manual `n`, `l`, and `m` configuration
- Particle density, glow, contrast, and random seed controls
- ModernGL rendering path with a software preview fallback for limited environments
- Packaged as an installable Python project with a CLI entrypoint

## Quick Start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
qov
```

## Alternative Launch Options

Run the project directly from the repository root:

```bash
python run_qov.py
```

Force the software fallback:

```bash
QOV_FORCE_SOFTWARE=1 qov
```

Enable the OpenGL viewport when your desktop session supports it:

```bash
QOV_ENABLE_GL=1 qov
```

If Qt has trouble opening a desktop window on Linux, try:

```bash
QT_QPA_PLATFORM=wayland python run_qov.py
QT_QPA_PLATFORM=xcb python run_qov.py
```

## Controls

- Left mouse drag: orbit camera
- Right mouse drag or middle mouse drag: pan view
- Mouse wheel: zoom
- Control panel: change preset, quantum numbers, particle count, glow, contrast, and rotation speed
- `Reset View`: restore the default camera position
- `Randomize Seed`: generate a new point cloud arrangement for the current state

## Project Structure

```text
src/quantum_orbital_visualizer/
  app.py                Application entrypoint
  main_window.py        Main desktop layout and control binding
  control_panel.py      UI controls for orbital parameters and appearance
  viewport_widget.py    Backend selection and software fallback renderer
  renderer_widget.py    ModernGL-based OpenGL renderer
  orbital_sampler.py    Orbital cloud sampling and density generation
  orbital_parameters.py Shared orbital parameter model and presets
run_qov.py              Qt bootstrap launcher for desktop platform probing
```

## Implementation Notes

- The orbital cloud is sampled numerically from radial, polar, and azimuthal distributions.
- The OpenGL renderer uses point sprites with additive blending for the glow effect.
- A software rasterization path keeps the project usable on systems where a GL context cannot be created.

## Recommended Next Polish Step

Because this is a visual project, the biggest missing piece is a screenshot or short GIF near the top of this README. A single good demo image will improve the repository more than another paragraph of text.
