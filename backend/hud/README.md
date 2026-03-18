# DroneHUDManager

- 依赖：airsim>=1.6.0
- 功能：在每架无人机头顶生成 Cube 作为血条，通过缩放 X 轴反映血量百分比，并在其上方 0.5m 绘制 ID 文本
- 坐标：使用 NED，z 越负越高；血条位置 z-2.0，文本位置 z-2.5

运行步骤：
- 确保 UE4 AirSim 环境已启动，并配置了 Drone1..Drone3 车辆
- Windows/WSL 运行：
  - python backend/hud/DroneHUDManager.py
- 观察 60 帧更新，结束后会自动销毁 HUD 物体

注意事项：
- 若 simPlotStrings 在你的 AirSim 版本不可用，文本绘制会静默失败；建议在 UE 侧使用 TextRender 组件作为替代
- 初始颜色设置依赖 simSetObjectTint 接口，若不可用则跳过
