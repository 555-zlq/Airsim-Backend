import os
import sys
import time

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

def main():
    if not _ensure_airsim():
        print("no_airsim")
        return
    host_ip = os.getenv("HOST_IP")
    names = [f"Drone{i+1}" for i in range(6)]
    # NED meters, z down positive
    pts = [
        (0.0, 0.0, 2.0),
        (1.0, -0.5, 2.0),
        (1.0, 0.5, 2.0),
        (2.0, -1.0, 2.0),
        (2.0, 0.0, 2.0),
        (2.0, 1.0, 2.0),
    ]
    import airsim
    try:
        client = airsim.MultirotorClient(ip=host_ip) if host_ip else airsim.MultirotorClient()
        client.confirmConnection()
        for name, (x, y, z) in zip(names, pts):
            try:
                client.enableApiControl(True, name)
                client.armDisarm(True, name)
                pose = airsim.Pose(airsim.Vector3r(x, y, -z), airsim.to_quaternion(0, 0, 0))
                client.simSetVehiclePose(pose, True, vehicle_name=name)
                client.simPrintLogMessage(f"POSE {name}", name)
            except Exception as e:
                print("skip", name, str(e)[:120])
        time.sleep(1)
        print("ok")
    except Exception as e:
        print("fail", str(e)[:200])

if __name__ == "__main__":
    main()

