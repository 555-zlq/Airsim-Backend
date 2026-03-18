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
    vehicle = os.getenv("VEHICLE_NAME", "Drone1")
    import airsim
    try:
        client = airsim.MultirotorClient(ip=host_ip) if host_ip else airsim.MultirotorClient()
        client.confirmConnection()
        client.enableApiControl(True, vehicle)
        client.armDisarm(True, vehicle)
        client.takeoffAsync(vehicle_name=vehicle).join()
        client.moveToPositionAsync(0, 0, -10, 5, vehicle_name=vehicle).join()
        client.simPrintLogMessage("Connected OK", vehicle)
        pos = client.getMultirotorState(vehicle).kinematics_estimated.position
        p0 = airsim.Vector3r(pos.x_val, pos.y_val, pos.z_val)
        p1 = airsim.Vector3r(pos.x_val, pos.y_val, pos.z_val + 5)
        client.simPlotLineList([p0, p1], airsim.Vector3r(0, 0, 255), 5, 10)
        time.sleep(1)
        print("ok")
    except Exception as e:
        print("fail", str(e)[:200])

if __name__ == "__main__":
    main()

