from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Protocol

from .config import ReplayConfig
from .defense_groups import DefenseGroupDiscovery
from .drones import DroneController
from .logging import EventLogger
from .rpc import AirSimClientFactory, RpcCaller
from .state import DamageApplier, DroneStateStore
from .trace import Engagement, TraceLoader, TraceStep
from .ue_sync import UEStateSynchronizer
from .weapons import WeaponContext, WeaponHandler, default_weapon_handlers


class Clock(Protocol):
    """Clock abstraction to make the replay loop testable."""

    def wait_until(self, start_wall_s: float, trace_time_s: float) -> None:
        """Block until wall-clock reaches (start_wall_s + trace_time_s)."""


@dataclass(frozen=True)
class RealTimeClock:
    """Real-time clock that aligns trace time to wall-clock time."""

    poll_dt_s: float = 0.01

    def wait_until(self, start_wall_s: float, trace_time_s: float) -> None:
        target_wall = float(start_wall_s) + float(trace_time_s)
        while time.time() < target_wall:
            time.sleep(self.poll_dt_s)


@dataclass
class EngagementExecutor:
    """Dispatch engagements to appropriate weapon handlers."""

    handlers: List[WeaponHandler]
    cfg: ReplayConfig
    ctx: WeaponContext

    def execute(self, engagement: Engagement) -> None:
        for h in self.handlers:
            if h.can_handle(engagement.weapon):
                h.execute(self.ctx, engagement)
                return
        self.ctx.logger.emit("warn_unknown_weapon", engagement.weapon)

    def dispatch(self, engagement: Engagement) -> None:
        if self.cfg.thread_client_per_engagement:
            threading.Thread(target=self.execute, args=(engagement,), daemon=True).start()
        else:
            self.execute(engagement)


@dataclass
class DefenseReplayRunner:
    """Orchestrate defense replay by moving drones and firing defense engagements."""

    cfg: ReplayConfig
    rpc: RpcCaller
    client_factory: AirSimClientFactory
    logger: EventLogger
    trace_loader: TraceLoader
    discovery: DefenseGroupDiscovery
    drone_controller: DroneController
    ue_sync: UEStateSynchronizer
    state: DroneStateStore
    damage: DamageApplier
    clock: Clock = RealTimeClock()
    handlers: Optional[List[WeaponHandler]] = None

    def run(self) -> None:
        client = self._connect_with_retry()
        for _, vname in self.cfg.drone_map.items():
            self.drone_controller.enable(client, vname)

        weapon_map = self.discovery.find_weapon_guns(client, override=self.cfg.defense_guns_override)
        if not weapon_map:
            self.logger.emit("warn_no_weapon_map")

        steps = self.trace_loader.load(self.cfg.trace_file)
        self._run_steps(client, steps, weapon_map)
        if self.cfg.post_run_wait_s > 0:
            time.sleep(float(self.cfg.post_run_wait_s))

    def _connect_with_retry(self) -> Any:
        while True:
            try:
                client = self.client_factory.create()
                self.logger.emit("connect_ok")
                return client
            except Exception as e:
                self.logger.emit("connect_fail", str(e)[:120])
                time.sleep(float(self.cfg.airsim_retry_wait_s))

    def _run_steps(self, client: Any, steps: List[TraceStep], weapon_map: Dict[int, Dict[str, str]]) -> None:
        start_time: Optional[float] = None
        last_xy: Dict[int, tuple[float, float]] = {}
        id_set_once: set[int] = set()
        handlers = self.handlers if self.handlers is not None else default_weapon_handlers()
        ctx = WeaponContext(
            rpc=self.rpc,
            client_factory=self.client_factory,
            weapon_map=weapon_map,
            drone_map=self.cfg.drone_map,
            state=self.state,
            damage=self.damage,
            logger=self.logger,
            missile_cfg=self.cfg.missile,
            laser_apply_backend=self.cfg.laser_apply_backend,
            laser_sync_padding_s=self.cfg.laser_sync_padding_s,
        )
        executor = EngagementExecutor(handlers=handlers, cfg=self.cfg, ctx=ctx)

        for idx, step in enumerate(steps):
            if start_time is None:
                start_time = time.time()
            else:
                self.clock.wait_until(start_time, step.time_s)
            if idx == 0:
                self._apply_initial_step(client, step, id_set_once, last_xy)
                continue
            self.ue_sync.sync(client, self.state)
            self._move_step(client, step, steps[idx - 1].time_s if idx > 0 else 0.0, id_set_once, last_xy)
            for e in step.engagements:
                executor.dispatch(e)

    def _apply_initial_step(self, client: Any, step: TraceStep, id_set_once: set[int], last_xy: Dict[int, tuple[float, float]]) -> None:
        for d in step.drones:
            vname = self.cfg.drone_map.get(d.drone_id)
            if not vname:
                continue
            self.drone_controller.set_initial_pose(client, d, self.cfg.drone_altitude)
            last_xy[d.drone_id] = (float(d.x), float(d.y))
            init_hp = float(d.hp) if d.hp is not None else 100.0
            self.state.set_initial_hp(d.drone_id, init_hp)
            self.drone_controller.set_identity_and_hp(client, d.drone_id, vname, init_hp, id_set_once)

    def _move_step(
        self,
        client: Any,
        step: TraceStep,
        prev_t_s: float,
        id_set_once: set[int],
        last_xy: Dict[int, tuple[float, float]],
    ) -> None:
        futs: List[Any] = []
        for d in step.drones:
            vname = self.cfg.drone_map.get(d.drone_id)
            if not vname:
                self.logger.emit("warn_unknown_drone_id", d.drone_id)
                continue
            if self.state.is_destroyed(d.drone_id):
                self.damage.apply_destroyed(client, d.drone_id, vname, self.state)
                continue
            self.damage.apply_active(client, d.drone_id, vname, self.state)
            hp = self.state.get_hp(d.drone_id, 100.0)
            self.drone_controller.set_identity_and_hp(client, d.drone_id, vname, hp, id_set_once)
            prev_xy = last_xy.get(d.drone_id, (float(d.x), float(d.y)))
            last_xy[d.drone_id] = (float(d.x), float(d.y))
            try:
                fut = self.drone_controller.move_async(
                    client,
                    vname,
                    prev_xy=prev_xy,
                    cur=d,
                    t_s=step.time_s,
                    prev_t_s=prev_t_s,
                    drone_altitude=self.cfg.drone_altitude,
                )
                futs.append(fut)
            except Exception as e:
                self.logger.emit("move_cmd_fail", vname, str(e)[:120])
        for f in futs:
            try:
                f.join()
            except Exception:
                self.logger.emit("move_join_fail")
