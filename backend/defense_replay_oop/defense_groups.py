from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Iterable, Mapping, Optional

from .logging import EventLogger
from .rpc import RpcCaller


def _normalize_groups(groups: Any) -> Iterable[Any]:
    if groups is None:
        return []
    if isinstance(groups, (bytes, bytearray)):
        try:
            groups = groups.decode("utf-8", errors="replace")
        except Exception:
            return [groups]
    if isinstance(groups, str):
        s = groups.strip()
        if s.startswith("{") or s.startswith("["):
            try:
                groups = json.loads(s)
            except Exception:
                return [groups]
    if isinstance(groups, list):
        return groups
    if isinstance(groups, tuple):
        return list(groups)
    if isinstance(groups, dict):
        v = groups.get("groups")
        if isinstance(v, list):
            return v
        return list(groups.values())
    return [groups]


def _summarize_groups(groups: Any) -> Dict[str, Any]:
    try:
        t = type(groups).__name__
    except Exception:
        t = "unknown"
    summary: Dict[str, Any] = {"type": t}
    try:
        if isinstance(groups, list):
            summary["len"] = len(groups)
            summary["item_types"] = sorted({type(x).__name__ for x in groups[:6]})
        elif isinstance(groups, tuple):
            summary["len"] = len(groups)
            summary["item_types"] = sorted({type(x).__name__ for x in list(groups)[:6]})
        elif isinstance(groups, dict):
            keys = list(groups.keys())
            summary["keys"] = [str(k) for k in keys[:12]]
        else:
            summary["repr"] = str(groups)[:240]
    except Exception:
        summary["repr"] = str(groups)[:240] if groups is not None else "None"
    return summary


@dataclass(frozen=True)
class DefenseGroupDiscovery:
    """Discover defense guns for each defender id."""

    rpc: RpcCaller
    logger: EventLogger
    env: Mapping[str, str]

    def find_weapon_guns(self, client: Any, override: Optional[Dict[int, Dict[str, str]]] = None) -> Dict[int, Dict[str, str]]:
        if override:
            self.logger.emit("weapon_map_override", override)
            return override
        env_multi = self.env.get("DEFENSE_GUNS_JSON")
        if env_multi:
            try:
                raw = json.loads(env_multi)
                if isinstance(raw, dict):
                    parsed: Dict[int, Dict[str, str]] = {}
                    for k, v in raw.items():
                        did = int(k)
                        if isinstance(v, dict):
                            parsed[did] = {str(wk): str(wv) for wk, wv in v.items()}
                    if parsed:
                        self.logger.emit("weapon_map_env", parsed)
                        return parsed
            except Exception:
                pass
        env_defender = self.env.get("DEFENDER_ID")
        env_laser = self.env.get("LASER_GUN_NAME")
        env_missile = self.env.get("MISSILE_GUN_NAME")
        if env_defender and (env_laser or env_missile):
            try:
                did = int(env_defender)
                m: Dict[str, str] = {}
                if env_laser:
                    m["LaserCannon"] = env_laser
                if env_missile:
                    m["MissileLauncher"] = env_missile
                self.logger.emit("weapon_map_env", did, m)
                return {did: m}
            except Exception:
                pass
        try:
            groups = self.rpc.call(getattr(client, "simGetDefenseGroups"))
        except Exception as e:
            groups = self.rpc.call_name(client, "simGetDefenseGroups")
            if groups is None:
                self.logger.emit("warn_simGetDefenseGroups_unavailable", str(e)[:160])
                return {}
        self.logger.emit("defense_groups_raw", _summarize_groups(groups))
        result: Dict[int, Dict[str, str]] = {}
        for g in _normalize_groups(groups):
            if isinstance(g, dict):
                defender_id = g.get("defender_id")
                guns = g.get("guns", [])
            else:
                defender_id = getattr(g, "defender_id", None)
                guns = getattr(g, "guns", [])
            if defender_id is None:
                continue
            mapping: Dict[str, str] = {}
            for gun in guns:
                if isinstance(gun, dict):
                    name = str(gun.get("name") or gun.get("gun_name") or gun.get("id") or gun)
                else:
                    name = str(gun)
                name_lower = name.lower()
                if "laser" in name_lower and "LaserCannon" not in mapping:
                    mapping["LaserCannon"] = name
                if ("missile" in name_lower or "missle" in name_lower) and "MissileLauncher" not in mapping:
                    mapping["MissileLauncher"] = name
            result[int(defender_id)] = mapping
        self.logger.emit("weapon_map_auto", result)
        return result
