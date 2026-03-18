from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Dict, Set

from .logging import EventLogger
from .rpc import RpcCaller


@dataclass
class DroneStateStore:
    """Thread-safe runtime state for drones during replay."""

    lock: threading.RLock = field(default_factory=threading.RLock)
    destroyed: Set[int] = field(default_factory=set)
    hp_by_id: Dict[int, float] = field(default_factory=dict)

    def set_initial_hp(self, drone_id: int, hp: float) -> None:
        with self.lock:
            self.hp_by_id[int(drone_id)] = float(hp)

    def get_hp(self, drone_id: int, default_hp: float) -> float:
        with self.lock:
            return float(self.hp_by_id.get(int(drone_id), float(default_hp)))

    def set_hp(self, drone_id: int, hp: float) -> None:
        with self.lock:
            self.hp_by_id[int(drone_id)] = float(hp)

    def is_destroyed(self, drone_id: int) -> bool:
        with self.lock:
            return int(drone_id) in self.destroyed

    def mark_destroyed(self, drone_id: int) -> None:
        with self.lock:
            self.destroyed.add(int(drone_id))
            self.hp_by_id[int(drone_id)] = 0.0

    def revive(self, drone_id: int) -> None:
        with self.lock:
            self.destroyed.discard(int(drone_id))


@dataclass(frozen=True)
class DamageApplier:
    """Apply damage/kill to drones via AirSim RPC and update runtime state."""

    rpc: RpcCaller
    logger: EventLogger

    def apply_destroyed(self, client: object, drone_id: int, vehicle_name: str, state: DroneStateStore) -> None:
        if state.is_destroyed(drone_id):
            return
        try:
            self.rpc.call(getattr(client, "setHealthPoints"), 0.0, vehicle_name)
        except Exception:
            pass
        self.rpc.call_name(client, "setDroneStatus", "DESTROYED", vehicle_name)
        state.mark_destroyed(drone_id)
        self.logger.emit("drone_destroyed", vehicle_name)

    def apply_active(self, client: object, drone_id: int, vehicle_name: str, state: DroneStateStore) -> None:
        try:
            self.rpc.call_name(client, "setDroneStatus", "ACTIVE", vehicle_name)
        except Exception:
            pass
        state.revive(drone_id)

    def apply_hp(self, client: object, vehicle_name: str, hp: float) -> None:
        try:
            self.rpc.call(getattr(client, "setHealthPoints"), float(hp), vehicle_name)
        except Exception:
            self.rpc.call_name(client, "setHealthPoints", float(hp), vehicle_name)

    def apply_damage(self, client: object, drone_id: int, vehicle_name: str, damage: float, state: DroneStateStore) -> None:
        old_hp = state.get_hp(drone_id, 100.0)
        new_hp = max(0.0, float(old_hp) - float(damage))
        state.set_hp(drone_id, new_hp)
        applied = False
        try:
            if self.rpc.available(client, "takeDamage"):
                self.rpc.call(getattr(client, "takeDamage"), float(damage), vehicle_name)
                applied = True
        except Exception:
            applied = False
        if not applied:
            r = self.rpc.call_name(client, "takeDamage", float(damage), vehicle_name)
            applied = r is not None
        if not applied:
            self.apply_hp(client, vehicle_name, new_hp)
        if new_hp <= 0.0:
            self.apply_destroyed(client, drone_id, vehicle_name, state)
        self.logger.emit("damage_apply", vehicle_name, float(damage), float(old_hp), float(new_hp))

    def apply_kill(self, client: object, drone_id: int, vehicle_name: str, state: DroneStateStore) -> None:
        state.set_hp(drone_id, 0.0)
        self.apply_destroyed(client, drone_id, vehicle_name, state)
