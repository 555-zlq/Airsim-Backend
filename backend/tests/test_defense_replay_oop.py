import threading
import time
from typing import Any, Dict, Optional

import pytest

from backend.defense_replay_oop.config import MissileConfig, ReplayConfig
from backend.defense_replay_oop.defense_groups import DefenseGroupDiscovery
from backend.defense_replay_oop.rpc import RpcCaller
from backend.defense_replay_oop.state import DamageApplier, DroneStateStore
from backend.defense_replay_oop.trace import TraceLoader
from backend.defense_replay_oop.weapons import LaserWeapon, MissileWeapon, WeaponContext


class _InnerClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def call(self, name: str, *args: Any) -> Any:
        self.calls.append((name, args))
        if name == "setDroneStatus":
            return True
        return None


class _FakeClient:
    def __init__(self) -> None:
        self.hp: Dict[str, float] = {}
        self.status: Dict[str, str] = {}
        self.inner = _InnerClient()

    @property
    def client(self) -> _InnerClient:
        return self.inner

    def setHealthPoints(self, hp: float, vehicle_name: str) -> None:
        self.hp[vehicle_name] = float(hp)

    def getHealthPoints(self, vehicle_name: str) -> float:
        return float(self.hp.get(vehicle_name, 100.0))

    def takeDamage(self, damage: float, vehicle_name: str) -> None:
        cur = float(self.hp.get(vehicle_name, 100.0))
        self.hp[vehicle_name] = max(0.0, cur - float(damage))

    def simFireTrackingMissile(
        self,
        gun_name: str,
        target_vehicle: str,
        shooter_id: int,
        target_id: int,
        damage: float,
        speed: float,
        hit_radius: float,
        timeout: float,
    ) -> str:
        return "TrackMissile_1"

    def simFireTrackingLaser(
        self,
        gun_name: str,
        target_vehicle: str,
        duration: float,
        defender_id: int,
        target_drone_id: int,
        damage: float,
    ) -> bool:
        return True

    def simGetObjectPose(self, object_name: str) -> Any:
        return _Pose(0.0, 0.0, 0.0)

    def simGetVehiclePose(self, vehicle_name: str) -> Any:
        return _Pose(0.0, 0.0, 0.0)


class _Vec:
    def __init__(self, x: float, y: float, z: float) -> None:
        self.x_val = float(x)
        self.y_val = float(y)
        self.z_val = float(z)


class _Pose:
    def __init__(self, x: float, y: float, z: float) -> None:
        self.position = _Vec(x, y, z)


class _FakeAirSim:
    class Vector3r:  # noqa: N801
        def __init__(self, x: float, y: float, z: float) -> None:
            self.x_val = float(x)
            self.y_val = float(y)
            self.z_val = float(z)


class _FakeClientFactory:
    def __init__(self, client: _FakeClient) -> None:
        self._client = client
        self.airsim = _FakeAirSim()

    def create(self) -> _FakeClient:
        return self._client


def test_config_from_env_defaults() -> None:
    cfg = ReplayConfig.from_env({})
    assert cfg.trace_file.endswith("backend/data/trace.json")
    assert cfg.verbose is True
    assert cfg.missile.speed == 3500.0
    assert cfg.missile.kill_on_hit is False


def test_trace_loader_rejects_non_list(tmp_path) -> None:
    p = tmp_path / "trace.json"
    p.write_text('{"step":0}', encoding="utf-8")
    loader = TraceLoader()
    with pytest.raises(ValueError) as e:
        loader.load(str(p))
    assert "trace_root_not_list" in str(e.value)


def test_rpc_call_name_falls_back_to_inner_call() -> None:
    rpc = RpcCaller(lock=threading.RLock())
    c = _FakeClient()
    r = rpc.call_name(c, "setDroneStatus", "DESTROYED", "Drone1")
    assert r is True
    assert ("setDroneStatus", ("DESTROYED", "Drone1")) in c.client.calls


def test_damage_applier_kills_and_marks_destroyed() -> None:
    rpc = RpcCaller(lock=threading.RLock())
    logger = lambda event, *fields: None
    applier = DamageApplier(rpc=rpc, logger=logger)
    state = DroneStateStore()
    client = _FakeClient()

    state.set_initial_hp(1, 10.0)
    applier.apply_damage(client, 1, "Drone1", 15.0, state)
    assert state.is_destroyed(1) is True
    assert state.get_hp(1, 100.0) == 0.0
    assert client.getHealthPoints("Drone1") == 0.0


