import json
import math
import os
import random
import sys
import time
from pathlib import Path
from typing import List, Tuple

VERBOSE = os.getenv("TRACE_LOG", "1") != "0"

def _log(*args):
    if VERBOSE:
        print(*args)
 

def _ensure_airsim():
    try:
        import airsim
        return True
    except Exception:
        p = os.getenv("AIRSIM_PYTHON_PATH")
        if p and os.path.isdir(p):
            if p not in sys.path:
                sys.path.append(p)
            try:
                import airsim
                return True
            except Exception:
                return False
        return False

def _load_trace(path):
    p = Path(path)
    with p.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and isinstance(data.get("generated"), dict):
        spec = dict(data["generated"])
        spec["source_base"] = str(p.parent)
        return _generate_steps_from_spec(spec)
    if not isinstance(data, list):
        raise ValueError("trace_root_not_list")
    return data

def _generate_steps_from_spec(spec: dict) -> list:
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

    base = []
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
                _log("trace_map_source", str(p))
                with p.open("r", encoding="utf-8") as f:
                    data = json.load(f)
                frames = data.get("frames", []) if isinstance(data, dict) else []
                _log("trace_map_frames", len(frames))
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
                    _log("trace_map_points", did, len(trajs.get(did, {})))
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
                    _log("trace_map_ready", len(ref_deltas))
                else:
                    _log("trace_map_empty")
            except Exception as e:
                _log("trace_map_error", str(e)[:120])
                ref_deltas = None
        else:
            _log("trace_map_skip", "missing_source_or_ids")
    else:
        _log("trace_map_skip", "trajectory_not_dict")

    rng = random.Random(seed)

    steps = []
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
                _log("trace_map_fallback", "advance_per_step")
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
        item = {"step": step, "time": round(step * dt, 3), "drones": drones}
        if step > 0:
            if every_n > 0 and step % every_n == 0:
                n = max(0, force_n)
            else:
                n = rng.choices([0, 1, 2], weights)[0]
            if n > 0:
                engagements = []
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
                if engagements:
                    item["engagements"] = engagements
        steps.append(item)
    return steps

def _write_generated_trace(path: str) -> None:
    steps = _generate_steps_from_spec(
        {
            "drones": 30,
            "steps": 100,
            "dt": 1.0,
            "advance_per_step": 5.0,
            "seed": 2026,
            "defenders": [0, 1],
            "formations": [
                {"start_id": 1, "origin": [0.0, 0.0], "rows": 5, "x_step": 2.0, "y_step": 2.0, "z": 2.0},
                {"start_id": 16, "origin": [0.0, 30.0], "rows": 5, "x_step": 2.0, "y_step": 2.0, "z": 2.0},
            ],
            "engagements": {
                "laser_damage": 15.0,
                "missile_damage": 100.0,
                "laser_duration": [0.8, 1.5],
                "force_every_n_steps": 5,
                "force_count": 2,
                "count_weights": [0.55, 0.35, 0.10],
            },
        }
    )

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(steps, ensure_ascii=False, indent=2), encoding="utf-8")
    print("trace_generated", len(steps), len(steps[0]["drones"]))

def _id_to_vehicle_map(first_drones, max_vehicles=30):
    ids = [d["id"] for d in first_drones]
    names = [f"Drone{i+1}" for i in range(min(len(ids), max_vehicles))]
    return {ids[i]: names[i] for i in range(len(names))}

def _to_ned(x, y, z):
    return float(x), float(y), -float(z)

def _yaw_deg(x0, y0, x1, y1):
    rad = math.atan2(y1 - y0, x1 - x0)
    return math.degrees(rad)

def _defense_lookup(step):
    ds = step.get("defenses", [])
    return {d["id"]: d for d in ds}

def _rpc_available(client, name):
    return hasattr(client, name)

def _rpc_call(client, name, *args):
    try:
        if hasattr(client, name):
            return getattr(client, name)(*args)
    except Exception:
        pass
    try:
        inner = getattr(client, "client", None)
        if inner and hasattr(inner, "call"):
            return inner.call(name, *args)
    except Exception:
        pass
    return None

 

 

