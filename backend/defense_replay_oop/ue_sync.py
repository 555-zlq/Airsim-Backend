from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict

from .rpc import RpcCaller
from .state import DroneStateStore


@dataclass(frozen=True)
class UEStateSynchronizer:
    """Synchronize HP/status from UE into the backend runtime state."""

    rpc: RpcCaller
    drone_map: Dict[int, str]

    def sync(self, client: Any, state: DroneStateStore) -> None:
        for drone_id, vname in self.drone_map.items():
            try:
                hp = self.rpc.call(getattr(client, "getHealthPoints"), vname)
                if hp is not None:
                    state.set_hp(int(drone_id), float(hp))
                    if float(hp) <= 0.0:
                        state.mark_destroyed(int(drone_id))
            except Exception:
                pass
            try:
                status = self.rpc.call_name(client, "getDroneStatus", vname)
                if status and str(status).upper() == "DESTROYED":
                    state.mark_destroyed(int(drone_id))
            except Exception:
                pass
