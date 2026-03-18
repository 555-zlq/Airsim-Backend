from __future__ import annotations

import math
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .config import MissileConfig
from .logging import EventLogger
from .rpc import AirSimClientFactory, RpcCaller
from .state import DamageApplier, DroneStateStore
from .trace import Engagement


@dataclass(frozen=True)
class WeaponContext:
    """Execution context shared by weapon handlers."""

    rpc: RpcCaller
    client_factory: AirSimClientFactory
    weapon_map: Dict[int, Dict[str, str]]
    drone_map: Dict[int, str]
    state: DroneStateStore
    damage: DamageApplier
    logger: EventLogger
    missile_cfg: MissileConfig
    laser_apply_backend: bool
    laser_sync_padding_s: float


class WeaponHandler(ABC):
    """Abstract weapon handler for polymorphic engagement execution."""

    @abstractmethod
    def can_handle(self, weapon_name: str) -> bool:
        """Return true if this handler supports the given weapon name."""

    @abstractmethod
    def execute(self, ctx: WeaponContext, engagement: Engagement) -> None:
        """Execute the engagement."""


def _hit_radius_meters(cfg: MissileConfig) -> float:
    r = float(cfg.hit_radius)
    unit = str(cfg.hit_radius_unit).strip().lower()
    if unit in ("m", "meter", "meters"):
        return r
    return r / 100.0


def _pose_position_xyz(pose: Any) -> tuple[float, float, float]:
    p = pose.position
    return float(p.x_val), float(p.y_val), float(p.z_val)


def _call_name_ok(rpc: RpcCaller, client: Any, name: str, *args: Any) -> tuple[bool, Any]:
    with rpc.lock:
        try:
            if hasattr(client, name):
                return True, getattr(client, name)(*args)
        except Exception:
            return False, None
        try:
            inner = getattr(client, "client", None)
            if inner and hasattr(inner, "call"):
                return True, inner.call(name, *args)
        except Exception:
            return False, None
    return False, None


@dataclass(frozen=True)
class LaserWeapon(WeaponHandler):
    """Laser weapon execution.

    Behavior is: fire tracking laser in UE, then either:
    - apply damage in backend after duration (optional), or
    - only sync hp from UE after duration to avoid double application.
    """

    def can_handle(self, weapon_name: str) -> bool:
        return weapon_name == "LaserCannon"

    def execute(self, ctx: WeaponContext, engagement: Engagement) -> None:
        target_vehicle = ctx.drone_map.get(engagement.target_drone_id)
        if not target_vehicle:
            ctx.logger.emit("warn_unknown_target", engagement.target_drone_id)
            return
        guns = ctx.weapon_map.get(engagement.defender_id, {})
        gun_name = guns.get("LaserCannon")
        if not gun_name:
            ctx.logger.emit("warn_no_laser", engagement.defender_id)
            return
        ctx.logger.emit("engagement_begin", engagement.defender_id, engagement.weapon, engagement.target_drone_id)
        client = ctx.client_factory.create()
        dur_s = float(engagement.duration or 1.0)
        fired = False
        for method_name, args in [
            (
                "simFireTrackingLaser",
                (gun_name, target_vehicle, dur_s, int(engagement.defender_id), int(engagement.target_drone_id), float(engagement.damage)),
            ),
            (
                "simFireLaser",
                (gun_name, target_vehicle, dur_s, int(engagement.defender_id), int(engagement.target_drone_id), float(engagement.damage)),
            ),
            ("simFireLaser", (gun_name, target_vehicle, dur_s)),
            ("simFireLaser", (gun_name, target_vehicle)),
        ]:
            ok, _ = _call_name_ok(ctx.rpc, client, method_name, *args)
            if ok:
                fired = True
                ctx.logger.emit("laser_fire_tracking", method_name, gun_name, target_vehicle, dur_s, float(engagement.damage))
                break
        if not fired:
            if last_err:
                ctx.logger.emit("laser_fail", gun_name, target_vehicle, last_err[:120])
            else:
                ctx.logger.emit("laser_fail", gun_name, target_vehicle, "fire_rpc_failed")
            return

        def delayed_apply_or_sync() -> None:
            time.sleep(max(0.0, float(engagement.duration or 1.0)) + float(ctx.laser_sync_padding_s))
            if ctx.laser_apply_backend:
                ctx.damage.apply_damage(client, engagement.target_drone_id, target_vehicle, engagement.damage, ctx.state)
                return
            try:
                hp = ctx.rpc.call(getattr(client, "getHealthPoints"), target_vehicle)
            except Exception:
                hp = ctx.rpc.call_name(client, "getHealthPoints", target_vehicle)
            if hp is None:
                return
            try:
                hp_f = float(hp)
            except Exception:
                return
            ctx.state.set_hp(int(engagement.target_drone_id), hp_f)
            if hp_f <= 0.0:
                ctx.state.mark_destroyed(int(engagement.target_drone_id))

        threading.Thread(target=delayed_apply_or_sync, daemon=True).start()


