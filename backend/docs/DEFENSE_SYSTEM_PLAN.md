# 防御集团实现方案

---

## 一、整体架构

```
trace.json（包含 drones + engagements）
      ↓
Python 控制器（逐 step 回放）
      ↓ AirSim RPC API
      ├── simSetObjectPose()   → 更新无人机位置
      ├── setHealthPoints()    → 更新无人机 HP
      ├── simSpawnObject()     → 动态生成导弹/激光特效
      ├── simSetObjectPose()   → 驱动导弹飞行/激光朝向
      └── simDestroyObject()  → 销毁特效

UE4 场景
      ├── 导弹发射车 BP_MissileLauncher（静态，手动放置）
      ├── 激光炮 BP_LaserCannon（静态，手动放置）
      ├── 导弹 BP_Missile（动态生成）
      └── 激光 BP_Laser（动态生成）
```

---

## 二、trace.json 格式说明

每个 step 包含 `drones` 数组（必须）和 `engagements` 数组（可选）：

```json
[
  {
    "step": 0,
    "time": 0.0,
    "drones": [
      { "id": 270, "type": "ATTACK", "x": 1000.0, "y": 2000.0, "hp": 60.0, "status": "ACTIVE" },
      { "id": 271, "type": "ATTACK", "x": -28000.0, "y": -2478.28, "hp": 60.0, "status": "ACTIVE" }
    ]
  },
  {
    "step": 1,
    "time": 1.0,
    "drones": [
      { "id": 270, "type": "ATTACK", "x": 1400.0, "y": 2000.0, "hp": 60.0, "status": "ACTIVE" },
      { "id": 271, "type": "ATTACK", "x": -28000.0, "y": -2478.28, "hp": 60.0, "status": "DESTROYED" }
    ],
    "engagements": [
      { "defender_id": 1, "weapon": "SAM", "target_drone_id": 271 }
    ]
  }
]
```

字段说明：
- `step`：步骤序号
- `time`：时间戳（秒），控制回放速度
- `drones[].id`：无人机唯一 ID
- `drones[].x/y`：位置坐标（米），z 固定为飞行高度
- `drones[].hp`：当前血量
- `drones[].status`：`ACTIVE`（存活）或 `DESTROYED`（已摧毁）
- `engagements[].defender_id`：防御单元 ID（对应配置中的 defenders 字典）
- `engagements[].weapon`：武器类型，`SAM`（导弹）或 `LASER`（激光）
- `engagements[].target_drone_id`：目标无人机 ID

---

## 三、前端（UE4）实现步骤

### 3.1 创建导弹发射车 Blueprint

1. Content Browser 右键 → **Blueprint Class** → 父类选 **Actor**
2. 命名为 `BP_MissileLauncher`
3. 添加 `StaticMeshComponent`，选择合适的炮台 Mesh（或用方块临时代替）
4. 编译保存
5. **拖入场景中**，放置到防御阵地位置，记录其世界坐标

### 3.2 创建激光炮 Blueprint

1. 同上，命名为 `BP_LaserCannon`
2. 添加 `StaticMeshComponent`
3. 编译保存
4. **拖入场景中**，记录其世界坐标

### 3.3 创建导弹特效 Blueprint

1. 右键 → **Blueprint Class** → 父类选 **Actor**
2. 命名为 `BP_Missile`
3. 添加组件：
   - `StaticMeshComponent`：细长导弹形状（或方块临时代替）
   - `ParticleSystemComponent`：尾焰，使用 `/AirSim/StarterContent/Particles/P_Explosion`
4. 编译保存（**不要放入场景**，由 Python 动态生成）

### 3.4 创建激光特效 Blueprint

1. 命名为 `BP_Laser`
2. 添加组件：
   - `StaticMeshComponent`：细长半透明红色/蓝色 Mesh 模拟激光束
   - 或 `ParticleSystemComponent`：激光粒子特效
3. 编译保存（**不要放入场景**，由 Python 动态生成）

### 3.5 获取 Blueprint 资源路径

在 Content Browser 中右键每个 Blueprint → **Copy Reference**，得到类似：
```
Blueprint'/Game/Blueprints/BP_Missile.BP_Missile'
Blueprint'/Game/Blueprints/BP_Laser.BP_Laser'
```
将这些路径填入 Python 脚本的配置部分。

---

## 四、后端（Python）实现

### 4.1 配置说明

脚本顶部需要手动配置以下内容：

