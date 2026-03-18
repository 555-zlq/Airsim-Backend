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
    count = int(os.getenv("DRONE_COUNT", "10"))
    names = [f"Drone{i+1}" for i in range(count)]
    import airsim
    try:
        client = airsim.MultirotorClient(ip=host_ip) if host_ip else airsim.MultirotorClient()
        client.confirmConnection()
        for i, name in enumerate(names):
            try:
                client.enableApiControl(True, name)
                client.armDisarm(True, name)
                client.takeoffAsync(vehicle_name=name).join()
                client.moveToPositionAsync(20*i, 0, -10, 5, vehicle_name=name).join()
                client.simPrintLogMessage(f"UP {name}", name)
            except Exception as e:
                print("skip", name, str(e)[:120])
        time.sleep(1)
        print("ok")
    except Exception as e:
        print("fail", str(e)[:200])

if __name__ == "__main__":
    main()