@dataclass(frozen=True)
class MissileWeapon(WeaponHandler):
    """Missile weapon execution with optional backend kill-on-hit fallback."""

    def can_handle(self, weapon_name: str) -> bool:
        return weapon_name == "MissileLauncher"

    def execute(self, ctx: WeaponContext, engagement: Engagement) -> None:
        target_vehicle = ctx.drone_map.get(engagement.target_drone_id)
        if not target_vehicle:
            ctx.logger.emit("warn_unknown_target", engagement.target_drone_id)
            return
        guns = ctx.weapon_map.get(engagement.defender_id, {})
        gun_name = guns.get("MissileLauncher")
        if not gun_name:
            ctx.logger.emit("warn_no_missile", engagement.defender_id)
            return
        ctx.logger.emit("engagement_begin", engagement.defender_id, engagement.weapon, engagement.target_drone_id)
        client = ctx.client_factory.create()
        self._try_draw_launch_line(ctx, client, gun_name, target_vehicle)
        speed = float(ctx.missile_cfg.speed_visual) if float(ctx.missile_cfg.speed_visual) > 0 else float(ctx.missile_cfg.speed)
        result: Any = None
        fired = False
        for method_name, args in [
            (
                "simFireTrackingMissile",
                (
                    gun_name,
                    target_vehicle,
                    int(engagement.defender_id),
                    int(engagement.target_drone_id),
                    float(engagement.damage),
                    float(speed),
                    float(ctx.missile_cfg.hit_radius),
                    float(ctx.missile_cfg.hit_timeout),
                ),
            ),
            (
                "simFireTrackingMissile",
                (
                    gun_name,
                    target_vehicle,
                    int(engagement.target_drone_id),
                    int(engagement.defender_id),
                    float(engagement.damage),
                    float(speed),
                    float(ctx.missile_cfg.hit_radius),
                    float(ctx.missile_cfg.hit_timeout),
                ),
            ),
            (
                "simFireMissile",
                (
                    gun_name,
                    target_vehicle,
                    int(engagement.defender_id),
                    int(engagement.target_drone_id),
                    float(engagement.damage),
                    float(speed),
                    float(ctx.missile_cfg.hit_radius),
                    float(ctx.missile_cfg.hit_timeout),
                ),
            ),
            ("simFireMissile", (gun_name, target_vehicle, float(engagement.damage), float(speed))),
            ("simFireMissile", (gun_name, target_vehicle, float(engagement.damage))),
            ("simFireMissile", (gun_name, target_vehicle)),
        ]:
            ok, res = _call_name_ok(ctx.rpc, client, method_name, *args)
            if ok:
                fired = True
                result = res
                ctx.logger.emit("missile_fire_tracking", method_name, gun_name, target_vehicle, float(engagement.damage), float(speed), result)
                break
        if not fired:
            ctx.logger.emit("missile_spawn_fail", gun_name, target_vehicle, "fire_rpc_failed")
            return

        if isinstance(result, str) and result:
            if ctx.missile_cfg.trace_seconds > 0 and ctx.missile_cfg.trace_dt > 0:
                threading.Thread(target=self._trace_object, args=(ctx, client, result), daemon=True).start()
            if ctx.missile_cfg.kill_on_hit:
                threading.Thread(target=self._wait_hit_and_kill,
                                 args=(ctx, client, result, target_vehicle, engagement.target_drone_id),
                                 daemon=True).start()

    def _try_draw_launch_line(self, ctx: WeaponContext, client: Any, gun_name: str, target_vehicle: str) -> None:
        if not ctx.missile_cfg.debug_draw:
            return
        try:
            gun_pose = ctx.rpc.call(getattr(client, "simGetObjectPose"), gun_name)
            g = _pose_position_xyz(gun_pose)
        except Exception:
            return
        try:
            target_pose = ctx.rpc.call(getattr(client, "simGetVehiclePose"), vehicle_name=target_vehicle)
            t = _pose_position_xyz(target_pose)
        except Exception:
            try:
                target_pose = ctx.rpc.call(getattr(client, "simGetObjectPose"), target_vehicle)
                t = _pose_position_xyz(target_pose)
            except Exception:
                return
        try:
            points = [ctx.client_factory.airsim.Vector3r(*g), ctx.client_factory.airsim.Vector3r(*t)]
            if hasattr(client, "simPlotLineStrip"):
                ctx.rpc.call(getattr(client, "simPlotLineStrip"), points, [1.0, 0.3, 0.0, 1.0], 6.0, 0.6, False)
            else:
                ctx.rpc.call_name(client, "simPlotLineStrip", points, [1.0, 0.3, 0.0, 1.0], 6.0, 0.6, False)
        except Exception:
            return

    def _trace_object(self, ctx: WeaponContext, client: Any, object_name: str) -> None:
        end_at = time.time() + float(ctx.missile_cfg.trace_seconds)
        points: list[Any] = []
        while time.time() < end_at:
            try:
                pose = ctx.rpc.call(getattr(client, "simGetObjectPose"), object_name)
                x, y, z = _pose_position_xyz(pose)
                points.append(ctx.client_factory.airsim.Vector3r(x, y, z))
                if len(points) >= 2:
                    if hasattr(client, "simPlotLineStrip"):
                        ctx.rpc.call(getattr(client, "simPlotLineStrip"), points, [1.0, 0.3, 0.0, 1.0], 6.0, 0.25, False)
                    else:
                        ctx.rpc.call_name(client, "simPlotLineStrip", points, [1.0, 0.3, 0.0, 1.0], 6.0, 0.25, False)
            except Exception:
                return
            time.sleep(float(ctx.missile_cfg.trace_dt))

    def _wait_hit_and_kill(self, ctx: WeaponContext, client: Any, missile_object: str, target_vehicle: str, target_id: int) -> None:
        hit_r = _hit_radius_meters(ctx.missile_cfg)
        end_at = time.time() + float(ctx.missile_cfg.hit_timeout)
        dt_s = max(0.01, float(ctx.missile_cfg.trace_dt))
        while time.time() < end_at:
            try:
                m_pose = ctx.rpc.call(getattr(client, "simGetObjectPose"), missile_object)
                mx, my, mz = _pose_position_xyz(m_pose)
            except Exception:
                return
            try:
                t_pose = ctx.rpc.call(getattr(client, "simGetVehiclePose"), vehicle_name=target_vehicle)
                tx, ty, tz = _pose_position_xyz(t_pose)
            except Exception:
                try:
                    t_pose = ctx.rpc.call(getattr(client, "simGetObjectPose"), target_vehicle)
                    tx, ty, tz = _pose_position_xyz(t_pose)
                except Exception:
                    return
            dist = math.sqrt((tx - mx) ** 2 + (ty - my) ** 2 + (tz - mz) ** 2)
            if dist <= hit_r:
                ctx.logger.emit("missile_hit", missile_object, target_vehicle, float(dist), float(hit_r))
                ctx.damage.apply_kill(client, int(target_id), target_vehicle, ctx.state)
                return
            time.sleep(dt_s)


def default_weapon_handlers() -> list[WeaponHandler]:
    """Return the default weapon handlers used by the replay runner."""

    return [LaserWeapon(), MissileWeapon()]