```python
# 无人机飞行高度（米，AirSim 中 Z 轴向上为负）
DRONE_ALTITUDE = -1000.0

# 无人机 id → AirSim vehicle_name 的映射
# 根据 settings.json 中配置的无人机数量填写
DRONE_MAP = {
    270: "Drone1",
    271: "Drone2",
    # 根据实际 trace.json 中的 id 扩展
}

# 防御单元配置
# pos 为 UE4 场景中的世界坐标（米），从步骤 3.1/3.2 中记录
DEFENDERS = {
    1: {"type": "SAM",   "pos": (0.0,   0.0,  -10.0)},
    2: {"type": "LASER", "pos": (10.0,  0.0,  -10.0)},
}

# Blueprint 资源路径（从步骤 3.5 中复制）
MISSILE_BP = "Blueprint'/Game/DefenceGroup/BP_Missle.BP_Missle''"
LASER_BP   = "Blueprint'/Game/DefenceGroup/BP_Laser.BP_Laser''"

# 武器参数
MISSILE_SPEED = 100.0   # 导弹速度（米/秒）
MISSILE_HIT_RADIUS = 5.0  # 命中判定半径（米）
MISSILE_DAMAGE = 30.0   # 导弹伤害值

LASER_DPS = 20.0        # 激光每秒伤害
LASER_DURATION = 1.0    # 激光持续时间（秒）
```

### 4.2 完整 Python 脚本

