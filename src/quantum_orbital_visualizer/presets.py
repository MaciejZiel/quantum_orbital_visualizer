from __future__ import annotations

from dataclasses import dataclass

from .config import OrbitalState


@dataclass(frozen=True, slots=True)
class OrbitalPreset:
    preset_id: str
    display_name: str
    orbital: OrbitalState
    description: str
    recommended_sample_count: int
    extent_scale: float
    density_power: float
    point_size: float
    glow_intensity: float | None = None
    exposure: float | None = None
    color_bias: float | None = None

    @property
    def label(self) -> str:
        return self.display_name


PRESETS: tuple[OrbitalPreset, ...] = (
    OrbitalPreset(
        preset_id="hydrogen_1s",
        display_name="Hydrogen 1s",
        orbital=OrbitalState(n=1, l=0, m=0),
        description="Hydrogenic ground-state orbital: spherical probability cloud with no angular nodes.",
        recommended_sample_count=140_000,
        extent_scale=0.72,
        density_power=0.34,
        point_size=4.9,
        glow_intensity=1.45,
        exposure=1.02,
        color_bias=0.88,
    ),
    OrbitalPreset(
        preset_id="hydrogen_2s",
        display_name="Hydrogen 2s",
        orbital=OrbitalState(n=2, l=0, m=0),
        description="Hydrogenic 2s orbital: spherical cloud with one radial node, useful for judging shell gradients.",
        recommended_sample_count=180_000,
        extent_scale=0.92,
        density_power=0.32,
        point_size=5.0,
        glow_intensity=1.48,
        exposure=1.05,
        color_bias=0.90,
    ),
    OrbitalPreset(
        preset_id="hydrogen_2p_z",
        display_name="Hydrogen 2p_z",
        orbital=OrbitalState(n=2, l=1, m=0),
        description="Hydrogenic 2p orbital aligned to the z axis, with two lobes and a nodal plane at z = 0.",
        recommended_sample_count=200_000,
        extent_scale=0.94,
        density_power=0.33,
        point_size=5.1,
        glow_intensity=1.55,
        exposure=1.08,
        color_bias=0.92,
    ),
    OrbitalPreset(
        preset_id="hydrogen_3p_z",
        display_name="Hydrogen 3p_z",
        orbital=OrbitalState(n=3, l=1, m=0),
        description="Hydrogenic 3p orbital on the z axis, adding a radial node beyond the simpler 2p case.",
        recommended_sample_count=220_000,
        extent_scale=1.02,
        density_power=0.30,
        point_size=5.2,
        glow_intensity=1.58,
        exposure=1.10,
        color_bias=0.92,
    ),
    OrbitalPreset(
        preset_id="hydrogen_3d_z2",
        display_name="Hydrogen 3d_z^2",
        orbital=OrbitalState(n=3, l=2, m=0),
        description="Hydrogenic 3d_z^2 orbital with axial lobes and an equatorial torus in the real-valued basis.",
        recommended_sample_count=240_000,
        extent_scale=1.08,
        density_power=0.28,
        point_size=5.3,
        glow_intensity=1.62,
        exposure=1.14,
        color_bias=0.94,
    ),
    OrbitalPreset(
        preset_id="hydrogen_3d_x2_y2",
        display_name="Hydrogen 3d_x^2-y^2",
        orbital=OrbitalState(n=3, l=2, m=2),
        description="Hydrogenic 3d_x^2-y^2 orbital with four lobes oriented along the x and y axes.",
        recommended_sample_count=250_000,
        extent_scale=1.10,
        density_power=0.27,
        point_size=5.4,
        glow_intensity=1.66,
        exposure=1.16,
        color_bias=0.95,
    ),
    OrbitalPreset(
        preset_id="hydrogen_3d_xy",
        display_name="Hydrogen 3d_xy",
        orbital=OrbitalState(n=3, l=2, m=-2),
        description="Hydrogenic 3d_xy orbital with four lobes lying between the x and y axes.",
        recommended_sample_count=250_000,
        extent_scale=1.10,
        density_power=0.27,
        point_size=5.4,
        glow_intensity=1.66,
        exposure=1.16,
        color_bias=0.95,
    ),
)

DEFAULT_PRESET_ID = "hydrogen_2p_z"
PRESET_INDEX_BY_ID = {preset.preset_id: index for index, preset in enumerate(PRESETS)}
DEFAULT_PRESET_INDEX = PRESET_INDEX_BY_ID[DEFAULT_PRESET_ID]