def test_defense_group_discovery_uses_env_override() -> None:
    rpc = RpcCaller(lock=threading.RLock())
    logger = lambda event, *fields: None
    env = {"DEFENDER_ID": "0", "LASER_GUN_NAME": "LaserA", "MISSILE_GUN_NAME": "MissileB"}
    d = DefenseGroupDiscovery(rpc=rpc, logger=logger, env=env)
    c = _FakeClient()
    m = d.find_weapon_guns(c)
    assert m[0]["LaserCannon"] == "LaserA"
    assert m[0]["MissileLauncher"] == "MissileB"

def test_defense_group_discovery_supports_multi_env_json() -> None:
    rpc = RpcCaller(lock=threading.RLock())
    logger = lambda event, *fields: None
    env = {"DEFENSE_GUNS_JSON": '{"0":{"LaserCannon":"L0"},"1":{"MissileLauncher":"M1","LaserCannon":"L1"}}'}
    d = DefenseGroupDiscovery(rpc=rpc, logger=logger, env=env)
    c = _FakeClient()
    m = d.find_weapon_guns(c)
    assert m[0]["LaserCannon"] == "L0"
    assert m[1]["MissileLauncher"] == "M1"
    assert m[1]["LaserCannon"] == "L1"


def test_missile_weapon_kills_on_hit_when_enabled() -> None:
    rpc = RpcCaller(lock=threading.RLock())
    events: list[str] = []

    def logger(event: str, *fields: Any) -> None:
        events.append(event)

    client = _FakeClient()
    factory = _FakeClientFactory(client)
    state = DroneStateStore()
    damage = DamageApplier(rpc=rpc, logger=logger)
    state.set_initial_hp(3, 100.0)

    missile_cfg = MissileConfig(
        speed=1000.0,
        speed_visual=0.0,
        hit_radius=100.0,
        hit_radius_unit="m",
        kill_on_hit=True,
        hit_timeout=1.0,
        debug_draw=False,
        trace_seconds=0.0,
        trace_dt=0.01,
    )
    ctx = WeaponContext(
        rpc=rpc,
        client_factory=factory,  # type: ignore[arg-type]
        weapon_map={0: {"MissileLauncher": "GunM"}},
        drone_map={3: "Drone3"},
        state=state,
        damage=damage,
        logger=logger,
        missile_cfg=missile_cfg,
    )
    from backend.defense_replay_oop.trace import Engagement

    MissileWeapon().execute(
        ctx,
        Engagement(defender_id=0, weapon="MissileLauncher", target_drone_id=3, damage=1.0, duration=None, raw={}),
    )
    time.sleep(0.05)
    assert state.is_destroyed(3) is True
    assert "missile_hit" in events


def test_laser_weapon_does_not_double_apply_damage_by_default() -> None:
    rpc = RpcCaller(lock=threading.RLock())
    events: list[str] = []

    def logger(event: str, *fields: Any) -> None:
        events.append(event)

    client = _FakeClient()
    factory = _FakeClientFactory(client)
    state = DroneStateStore()
    damage = DamageApplier(rpc=rpc, logger=logger)
    state.set_initial_hp(2, 100.0)

    cfg = MissileConfig(
        speed=1000.0,
        speed_visual=0.0,
        hit_radius=100.0,
        hit_radius_unit="m",
        kill_on_hit=False,
        hit_timeout=1.0,
        debug_draw=False,
        trace_seconds=0.0,
        trace_dt=0.01,
    )
    ctx = WeaponContext(
        rpc=rpc,
        client_factory=factory,  # type: ignore[arg-type]
        weapon_map={0: {"LaserCannon": "GunL"}},
        drone_map={2: "Drone2"},
        state=state,
        damage=damage,
        logger=logger,
        missile_cfg=cfg,
        laser_apply_backend=False,
        laser_sync_padding_s=0.0,
    )
    from backend.defense_replay_oop.trace import Engagement

    LaserWeapon().execute(
        ctx,
        Engagement(defender_id=0, weapon="LaserCannon", target_drone_id=2, damage=15.0, duration=0.01, raw={}),
    )
    time.sleep(0.05)
    assert state.get_hp(2, 100.0) == 100.0
