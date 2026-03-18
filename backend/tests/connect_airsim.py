import os
import sys

def _ensure_airsim_on_path():
    try:
        import airsim  # noqa
        return True
    except Exception:
        p = os.getenv("AIRSIM_PYTHON_PATH")
        if p and os.path.isdir(p):
            if p not in sys.path:
                sys.path.append(p)
            try:
                import airsim  # noqa
                return True
            except Exception:
                return False
        return False

def main():
    ok = _ensure_airsim_on_path()
    if not ok:
        print("no_airsim")
        return
    host_ip = os.getenv("HOST_IP")
    try:
        import airsim
        client = airsim.MultirotorClient(ip=host_ip) if host_ip else airsim.MultirotorClient()
        client.confirmConnection()
        print("connected")
    except Exception as e:
        print("connect_fail", str(e)[:200])

if __name__ == "__main__":
    main()
