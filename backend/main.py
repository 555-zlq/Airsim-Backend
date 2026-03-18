import os
from pathlib import Path
from backend.parsers.trace_parser import TraceParser
from backend.controllers.drone_controller import DroneController

def _default_trace_path():
    return Path("backend/data/trace.json")

def main():
    trace_path = os.getenv("TRACE_PATH") or str(_default_trace_path())
    controller = DroneController()
    parser = TraceParser(trace_path)
    if len(parser.frames) == 0:
        print("no_frames")
        return
    f0 = parser.get_by_step(0) or parser.frames[0]
    drones = f0.get("drones", [])
    for idx, d in enumerate(drones):
        x = float(d.get("x", 0.0))
        y = float(d.get("y", 0.0))
        z = -float(d.get("z", 0.0))
        name = f"Drone{idx+1}"
        controller.update_pose(name, x, y, z)
    print("done")

if __name__ == "__main__":
    main()

