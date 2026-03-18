from __future__ import annotations

import json
import random
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence


@dataclass(frozen=True)
class DroneFrame:
    """A single drone state in a trace step."""

    drone_id: int
    x: float
    y: float
    z: Optional[float]
    hp: Optional[float]
    status: Optional[str]


@dataclass(frozen=True)
class Engagement:
    """A single defense engagement request."""

    defender_id: int
    weapon: str
    target_drone_id: int
    damage: float
    duration: Optional[float]
    raw: Dict[str, Any]


@dataclass(frozen=True)
class TraceStep:
    """A single trace time step."""

    step_index: int
    time_s: float
    drones: List[DroneFrame]
    engagements: List[Engagement]


class TraceLoader:
    """Load and validate trace.json for the defense replay runner."""

    def load(self, path: str) -> List[TraceStep]:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("generated"), dict):
            spec = dict(data["generated"])
            spec["source_base"] = str(Path(path).parent)
            data = _generate_trace_dicts(spec)
        if not isinstance(data, list):
            raise ValueError("trace_root_not_list")
        return [self._parse_step(item) for item in data]

    def _parse_step(self, item: Any) -> TraceStep:
        if not isinstance(item, dict):
            raise ValueError("trace_step_not_object")
        step_index = int(item.get("step", 0))
        time_s = float(item.get("time", 0.0))
        drones_raw = item.get("drones", [])
        if not isinstance(drones_raw, list):
            raise ValueError("trace_drones_not_list")
        drones = [self._parse_drone(d) for d in drones_raw]
        engagements_raw = item.get("engagements", []) or []
        if not isinstance(engagements_raw, list):
            raise ValueError("trace_engagements_not_list")
        engagements = [self._parse_engagement(e) for e in engagements_raw]
        return TraceStep(step_index=step_index, time_s=time_s, drones=drones, engagements=engagements)

    def _parse_drone(self, item: Any) -> DroneFrame:
        if not isinstance(item, dict):
            raise ValueError("trace_drone_not_object")
        did = int(item.get("id"))
        x = float(item.get("x", 0.0))
        y = float(item.get("y", 0.0))
        z_val = item.get("z", None)
        z = None if z_val is None else float(z_val)
        hp_val = item.get("hp", None)
        hp = None if hp_val is None else float(hp_val)
        status_val = item.get("status", None)
        status = None if status_val is None else str(status_val)
        return DroneFrame(drone_id=did, x=x, y=y, z=z, hp=hp, status=status)

    def _parse_engagement(self, item: Any) -> Engagement:
        if not isinstance(item, dict):
            raise ValueError("trace_engagement_not_object")
        defender_id = int(item.get("defender_id", 0))
        weapon = str(item.get("weapon", ""))
        target_id = int(item.get("target_drone_id", 0))
        damage = float(item.get("damage", 0.0))
        duration_val = item.get("duration", None)
        duration = None if duration_val is None else float(duration_val)
        return Engagement(
            defender_id=defender_id,
            weapon=weapon,
            target_drone_id=target_id,
            damage=damage,
            duration=duration,
            raw=dict(item),
        )


