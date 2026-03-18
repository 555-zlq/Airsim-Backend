from __future__ import annotations

import os
import sys
import threading
from dataclasses import dataclass
from types import ModuleType
from typing import Any, Callable, Optional

from .config import AirSimImportConfig


class AirSimImportError(RuntimeError):
    """Raised when the AirSim Python module cannot be imported."""


def ensure_airsim_importable(cfg: AirSimImportConfig) -> None:
    """Ensure the airsim Python module is importable by adjusting sys.path.

    Args:
        cfg: AirSim PythonClient lookup configuration.

    Raises:
        AirSimImportError: If the module cannot be imported after path injection.
    """

    candidates = [
        cfg.airsim_python_path,
        cfg.airsim_python_path_wsl,
        "/mnt/f/AirSim/PythonClient",
    ]
    for p in candidates:
        if p and os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)
    try:
        import airsim  # noqa: F401
    except Exception as e:
        raise AirSimImportError(str(e)) from e


def import_airsim(cfg: AirSimImportConfig) -> ModuleType:
    """Import and return the airsim module after ensuring it is importable."""

    ensure_airsim_importable(cfg)
    import airsim  # type: ignore

    return airsim  # type: ignore[return-value]


@dataclass
class RpcCaller:
    """Thread-safe RPC adapter that supports name-based fallback calls."""

    lock: threading.RLock

    def call(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        with self.lock:
            return fn(*args, **kwargs)

    def call_name(self, client: Any, name: str, *args: Any) -> Any:
        with self.lock:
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

    def available(self, client: Any, name: str) -> bool:
        return hasattr(client, name)


@dataclass(frozen=True)
class AirSimClientFactory:
    """Factory for creating and connecting AirSim MultirotorClient instances."""

    airsim: ModuleType
    rpc: RpcCaller
    host_ip: Optional[str]

    def create(self) -> Any:
        client = self.airsim.MultirotorClient(ip=self.host_ip) if self.host_ip else self.airsim.MultirotorClient()
        try:
            self.rpc.call(client.confirmConnection)
        except Exception:
            pass
        return client
