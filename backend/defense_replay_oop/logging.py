from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Optional, Protocol, Set


class EventLogger(Protocol):
    """Structured event logger for the defense replay pipeline."""

    def emit(self, event: str, *fields: Any) -> None:
        """Emit a structured event."""


@dataclass(frozen=True)
class ConsoleEventLogger:
    """Console logger that can filter events.

    Args:
        enabled: If false, emits nothing.
        allow: If provided, only events in this set are emitted.
    """

    enabled: bool = True
    allow: Optional[Set[str]] = None

    def emit(self, event: str, *fields: Any) -> None:
        if not self.enabled:
            return
        if self.allow is not None and event not in self.allow:
            return
        if fields:
            print(event, *fields)
        else:
            print(event)


def default_defense_events() -> Set[str]:
    """Return the default set of defense-related events kept in logs."""

    return {
        "connect_ok",
        "connect_fail",
        "warn_no_weapon_map",
        "warn_simGetDefenseGroups_unavailable",
        "defense_groups_raw",
        "weapon_map_override",
        "weapon_map_env",
        "weapon_map_auto",
        "warn_no_laser",
        "warn_no_missile",
        "warn_unknown_target",
        "warn_unknown_weapon",
        "engagement_begin",
        "laser_fire_tracking",
        "laser_fail",
        "missile_fire_tracking",
        "missile_spawn_fail",
        "missile_hit",
        "damage_apply",
        "drone_destroyed",
    }


def make_console_logger(verbose: bool) -> EventLogger:
    """Create a console logger for the app.

    Args:
        verbose: When true, emits events; otherwise emits nothing.
    """

    return ConsoleEventLogger(enabled=verbose, allow=default_defense_events())
