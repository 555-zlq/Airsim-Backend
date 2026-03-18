import os

class DroneController:
    def __init__(self, host_ip=None):
        self.client = None
        self.host_ip = host_ip or os.getenv("HOST_IP")
        try:
            import airsim
            self.client = airsim.MultirotorClient(ip=self.host_ip) if self.host_ip else airsim.MultirotorClient()
            self.client.confirmConnection()
        except Exception:
            self.client = None

    def update_pose(self, vehicle_name, x, y, z):
        if self.client is None:
            return False
        try:
            import airsim
            pose = airsim.Pose(airsim.Vector3r(x, y, z), airsim.to_quaternion(0, 0, 0))
            self.client.simSetVehiclePose(pose, True, vehicle_name=vehicle_name)
            return True
        except Exception:
            return False

