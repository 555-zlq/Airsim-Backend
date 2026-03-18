"""
DroneHUDManager: AirSim external HUD attachment for drones using spawned Cube bars and ID text.

Usage:
- Coordinates follow AirSim NED (z negative is up). The HUD bar is positioned above the drone at z-2.0.
- Text is rendered at z-2.5. Duration equals frame interval to avoid flicker.
- Instantiate with a connected airsim.VehicleClient and a list of drone IDs, call update at ~30 FPS,
  and call destroy when done to prevent residual objects.
"""
from __future__ import annotations

import time
import random
import logging
from typing import Any, Dict, List

import airsim


logger = logging.getLogger(__name__)


class DroneHUDManager:
    """
    Manages HUD bars and ID text for drones in AirSim using external attachments.

    Interface:
    - __init__(client, drone_ids): spawn Cube bars for each drone ID, initially hidden at (0,0,-100).
    - update(drone_states): update bar pose/scale and ID text above each drone at 30 FPS.
    - destroy(): remove spawned bar objects and clear manager state.
    """

    def __init__(self, client: airsim.VehicleClient, drone_ids: List[str]) -> None:
        self._client = client
        self._ids = list(drone_ids)
        self._bar_names: Dict[str, str] = {}
        self._text_disabled: bool = False
        self._text_fail_count: int = 0
        pose = airsim.Pose(airsim.Vector3r(0.0, 0.0, -100.0), airsim.Quaternionr(1.0, 0.0, 0.0, 0.0))
        scale = airsim.Vector3r(1.0, 0.1, 0.1)
        for did in self._ids:
            name = f"HUD_Bar_{did}"
            try:
                self._client.simSpawnObject(name, "Cube", pose, scale)
                self._bar_names[did] = name
            except Exception as e:
                logger.warning("spawn bar failed id=%s err=%s", did, str(e))
                continue
            try:
                if hasattr(self._client, "simSetObjectTint"):
                    self._client.simSetObjectTint(name, airsim.Vector3r(0.0, 1.0, 0.0))
            except Exception as e:
                logger.info("set tint unsupported id=%s err=%s", did, str(e))

    def update(self, drone_states: Dict[str, Dict[str, Any]]) -> None:
        if not drone_states:
            return
        for did, st in drone_states.items():
            if did not in self._bar_names:
                continue
            name = self._bar_names.get(did)
            pos = st.get("pos")
            hp = float(st.get("hp", 0.0))
            max_hp = float(st.get("max_hp", 1.0))
            if not isinstance(pos, airsim.Vector3r):
                continue
            hp_ratio = max(0.0, min(1.0, hp / max_hp))
            bar_pos = airsim.Vector3r(pos.x_val, pos.y_val, pos.z_val - 2.0)
            text_pos = airsim.Vector3r(pos.x_val, pos.y_val, pos.z_val - 2.5)
            scale = airsim.Vector3r(hp_ratio, 0.1, 0.1)
            pose = airsim.Pose(bar_pos, airsim.Quaternionr())
            try:
                self._client.simSetObjectScale(name, scale)
            except Exception as e:
                logger.warning("set scale failed id=%s err=%s", did, str(e))
            try:
                self._client.simSetObjectPose(name, pose, True)
            except Exception as e:
                logger.warning("set pose failed id=%s err=%s", did, str(e))
            try:
                if not self._text_disabled:
                    self._client.simPlotStrings([text_pos], [f"ID:{did}"], duration=0.03, scale=1.0)
            except Exception as e:
                self._text_fail_count += 1
                if self._text_fail_count > 3 and not self._text_disabled:
                    self._text_disabled = True
                    logger.info("text plotting disabled after repeated failures")
                logger.info("plot text failed id=%s err=%s", did, str(e))

    def destroy(self) -> None:
        for did, name in list(self._bar_names.items()):
            try:
                self._client.simDestroyObject(name)
            except Exception as e:
                logger.info("destroy bar failed id=%s err=%s", did, str(e))
        self._bar_names.clear()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    client = airsim.VehicleClient()
    try:
        client.confirmConnection()
        ids = ["Drone1", "Drone2", "Drone3"]
        hud = DroneHUDManager(client, ids)
        for i in range(60):
            states: Dict[str, Dict[str, Any]] = {}
            for did in ids:
                try:
                    s = client.getMultirotorState(vehicle_name=did)
                    pos = s.kinematics_estimated.position
                except Exception:
                    pos = airsim.Vector3r(random.uniform(0, 1), random.uniform(0, 1), -2.0)
                hp = random.uniform(0.0, 100.0)
                states[did] = {"pos": pos, "hp": hp, "max_hp": 100.0}
            hud.update(states)
            time.sleep(1.0 / 30.0)
        hud.destroy()
    finally:
        pass
