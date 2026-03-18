import os
import json
from pathlib import Path

def _settings_path():
    home = Path.home()
    docs = home / "Documents" / "AirSim"
    docs.mkdir(parents=True, exist_ok=True)
    return docs / "settings.json"

def _int_env(name, default):
    v = os.getenv(name)
    try:
        return int(v) if v is not None else default
    except ValueError:
        return default

def main():
    drone_count = _int_env("DRONE_COUNT", 30)
    sim_mode = os.getenv("SIM_MODE", "Multirotor")
    local_host_ip = os.getenv("LOCAL_HOST_IP", "0.0.0.0")
    vehicles = {}
    for i in range(drone_count):
        vehicles[f"Drone{i+1}"] = {"VehicleType": "SimpleFlight"}
    settings = {
        "SimMode": sim_mode,
        "LocalHostIp": local_host_ip,
        "Vehicles": vehicles
    }
    p = _settings_path()
    with p.open("w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
    print(str(p))

if __name__ == "__main__":
    main()

