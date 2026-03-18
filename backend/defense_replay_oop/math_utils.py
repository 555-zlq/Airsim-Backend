from __future__ import annotations

import math
from typing import Optional, Tuple


def to_ned(x: float, y: float, z_up: float) -> Tuple[float, float, float]:
    """Convert a trace coordinate (Z up) into AirSim NED coordinate (Z down)."""

    return float(x), float(y), -float(z_up)


def yaw_deg(x0: float, y0: float, x1: float, y1: float) -> float:
    """Compute yaw in degrees from (x0,y0) to (x1,y1)."""

    return math.degrees(math.atan2(y1 - y0, x1 - x0))


def planar_speed(x0: float, y0: float, x1: float, y1: float, dt_s: float, min_speed: float = 1.0) -> float:
    """Compute planar speed in meters/s based on movement delta and dt."""

    return max(float(min_speed), math.hypot(x1 - x0, y1 - y0) / max(0.01, float(dt_s)))
