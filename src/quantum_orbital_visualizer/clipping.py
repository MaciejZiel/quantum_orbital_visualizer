from __future__ import annotations

from dataclasses import replace

from .config import ClipAxis, ClipSettings


def adjust_clip(
    clipping: ClipSettings,
    axis_name: str,
    edge: str,
    delta: float,
) -> ClipSettings:
    axis = getattr(clipping, axis_name)
    if edge == "minimum":
        updated_axis = replace(axis, minimum=axis.minimum + delta)
    else:
        updated_axis = replace(axis, maximum=axis.maximum + delta)
    return replace(clipping, **{axis_name: updated_axis.normalized()})


def reset_clipping() -> ClipSettings:
    return ClipSettings()