```python
import airsim
import json
import time
import math
import threading

# ============================================================
# 配置区域（根据实际情况修改）
# ============================================================

TRACE_FILE = "trace.json"

DRONE_ALTITUDE = -1000.0  # 飞行高度，AirSim Z 轴向上为负

DRONE_MAP = {
    270: "Drone1",
    271: "Drone2",
}

DEFENDERS = {
    1: {"type": "SAM",   "pos": (860.0,  -2410.0,  730.0)},
    2: {"type": "SAM",   "pos": (-140.0,  -4410.0,  690.0)},
    3: {"type": "LASER", "pos": (-330.0, -3250.0,  820.0)},
    4: {"type": "LASER", "pos": (1190.0, -5410.0, 690.0)},
}

MISSILE_BP = "Blueprint'/Game/Blueprints/BP_Missile.BP_Missile'"
LASER_BP   = "Blueprint'/Game/Blueprints/BP_Laser.BP_Laser'"

MISSILE_SPEED      = 100.0
MISSILE_HIT_RADIUS = 5.0
MISSILE_DAMAGE     = 30.0

LASER_DPS      = 20.0
LASER_DURATION = 1.0

# ============================================================
# 工具函数
# ============================================================

def get_drone_name(drone_id):
    """根据 trace.json 中的 id 获取 AirSim vehicle_name"""
    return DRONE_MAP.get(drone_id)


def trace_to_airsim_pose(x, y, z=None):
    """将 trace.json 坐标转换为 AirSim Pose
    trace.json 坐标单位为米，AirSim Z 轴向上为负
    """
    az = z if z is not None else DRONE_ALTITUDE
    return airsim.Pose(
        airsim.Vector3r(x, y, az),
        airsim.Quaternionr(0, 0, 0, 1)
    )


# ============================================================
# 武器逻辑
# ============================================================

def fire_missile(client, defender_id, target_drone_id):
    """
    发射导弹：
    1. 在发射车位置生成 BP_Missile
    2. 每 50ms 更新导弹位置，追踪目标
    3. 距离小于命中半径时扣血并销毁导弹
    """
    defender = DEFENDERS[defender_id]
    target_name = get_drone_name(target_drone_id)
    if not target_name:
        print(f"[WARN] 未找到无人机 id={target_drone_id} 的映射")
        return

    missile_name = f"Missile_{defender_id}_{target_drone_id}_{int(time.time()*1000)}"
    sx, sy, sz = defender["pos"]
    start_pose = airsim.Pose(
        airsim.Vector3r(sx, sy, sz),
        airsim.Quaternionr(0, 0, 0, 1)
    )

    try:
        client.simSpawnObject(missile_name, MISSILE_BP, start_pose,
                              airsim.Vector3r(1, 1, 1), is_blueprint=True)
        print(f"[SAM] 发射导弹 {missile_name} → 目标 {target_name}")
    except Exception as e:
        print(f"[ERROR] 生成导弹失败: {e}")
        return

    dt = 0.05
    hit = False

    for _ in range(400):  # 最多追踪 20 秒
        try:
            target_pose = client.simGetObjectPose(target_name)
            missile_pose = client.simGetObjectPose(missile_name)
        except Exception:
            break

        tx = target_pose.position.x_val
        ty = target_pose.position.y_val
        tz = target_pose.position.z_val
        mx = missile_pose.position.x_val
        my = missile_pose.position.y_val
        mz = missile_pose.position.z_val

        dx, dy, dz = tx - mx, ty - my, tz - mz
        dist = math.sqrt(dx**2 + dy**2 + dz**2)

        if dist < MISSILE_HIT_RADIUS:
            # 命中
            try:
                current_hp = client.getHealthPoints(target_name)
                new_hp = max(0.0, current_hp - MISSILE_DAMAGE)
                client.setHealthPoints(new_hp, target_name)
                print(f"[SAM] 命中 {target_name}！HP: {current_hp:.1f} → {new_hp:.1f}")
            except Exception as e:
                print(f"[ERROR] 扣血失败: {e}")
            hit = True
            break

        # 移动导弹
        step = MISSILE_SPEED * dt / dist
        new_pose = airsim.Pose(
            airsim.Vector3r(mx + dx * step, my + dy * step, mz + dz * step),
            airsim.Quaternionr(0, 0, 0, 1)
        )
        try:
            client.simSetObjectPose(missile_name, new_pose)
        except Exception:
            break

        time.sleep(dt)

    # 销毁导弹
    try:
        client.simDestroyObject(missile_name)
        status = "命中" if hit else "未命中（超时）"
        print(f"[SAM] 导弹 {missile_name} 已销毁（{status}）")
    except Exception as e:
        print(f"[ERROR] 销毁导弹失败: {e}")


def fire_laser(client, defender_id, target_drone_id):
    """
    发射激光：
    1. 在激光炮位置生成 BP_Laser
    2. 持续 LASER_DURATION 秒，每帧更新激光朝向目标
    3. 持续扣血
    4. 结束后销毁激光对象
    """
    defender = DEFENDERS[defender_id]
    target_name = get_drone_name(target_drone_id)
    if not target_name:
        print(f"[WARN] 未找到无人机 id={target_drone_id} 的映射")
        return

    laser_name = f"Laser_{defender_id}_{target_drone_id}_{int(time.time()*1000)}"
    sx, sy, sz = defender["pos"]
    start_pose = airsim.Pose(
        airsim.Vector3r(sx, sy, sz),
        airsim.Quaternionr(0, 0, 0, 1)
    )

    try:
        client.simSpawnObject(laser_name, LASER_BP, start_pose,
                              airsim.Vector3r(1, 1, 1), is_blueprint=True)
        print(f"[LASER] 发射激光 {laser_name} → 目标 {target_name}")
    except Exception as e:
        print(f"[ERROR] 生成激光失败: {e}")
        return

    dt = 0.1
    elapsed = 0.0

    while elapsed < LASER_DURATION:
        try:
            target_pose = client.simGetObjectPose(target_name)
            client.simSetObjectPose(laser_name, target_pose)

            current_hp = client.getHealthPoints(target_name)
            new_hp = max(0.0, current_hp - LASER_DPS * dt)
            client.setHealthPoints(new_hp, target_name)
            print(f"[LASER] 照射 {target_name}，HP: {current_hp:.1f} → {new_hp:.1f}")
        except Exception as e:
            print(f"[ERROR] 激光更新失败: {e}")
            break

        time.sleep(dt)
        elapsed += dt

    try:
        client.simDestroyObject(laser_name)
        print(f"[LASER] 激光 {laser_name} 已结束")
    except Exception as e:
        print(f"[ERROR] 销毁激光失败: {e}")


def handle_engagement(client, engagement):
    """根据武器类型分发到对应的开火函数（在独立线程中执行）"""
    weapon = engagement.get("weapon", "").upper()
    defender_id = engagement["defender_id"]
    target_id = engagement["target_drone_id"]

    if weapon == "SAM":
        fire_missile(client, defender_id, target_id)
    elif weapon == "LASER":
        fire_laser(client, defender_id, target_id)
    else:
        print(f"[WARN] 未知武器类型: {weapon}")


# ============================================================
# 主回放逻辑
# ============================================================

def main():
    client = airsim.MultirotorClient()
    client.confirmConnection()
    print("[INFO] 已连接到 AirSim")

    # 为所有无人机启用 API 控制
    for drone_name in DRONE_MAP.values():
        try:
            client.enableApiControl(True, drone_name)
            client.armDisarm(True, drone_name)
        except Exception as e:
            print(f"[WARN] 启用 {drone_name} API 控制失败: {e}")

    # 读取 trace.json
    with open(TRACE_FILE, "r", encoding="utf-8") as f:
        trace = json.load(f)

    print(f"[INFO] 加载 trace.json，共 {len(trace)} 个 step")

    # 记录已摧毁的无人机，避免重复处理
    destroyed = set()

    start_time = time.time()

    for step_data in trace:
        step = step_data["step"]
        step_time = step_data["time"]

        # 等待到对应时间点
        elapsed = time.time() - start_time
        wait = step_time - elapsed
        if wait > 0:
            time.sleep(wait)

        print(f"\n[STEP {step}] time={step_time:.1f}s")

        # 更新所有无人机的位置和 HP
        for drone in step_data.get("drones", []):
            drone_id = drone["id"]
            drone_name = get_drone_name(drone_id)
            if not drone_name:
                continue

            status = drone.get("status", "ACTIVE").upper()
            hp = drone.get("hp", 0.0)
            x = drone.get("x", 0.0)
            y = drone.get("y", 0.0)

            if status == "DESTROYED" and drone_id not in destroyed:
                # 标记为摧毁，HP 设为 0，移出地图
                try:
                    client.setHealthPoints(0.0, drone_name)
                    out_of_map_pose = airsim.Pose(
                        airsim.Vector3r(99999, 99999, 99999),
                        airsim.Quaternionr(0, 0, 0, 1)
                    )
                    client.simSetObjectPose(drone_name, out_of_map_pose)
                    print(f"[INFO] 无人机 {drone_id}({drone_name}) 已摧毁")
                except Exception as e:
                    print(f"[ERROR] 处理摧毁状态失败: {e}")
                destroyed.add(drone_id)

            elif status == "ACTIVE" and drone_id not in destroyed:
                # 更新位置和 HP
                try:
                    pose = trace_to_airsim_pose(x, y)
                    client.simSetObjectPose(drone_name, pose)
                    client.setHealthPoints(hp, drone_name)
                except Exception as e:
                    print(f"[ERROR] 更新无人机 {drone_id} 状态失败: {e}")

        # 处理本 step 的交战事件（每个 engagement 在独立线程中执行）
        for engagement in step_data.get("engagements", []):
            t = threading.Thread(
                target=handle_engagement,
                args=(client, engagement),
                daemon=True
            )
            t.start()

    print("\n[INFO] 回放完成")


if __name__ == "__main__":
    main()
```