def _apply_hp_id(client, did, hp, vname, max_hp=100.0, id_set=None):
    try:
        if _rpc_available(client, "setMaxHealthPoints"):
            client.setMaxHealthPoints(float(max_hp), vname)
            _log("max_hp_set_ok", vname, float(max_hp))
    except Exception:
        try:
            client.setMaxHealthPoints(float(max_hp))
            _log("max_hp_set_ok_novn", vname, float(max_hp))
        except Exception:
            _log("max_hp_set_fail", vname)
    if not _rpc_available(client, "setMaxHealthPoints"):
        r = _rpc_call(client, "setMaxHealthPoints", float(max_hp), vname)
        if r is not None:
            _log("max_hp_set_direct_ok", vname, float(max_hp))
    try:
        if id_set is not None and did in id_set:
            pass
        else:
            if _rpc_available(client, "setDroneId"):
                client.setDroneId(int(did), vname)
                if id_set is not None:
                    id_set.add(did)
                _log("id_set_ok", vname, int(did))
    except Exception:
        try:
            client.setDroneId(int(did))
            _log("id_set_ok_novn", vname, int(did))
        except Exception:
            _log("id_set_fail", vname)
    if (id_set is None or did not in id_set) and not _rpc_available(client, "setDroneId"):
        r = _rpc_call(client, "setDroneId", int(did), vname)
        if r is not None:
            _log("id_set_direct_ok", vname, int(did))
            if id_set is not None:
                id_set.add(did)
    cur_hp = None
    try:
        if _rpc_available(client, "getHealthPoints"):
            cur_hp = float(client.getHealthPoints(vname))
            _log("hp_get_ok", vname, cur_hp)
    except Exception:
        _log("hp_get_fail", vname)
    if cur_hp is None:
        r = _rpc_call(client, "getHealthPoints", vname)
        if r is not None:
            try:
                cur_hp = float(r)
                _log("hp_get_direct_ok", vname, cur_hp)
            except Exception:
                pass
    if cur_hp is None:
        try:
            state = client.getMultirotorState(vname)
            if hasattr(state, "health_points"):
                cur_hp = float(state.health_points)
                _log("hp_state_field_ok", vname, cur_hp)
        except Exception:
            _log("hp_state_field_fail", vname)
    ok = False
    try:
        if _rpc_available(client, "setHealthPoints"):
            client.setHealthPoints(float(hp), vname)
            ok = True
            _log("hp_set_ok", vname, float(hp))
    except Exception:
        try:
            client.setHealthPoints(float(hp))
            ok = True
            _log("hp_set_ok_novn", vname, float(hp))
        except Exception:
            _log("hp_set_fail", vname)
    if not ok and not _rpc_available(client, "setHealthPoints"):
        r = _rpc_call(client, "setHealthPoints", float(hp), vname)
        if r is not None:
            ok = True
            _log("hp_set_direct_ok", vname, float(hp))
    if not ok and cur_hp is not None:
        delta = float(hp) - float(cur_hp)
        if delta > 0:
            try:
                if _rpc_available(client, "heal"):
                    client.heal(float(delta), vname)
                    ok = True
                    _log("hp_heal_ok", vname, float(delta))
            except Exception:
                try:
                    client.heal(float(delta))
                    ok = True
                    _log("hp_heal_ok_novn", vname, float(delta))
                except Exception:
                    _log("hp_heal_fail", vname)
            if not ok:
                r = _rpc_call(client, "heal", float(delta), vname)
                if r is not None:
                    ok = True
                    _log("hp_heal_direct_ok", vname, float(delta))
        elif delta < 0:
            try:
                if _rpc_available(client, "takeDamage"):
                    client.takeDamage(float(-delta), vname)
                    ok = True
                    _log("hp_damage_ok", vname, float(-delta))
            except Exception:
                try:
                    client.takeDamage(float(-delta))
                    ok = True
                    _log("hp_damage_ok_novn", vname, float(-delta))
                except Exception:
                    _log("hp_damage_fail", vname)
            if not ok:
                r = _rpc_call(client, "takeDamage", float(-delta), vname)
                if r is not None:
                    ok = True
                    _log("hp_damage_direct_ok", vname, float(-delta))
    try:
        if _rpc_available(client, "setDroneName"):
            client.setDroneName(vname, vname)
            _log("name_set_ok", vname)
    except Exception:
        try:
            client.setDroneName(vname)
            _log("name_set_ok_novn", vname)
        except Exception:
            _log("name_set_fail", vname)
    if not _rpc_available(client, "setDroneName"):
        r = _rpc_call(client, "setDroneName", vname, vname)
        if r is not None:
            _log("name_set_direct_ok", vname)
