from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from .logging import EventLogger
from .math_utils import to_ned, yaw_deg
from .rpc import RpcCaller
from .state import DamageApplier, DroneStateStore
from .trace import DroneFrame


@dataclass(frozen=True)
class DroneController:
    """Apply drone pose and identity/health to AirSim."""

    rpc: RpcCaller
    logger: EventLogger
    airsim: Any
    drone_map: Dict[int, str]
    max_hp: float = 100.0

    def vehicle_name(self, drone_id: int) -> Optional[str]:
        return self.drone_map.get(int(drone_id))

    def set_identity_and_hp(self, client: Any, drone_id: int, vehicle_name: str, hp: float, id_set: set[int]) -> None:
        try:
            if self.rpc.available(client, "setMaxHealthPoints"):
                self.rpc.call(getattr(client, "setMaxHealthPoints"), float(self.max_hp), vehicle_name)
        except Exception:
            try:
                if self.rpc.available(client, "setMaxHealthPoints"):
                    self.rpc.call(getattr(client, "setMaxHealthPoints"), float(self.max_hp))
            except Exception:
                pass
        self.rpc.call_name(client, "setMaxHealthPoints", float(self.max_hp), vehicle_name)

        did = int(drone_id)
        if did not in id_set:
            ok = False
            try:
                if self.rpc.available(client, "setDroneId"):
                    self.rpc.call(getattr(client, "setDroneId"), did, vehicle_name)
                    ok = True
            except Exception:
                pass
            if not ok:
                try:
                    if self.rpc.available(client, "setDroneId"):
                        self.rpc.call(getattr(client, "setDroneId"), did)
                        ok = True
                except Exception:
                    pass
            if not ok:
                r = self.rpc.call_name(client, "setDroneId", did, vehicle_name)
                ok = r is not None
            if ok:
                id_set.add(did)

        try:
            if self.rpc.available(client, "setDroneName"):
                self.rpc.call(getattr(client, "setDroneName"), vehicle_name, vehicle_name)
        except Exception:
            try:
                if self.rpc.available(client, "setDroneName"):
                    self.rpc.call(getattr(client, "setDroneName"), vehicle_name)
            except Exception:
                pass
        self.rpc.call_name(client, "setDroneName", vehicle_name, vehicle_name)

        ok_hp = False
        try:
            if self.rpc.available(client, "setHealthPoints"):
                self.rpc.call(getattr(client, "setHealthPoints"), float(hp), vehicle_name)
                ok_hp = True
        except Exception:
            pass
        if not ok_hp:
            try:
                if self.rpc.available(client, "setHealthPoints"):
                    self.rpc.call(getattr(client, "setHealthPoints"), float(hp))
                    ok_hp = True
            except Exception:
                pass
        if not ok_hp:
            r = self.rpc.call_name(client, "setHealthPoints", float(hp), vehicle_name)
            ok_hp = r is not None
        if not ok_hp:
            self.rpc.call_name(client, "setHealthPoints", float(hp))

    def set_initial_pose(self, client: Any, drone: DroneFrame, drone_altitude: float) -> None:
        vname = self.vehicle_name(drone.drone_id)
        if not vname:
            return
        z_up = float(drone.z) if drone.z is not None else float(-drone_altitude)
        xn, yn, zn = to_ned(drone.x, drone.y, z_up)
        pose = self.airsim.Pose(self.airsim.Vector3r(xn, yn, zn), self.airsim.Quaternionr(0, 0, 0, 1))
        try:
            self.rpc.call(getattr(client, "simSetVehiclePose"), pose, True, vehicle_name=vname)
        except Exception:
            pass

    def enable(self, client: Any, vehicle_name: str) -> None:
        try:
            self.rpc.call(getattr(client, "enableApiControl"), True, vehicle_name)
            self.rpc.call(getattr(client, "armDisarm"), True, vehicle_name)
        except Exception:
            return

    def move_async(self, client: Any, vehicle_name: str, prev_xy: tuple[float, float], cur: DroneFrame, t_s: float, prev_t_s: float, drone_altitude: float) -> Any:
        dt = float(t_s - prev_t_s)
        x = float(cur.x)
        y = float(cur.y)
        z_up = float(cur.z) if cur.z is not None else float(-drone_altitude)
        xn, yn, zn = to_ned(x, y, z_up)
        speed = max(1.0, ((x - float(prev_xy[0])) ** 2 + (y - float(prev_xy[1])) ** 2) ** 0.5 / max(0.01, dt))
        yaw = yaw_deg(float(prev_xy[0]), float(prev_xy[1]), x, y)
        return self.rpc.call(getattr(client, "moveToPositionAsync"), xn, yn, zn, speed, vehicle_name=vehicle_name, yaw_mode=self.airsim.YawMode(False, yaw))