---

## 五、关键技术点汇总

| 问题 | 解决方案 |
|------|---------|
| 无人机位置驱动 | `simSetObjectPose()` 每 step 更新 |
| HP 同步 | `setHealthPoints()` 每 step 同步 trace.json 中的 hp 值 |
| 导弹飞行 | Python 每 50ms 计算追踪方向，调用 `simSetObjectPose()` 移动 |
| 激光效果 | 生成 BP_Laser Actor，每帧跟随目标位置 |
| 命中判定 | Python 计算导弹与目标距离，小于 `MISSILE_HIT_RADIUS` 即命中 |
| DESTROYED 处理 | HP 设为 0，将无人机移到地图外 (99999, 99999, 99999) |
| 多武器并发 | 每个 engagement 在独立 `threading.Thread` 中执行，不阻塞主循环 |
| 坐标转换 | trace.json 的 x/y 直接使用，z 固定为 `DRONE_ALTITUDE`（负值） |

---

## 六、实施顺序

1. **UE4 中创建 4 个 Blueprint**
   - `BP_MissileLauncher`（放入场景，记录坐标）
   - `BP_LaserCannon`（放入场景，记录坐标）
   - `BP_Missile`（不放入场景）
   - `BP_Laser`（不放入场景）

2. **填写 Python 脚本配置区域**
   - `DRONE_MAP`：根据 trace.json 中的 id 和 settings.json 中的 vehicle_name 对应填写
   - `DEFENDERS`：填入 UE4 场景中记录的坐标
   - `MISSILE_BP` / `LASER_BP`：填入 Copy Reference 得到的路径

3. **准备 trace.json**，确保需要开火的 step 中包含 `engagements` 字段

4. **启动 Unreal Editor，点击 Play**

5. **运行 Python 脚本**：
   ```bash
   python defense_replay.py
   ```

6. **调整参数**（无需重新编译）：
   - `MISSILE_SPEED`：导弹速度
   - `MISSILE_DAMAGE`：导弹伤害
   - `LASER_DPS`：激光每秒伤害
   - `LASER_DURATION`：激光持续时间

---

## 七、注意事项

- `simSpawnObject()` 的 `is_blueprint=True` 参数必须设置，否则无法生成 Blueprint Actor
- Blueprint 资源路径区分大小写，必须与 Content Browser 中完全一致
- 导弹和激光的特效 Blueprint 不要放入场景，否则会有多余的静态实例
- 如果 trace.json 中的无人机 id 是动态的，需要在脚本启动时自动构建 `DRONE_MAP`