def _generate_trace_dicts(spec: Dict[str, Any]) -> List[Dict[str, Any]]:
    steps_n = int(spec.get("steps", 100))
    dt = float(spec.get("dt", 1.0))
    adv_per_step = float(spec.get("advance_per_step", 5.0))
    seed = int(spec.get("seed", 2026))
    defenders = spec.get("defenders", [0, 1])
    if not isinstance(defenders, list) or not defenders:
        defenders = [0, 1]
    defenders_i = [int(x) for x in defenders]

    formations = spec.get("formations")
    if not isinstance(formations, list) or not formations:
        formations = [
            {"start_id": 1, "origin": [0.0, 0.0]},
            {"start_id": 16, "origin": [0.0, 30.0]},
        ]

    base: List[tuple[int, float, float, float]] = []
    for f in formations:
        if not isinstance(f, dict):
            continue
        start_id = int(f.get("start_id", 1))
        origin = f.get("origin", [0.0, 0.0])
        ox = float(origin[0]) if isinstance(origin, (list, tuple)) and len(origin) >= 2 else 0.0
        oy = float(origin[1]) if isinstance(origin, (list, tuple)) and len(origin) >= 2 else 0.0
        rows = int(f.get("rows", 5))
        x_step = float(f.get("x_step", 2.0))
        y_step = float(f.get("y_step", 2.0))
        z = float(f.get("z", 2.0))
        did = start_id
        for row in range(rows):
            n = row + 1
            x = ox - row * x_step
            for i in range(n):
                y = oy + (i - (n - 1) / 2.0) * y_step
                base.append((did, x, y, z))
                did += 1

    drone_count = int(spec.get("drones", len(base)))
    if drone_count > 0:
        base = base[:drone_count]

    engagements_spec = spec.get("engagements", {})
    if not isinstance(engagements_spec, dict):
        engagements_spec = {}
    laser_damage = float(engagements_spec.get("laser_damage", 15.0))
    missile_damage = float(engagements_spec.get("missile_damage", 100.0))
    dur_range = engagements_spec.get("laser_duration", [0.8, 1.5])
    if not isinstance(dur_range, list) or len(dur_range) < 2:
        dur_range = [0.8, 1.5]
    dur_lo, dur_hi = float(dur_range[0]), float(dur_range[1])
    every_n = int(engagements_spec.get("force_every_n_steps", 5))
    force_n = int(engagements_spec.get("force_count", 2))
    weights = engagements_spec.get("count_weights", [0.55, 0.35, 0.10])
    if not isinstance(weights, list) or len(weights) < 3:
        weights = [0.55, 0.35, 0.10]

    traj_spec = spec.get("trajectory", {})
    ref_deltas = None
    if isinstance(traj_spec, dict):
        source = traj_spec.get("source")
        drone_ids = traj_spec.get("drone_ids")
        if not isinstance(drone_ids, list) or not drone_ids:
            drone_id = int(traj_spec.get("drone_id", base[0][0] if base else 1))
            drone_ids = [drone_id]
        drone_ids = [int(x) for x in drone_ids]
        scale = float(traj_spec.get("scale", 1.0))
        if isinstance(source, str) and source and drone_ids:
            try:
                base_dir = traj_spec.get("source_base") or spec.get("source_base")
                if base_dir and not Path(source).is_absolute():
                    p = Path(base_dir) / source
                else:
                    p = Path(source)
                print("trace_map_source", str(p))
                with p.open("r", encoding="utf-8") as f:
                    data = json.load(f)
                frames = data.get("frames", []) if isinstance(data, dict) else []
                print("trace_map_frames", len(frames))
                trajs = {did: {} for did in drone_ids}
                for frame in frames:
                    s = int(frame.get("step", 0))
                    if s < 0 or s >= steps_n:
                        continue
                    for d in frame.get("drones", []):
                        did = int(d.get("id", -1))
                        if did in trajs:
                            trajs[did][s] = (float(d.get("x", 0.0)), float(d.get("y", 0.0)))
                for did in drone_ids:
                    print("trace_map_points", did, len(trajs.get(did, {})))
                deltas = []
                for did in drone_ids:
                    traj = trajs.get(did) or {}
                    if not traj:
                        continue
                    if 0 in traj:
                        start = traj[0]
                    else:
                        first_step = min(traj.keys())
                        start = traj[first_step]
                    last = start
                    series = []
                    for s in range(steps_n):
                        if s in traj:
                            last = traj[s]
                        series.append(((last[0] - start[0]) * scale, (last[1] - start[1]) * scale))
                    deltas.append(series)
                if deltas:
                    ref_deltas = deltas
                    print("trace_map_ready", len(ref_deltas))
                else:
                    print("trace_map_empty")
            except Exception as e:
                print("trace_map_error", str(e)[:120])
                ref_deltas = None
        else:
            print("trace_map_skip", "missing_source_or_ids")
    else:
        print("trace_map_skip", "trajectory_not_dict")

    rng = random.Random(seed)

    out: List[Dict[str, Any]] = []
    for step in range(steps_n):
        if ref_deltas:
            drones = []
            for idx, (did, x0, y0, z0) in enumerate(base):
                series = ref_deltas[idx % len(ref_deltas)]
                dx, dy = series[step]
                drones.append(
                    {
                        "id": did,
                        "x": round(x0 + dx, 3),
                        "y": round(y0 + dy, 3),
                        "z": float(z0),
                        "hp": 100.0,
                        "status": "ACTIVE",
                    }
                )
        else:
            if step == 0:
                print("trace_map_fallback", "advance_per_step")
            adv = step * adv_per_step
            drones = [
                {
                    "id": did,
                    "x": round(x0 + adv, 3),
                    "y": round(y0, 3),
                    "z": float(z0),
                    "hp": 100.0,
                    "status": "ACTIVE",
                }
                for (did, x0, y0, z0) in base
            ]
        item: Dict[str, Any] = {"step": step, "time": round(step * dt, 3), "drones": drones}

        if step > 0:
            if every_n > 0 and step % every_n == 0:
                n = max(0, force_n)
            else:
                n = rng.choices([0, 1, 2], weights)[0]
            if n > 0:
                engagements: List[Dict[str, Any]] = []
                for _ in range(n):
                    defender_id = int(rng.choice(defenders_i))
                    weapon = rng.choice(["LaserCannon", "MissileLauncher"])
                    target = int(rng.randint(1, max(1, len(base))))
                    if weapon == "LaserCannon":
                        engagements.append(
                            {
                                "defender_id": defender_id,
                                "weapon": weapon,
                                "target_drone_id": target,
                                "damage": laser_damage,
                                "duration": round(rng.uniform(dur_lo, dur_hi), 2),
                            }
                        )
                    else:
                        engagements.append(
                            {
                                "defender_id": defender_id,
                                "weapon": weapon,
                                "target_drone_id": target,
                                "damage": missile_damage,
                            }
                        )
                item["engagements"] = engagements

        out.append(item)
    return out
