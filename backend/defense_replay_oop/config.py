from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Mapping, Optional


def _env_bool(env: Mapping[str, str], key: str, default: str) -> bool:
    v = env.get(key, default).strip().lower()
    return v not in ("0", "false", "no", "off", "")


@dataclass(frozen=True)
class AirSimImportConfig:
    """Configuration for locating the AirSim PythonClient package."""

    airsim_python_path: str
    airsim_python_path_wsl: str

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "AirSimImportConfig":
        return cls(
            airsim_python_path=env.get("AIRSIM_PYTHON_PATH", "F:/AirSim/PythonClient"),
            airsim_python_path_wsl=env.get("AIRSIM_PYTHON_PATH_WSL", ""),
        )


@dataclass(frozen=True)
class MissileConfig:
    """Missile weapon configuration used by the replay controller."""

    speed: float
    speed_visual: float
    hit_radius: float
    hit_radius_unit: str
    kill_on_hit: bool
    hit_timeout: float
    debug_draw: bool
    trace_seconds: float
    trace_dt: float

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "MissileConfig":
        return cls(
            speed=float(env.get("MISSILE_SPEED", "3500.0")),
            speed_visual=float(env.get("MISSILE_SPEED_VISUAL", "0.0")),
            hit_radius=float(env.get("MISSILE_HIT_RADIUS", "200.0")),
            hit_radius_unit=env.get("MISSILE_HIT_RADIUS_UNIT", "cm").strip().lower(),
            kill_on_hit=_env_bool(env, "MISSILE_KILL_ON_HIT", "0"),
            hit_timeout=float(env.get("MISSILE_HIT_TIMEOUT", "20.0")),
            debug_draw=_env_bool(env, "MISSILE_DEBUG_DRAW", "1"),
            trace_seconds=float(env.get("MISSILE_TRACE_SECONDS", "1.2")),
            trace_dt=float(env.get("MISSILE_TRACE_DT", "0.05")),
        )


@dataclass(frozen=True)
class ReplayConfig:
    """Top-level configuration for defense replay.

    This object is designed for dependency injection and unit testing.
    """

    drone_altitude: float
    drone_map: Dict[int, str]
    trace_file: str
    host_ip: Optional[str]
    thread_client_per_engagement: bool
    verbose: bool
    airsim_retry_wait_s: float
    post_run_wait_s: float
    laser_apply_backend: bool
    laser_sync_padding_s: float
    airsim_import: AirSimImportConfig
    missile: MissileConfig
    defense_guns_override: Dict[int, Dict[str, str]]

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "ReplayConfig":
        return cls(
            drone_altitude=float(env.get("DRONE_ALTITUDE", "-1000.0")),
            drone_map={i: env.get(f"DRONE{i}_NAME", f"Drone{i}") for i in range(1, 31)},
            trace_file=env.get("TRACE_FILE", "backend/data/run_trace_converted.json"),
            host_ip=env.get("HOST_IP") or None,
            thread_client_per_engagement=_env_bool(env, "THREAD_CLIENT_PER_ENGAGEMENT", "1"),
            verbose=_env_bool(env, "TRACE_LOG", "1"),
            airsim_retry_wait_s=float(env.get("AIRSIM_RETRY_WAIT", "1")),
            post_run_wait_s=float(env.get("POST_RUN_WAIT", "2.0")),
            laser_apply_backend=_env_bool(env, "LASER_APPLY_BACKEND", "0"),
            laser_sync_padding_s=float(env.get("LASER_SYNC_PADDING", "0.1")),
            airsim_import=AirSimImportConfig.from_env(env),
            missile=MissileConfig.from_env(env),
            defense_guns_override={},
        )
