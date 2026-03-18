from __future__ import annotations

import os
import threading
from typing import Mapping, Optional

from .config import ReplayConfig
from .defense_groups import DefenseGroupDiscovery
from .drones import DroneController
from .logging import make_console_logger
from .replay import DefenseReplayRunner
from .rpc import AirSimClientFactory, RpcCaller, import_airsim
from .state import DamageApplier, DroneStateStore
from .trace import TraceLoader
from .ue_sync import UEStateSynchronizer


def build_runner(env: Optional[Mapping[str, str]] = None) -> DefenseReplayRunner:
    """Build a DefenseReplayRunner from environment variables."""

    env2: Mapping[str, str] = os.environ if env is None else env
    cfg = ReplayConfig.from_env(env2)
    logger = make_console_logger(cfg.verbose)
    rpc = RpcCaller(lock=threading.RLock())
    airsim = import_airsim(cfg.airsim_import)
    client_factory = AirSimClientFactory(airsim=airsim, rpc=rpc, host_ip=cfg.host_ip)
    state = DroneStateStore()
    damage = DamageApplier(rpc=rpc, logger=logger)
    trace_loader = TraceLoader()
    discovery = DefenseGroupDiscovery(rpc=rpc, logger=logger, env=env2)
    drone_controller = DroneController(rpc=rpc, logger=logger, airsim=airsim, drone_map=cfg.drone_map)
    ue_sync = UEStateSynchronizer(rpc=rpc, drone_map=cfg.drone_map)
    return DefenseReplayRunner(
        cfg=cfg,
        rpc=rpc,
        client_factory=client_factory,
        logger=logger,
        trace_loader=trace_loader,
        discovery=discovery,
        drone_controller=drone_controller,
        ue_sync=ue_sync,
        state=state,
        damage=damage,
    )


def main() -> None:
    """Entrypoint matching the legacy defense_replay.py behavior."""

    runner = build_runner()
    runner.run()


if __name__ == "__main__":
    main()