def _try_plot_strings(client, strings: List[str], positions, color_rgba, size: float, duration: float):
    ok = False
    try:
        client.simPlotStrings(strings, positions, color_rgba, duration)
        print("hud_plot_ok_variant", "rgba_4args", len(strings))
        ok = True
    except Exception as e1:
        print("hud_plot_variant_fail", "rgba_4args", str(e1)[:120])
    if ok:
        return True
    try:
        client.simPlotStrings(strings, positions, color_rgba, size, duration)
        print("hud_plot_ok_variant", "rgba_5args", len(strings))
        ok = True
    except Exception as e2:
        print("hud_plot_variant_fail", "rgba_5args", str(e2)[:120])
    if ok:
        return True
    try:
        import airsim
        client.simPlotStrings(strings, positions, airsim.Vector3r(color_rgba[0], color_rgba[1], color_rgba[2]), duration)
        print("hud_plot_ok_variant", "vec3_4args", len(strings))
        ok = True
    except Exception as e3:
        print("hud_plot_variant_fail", "vec3_4args", str(e3)[:120])
    if ok:
        return True
    try:
        import airsim
        client.simPlotStrings(strings, positions, airsim.Vector3r(color_rgba[0], color_rgba[1], color_rgba[2]), size, duration)
        print("hud_plot_ok_variant", "vec3_5args", len(strings))
        ok = True
    except Exception as e4:
        print("hud_plot_variant_fail", "vec3_5args", str(e4)[:120])
    return ok

def main():
    trace_path = os.getenv("TRACE_PATH", "backend/data/trace.json")
    if "--generate" in sys.argv:
        _write_generated_trace(trace_path)
        return
    if not _ensure_airsim():
        print("no_airsim")
        return
    steps = _load_trace(trace_path)
    import airsim
    host_ip = os.getenv("HOST_IP")
    wait_s = float(os.getenv("AIRSIM_RETRY_WAIT", "1"))
    client = None
    while True:
        try:
            client = airsim.MultirotorClient(ip=host_ip) if host_ip else airsim.MultirotorClient()
            client.confirmConnection()
            print("connect_ok")
            break
        except Exception as e:
            print("connect_fail", str(e)[:120])
            time.sleep(wait_s)
    id_map = {}
    last_pos = {}
    start_time = None
    all_names = []
    id_set_once = set()
    for idx, step in enumerate(steps):
        if idx == 0:
            id_map = _id_to_vehicle_map(step.get("drones", []), max_vehicles=30)
            all_names = list(id_map.values())
            _log("id_map_built", id_map)
            # Place all drones to initial formation positions synchronously to avoid drift
            init_drones = step.get("drones", [])
            for d in init_drones:
                did = d["id"]
                vname = id_map.get(did)
                if not vname:
                    continue
                x, y, z = d["x"], d["y"], d.get("z", 2.0)
                xn, yn, zn = _to_ned(x, y, z)
                try:
                    client.enableApiControl(True, vname)
                    client.armDisarm(True, vname)
                    pose = airsim.Pose(airsim.Vector3r(xn, yn, zn), airsim.to_quaternion(0, 0, 0))
                    client.simSetVehiclePose(pose, True, vehicle_name=vname)
                    last_pos[did] = (x, y)
                    _log("placed_init", vname, xn, yn, zn)
                except Exception:
                    _log("place_init_fail", vname)
        t = step.get("time", 0.0)
        if start_time is None:
            start_time = time.time()
        else:
            target_wall = start_time + t
            while time.time() < target_wall:
                time.sleep(0.01)
        drones = step.get("drones", [])
        futs = []
        metas = []
        _log("step_begin", idx, t, len(drones))
        for d in drones:
            did = d["id"]
            vname = id_map.get(did)
            if not vname:
                continue
            x, y, z = d["x"], d["y"], d.get("z", 1000.0)
            xn, yn, zn = _to_ned(x, y, z)
            try:
                _apply_hp_id(client, did, d.get("hp", 100.0), vname, max_hp=100.0, id_set=id_set_once)
                prev = last_pos.get(did, (x, y))
                yaw = _yaw_deg(prev[0], prev[1], x, y)
                last_pos[did] = (x, y)
                speed = max(1.0, math.hypot(x - prev[0], y - prev[1]) / max(0.01, (t - (steps[idx-1]["time"] if idx > 0 else 0.0))))
                futs.append(client.moveToPositionAsync(xn, yn, zn, speed, vehicle_name=vname, yaw_mode=airsim.YawMode(False, yaw)))
                metas.append((did, xn, yn, zn, vname, d.get("status")))
                _log("move_cmd", vname, xn, yn, zn, speed)
            except Exception as e:
                _log("move_cmd_fail", vname, str(e)[:120])
        for f in futs:
            try:
                f.join()
            except Exception:
                _log("move_join_fail")
        _log("step_end", idx)
    print("done")

if __name__ == "__main__":
    main()
