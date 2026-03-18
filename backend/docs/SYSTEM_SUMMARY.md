# 从 0 开始搭建：AirSim 多机轨迹回放 + 防御交战回放系统（功能点-步骤图）

本文档按“功能点 → 步骤”给出从 0 搭建该系统的完整流程，覆盖环境配置、UE 侧准备、Python 侧搭建、连通验证、轨迹回放、HP 同步（可选）、防御开火回放、日志与排障。

## 0. 总体步骤图（建议按此顺序执行）

```mermaid
flowchart TD
  A[功能点0 环境准备] --> B[功能点1 UE/AirSim 侧启动]
  B --> C[功能点2 Python 环境与依赖]
  C --> D[功能点3 确保加载正确 airsim 包]
  D --> E[功能点4 UE↔Python 连通验证]
  E --> F[功能点5 准备 trace.json 数据]
  F --> G[功能点6 轨迹回放 run_trace.py]
  G --> H[功能点7 HP/ID 同步（可选）]
  H --> I[功能点8 防御回放 defense_replay.py]
  I --> J[功能点9 日志与排障]
```

## 功能点0：环境准备（从 0 安装/准备）

目标：让 UE(AirSim) 端能启动 RPC 服务，并为 Python 端准备可运行环境。

步骤：

1) 准备 UE 场景工程（可用 Blocks 或你的自建场景），并确保启用 AirSim 插件。
2) 若你需要自定义 RPC（例如 HP/ID、weapon discovery），准备 AirSim 源码工程与可编译环境；若只使用现成能力，可跳过源码构建步骤。
3) 准备 Python 解释器（建议使用虚拟环境/conda 环境，避免污染全局环境）。

本仓库 Python 依赖清单见：[requirements.txt](file:///c:/Users/21810/Documents/trae_projects/arisim/backend/requirements.txt)

## 功能点1：UE/AirSim 侧启动（多机 + 场景 + 防御单位）

目标：在 UE 中启动 AirSim RPC，且 Drone1~Drone6 与防御单位可被 Python 控制。

步骤：

1) 配置多机：使用仓库里的 [settings.json](file:///c:/Users/21810/Documents/trae_projects/arisim/configs/airsim/settings.json) 作为 AirSim 配置。
2) 将该 settings.json 放到 AirSim 实际读取的位置。
   - 常见位置：`%USERPROFILE%/Documents/AirSim/settings.json`
   - 如果你有自定义加载方式，确保最终 UE/AirSim 启动时使用的是该文件内容（Vehicles 中包含 Drone1~Drone6，且 `AllowAPIAlways=true`）。
3) 启动 UE 场景并运行（Play/Standalone 均可），等待场景加载完毕。
4) （仅防御回放需要）在场景中放置防御集团与武器 Actor（激光/导弹），并记录武器 Actor 名称（UE World Outliner 可查看）。

验收：

- UE 中出现 Drone1~Drone6（位置由 settings.json 的 X/Y/Z 定义；AirSim NED 约定中 Z 为负表示向上）。
- UE 运行后 AirSim RPC 服务可被连接。

## 功能点2：Python 环境与依赖（后端从 0 搭建）

目标：让本仓库 Python 脚本可运行，并具备 msgpackrpc 通信能力。

步骤：

1) 进入仓库根目录：`c:\Users\21810\Documents\trae_projects\arisim`
2) 安装依赖（使用你的 venv/conda 环境执行 pip）：

```bash
pip install -r backend/requirements.txt
```

验收：

- `python -c "import msgpackrpc"` 不报错。
- `python -c "import numpy"` 不报错。

## 功能点3：确保 Python 加载的是“正确的 airsim 包”

目标：避免出现“脚本 import 的是 pip 原版 airsim，而不是你修改过的 PythonClient”。

背景：

- [run_trace.py](file:///c:/Users/21810/Documents/trae_projects/arisim/backend/run_trace.py) 会在 import 失败时读取 `AIRSIM_PYTHON_PATH` 并追加到 sys.path。
- [defense_replay.py](file:///c:/Users/21810/Documents/trae_projects/arisim/backend/defense_replay.py) 会优先把 `AIRSIM_PYTHON_PATH`（默认 `F:/AirSim/PythonClient`）插入 sys.path（更强制）。

步骤（两种任选其一）：

1) 方式A（推荐）：设置环境变量指向你修改过的 AirSim PythonClient：

PowerShell 示例：

```powershell
$env:AIRSIM_PYTHON_PATH="F:\AirSim\PythonClient"
```

2) 方式B：直接卸载 pip 版 airsim（如果你安装过）以消除歧义。

验收：

- 运行 `python -c "import airsim,inspect; print(airsim.__file__)"`，输出路径应指向你的 PythonClient 目录而非 site-packages。

## 功能点4：UE↔Python 连通验证（从 0 到可连通）

目标：确认 Python 能连接到 UE 的 AirSim RPC。

步骤：

1) 确保 UE 场景已启动并处于运行状态。
2) 如果 UE 与 Python 在同一台机器同一网络命名空间：不需要设置 `HOST_IP`。
3) 如果跨机器 / WSL2 等：设置 `HOST_IP` 为 UE 所在机器 IP。

PowerShell 示例：

```powershell
$env:HOST_IP="127.0.0.1"
```

4) 运行连通测试脚本：[connect_airsim.py](file:///c:/Users/21810/Documents/trae_projects/arisim/backend/tests/connect_airsim.py)

```bash
python backend/tests/connect_airsim.py
```

验收：

- 终端输出 `connected`。
- 若失败，输出 `connect_fail ...`，先回到“功能点1/功能点3”检查 UE 是否在跑、airsim 包是否正确。

## 功能点5：准备 trace.json（把数据准备到可回放）

目标：让回放脚本有统一格式的数据输入，并避免坐标系错误导致高度异常。

文件位置：

- 默认读取：`backend/data/trace.json`（见 [trace.json](file:///c:/Users/21810/Documents/trae_projects/arisim/backend/data/trace.json)）
- 可通过环境变量覆盖：
  - run_trace.py：`TRACE_PATH`
  - defense_replay.py：目前默认固定为 `backend/data/trace.json`

字段要求（最小闭环）：

- `time`：相对起点秒数（用于节奏控制）
- `drones[]`：包含 `id/x/y`，建议包含 `z` 与 `hp`，可包含 `status`
- （防御回放）`engagements[]`：包含 `defender_id/weapon/target_drone_id/damage`，激光需要 `duration`

坐标约定（非常关键）：

- AirSim 使用 NED：Z 轴向下为正。
- 回放脚本会把 trace.json 的 `z` 做转换：`(x,y,z) -> (x,y,-z)`。
- 因此你的 trace.json 中 `z` 应按“向上为正”的直观写法填写（例如高度 2m 写 `z=2`），脚本会自动变为 AirSim NED 的 `z=-2`。

## 功能点6：实现多机轨迹回放（run_trace.py）

目标：从 0 跑通“多机按时间戳回放轨迹 + 稳定初始化 + 速度控制移动”。

入口脚本：

- [run_trace.py](file:///c:/Users/21810/Documents/trae_projects/arisim/backend/run_trace.py)

步骤：

1) 确保已完成“功能点1~5”。
2) （可选）设置 trace 路径：

```powershell
$env:TRACE_PATH="backend/data/trace.json"
```

3) （可选）设置连接重试参数与日志开关：

```powershell
$env:AIRSIM_RETRY_WAIT="1"
$env:TRACE_LOG="1"
```

4) 运行：

```bash
python backend/run_trace.py
```

脚本做了什么（对应“功能点→步骤”的实现闭环）：

1) 建立连接（失败则按 `AIRSIM_RETRY_WAIT` 重试）
2) step=0：把所有无人机同步放到初始编队位姿（`simSetVehiclePose`）以避免漂移
3) step>=1：计算速度并调用 `moveToPositionAsync(...).join()`，确保节奏严格跟随 `time`

验收：

- UE 中 Drone1~DroneN 按 trace.json 轨迹移动。
- 终端出现 `step_begin/move_cmd/step_end` 等日志（TRACE_LOG=1 时）。

## 功能点7：实现 HP/ID 同步（可选增强）

目标：让 Python 回放时能同步无人机血量（HP）与 ID（用于 UE HUD 或其他逻辑）。

说明：

- [run_trace.py](file:///c:/Users/21810/Documents/trae_projects/arisim/backend/run_trace.py) 内部对 HP/ID 的 RPC 调用做了“多版本兼容尝试”（例如优先调用 `setHealthPoints(vname)`，失败则尝试无 vehicle_name 版本，或退化到 direct call）。
- UE 端必须实现并注册对应 RPC，Python 才能真正生效。

步骤（UE 端扩展能力需要你已集成）：

1) 按你的 AirSim 源码工程编译并更新插件到 UE 工程。
2) 启动 UE 场景。
3) 运行 run_trace.py，观察终端是否出现 `hp_set_ok / id_set_ok / name_set_ok` 等日志。

参考材料：

- 本仓库已存在 HP 系统的实现说明文档，可用于对照 UE 侧改动与编译流程：[HP_SYSTEM_IMPLEMENTATION_COMPLETE.md](file:///c:/Users/21810/Documents/trae_projects/arisim/backend/docs/HP_SYSTEM_IMPLEMENTATION_COMPLETE.md)

验收：

- UE 端血量显示/状态随 trace.json 的 `hp` 变化。

## 功能点8：实现防御交战回放（defense_replay.py）

目标：从 0 跑通“多机轨迹回放 + 防御单位开火 + 伤害结算 + 导弹追踪”。

入口脚本：

- [defense_replay.py](file:///c:/Users/21810/Documents/trae_projects/arisim/backend/defense_replay.py)

步骤：

1) 先跑通“功能点6”（轨迹回放），确保移动链路稳定。
2) 配置防御武器名称（两种方式）：
   - 方式A（自动发现）：UE 端实现并注册 `simGetDefenseGroups`，脚本会自动拉取武器名称映射。
   - 方式B（手工配置，适配 UE 端缺失 simGetDefenseGroups 的情况）：设置环境变量：

```powershell
$env:DEFENDER_ID="0"
$env:LASER_GUN_NAME="BP_LaserCannonWeapon_2"
$env:MISSILE_GUN_NAME="BP_MissileLauncherWeapon_1"
```

3) （建议开启日志）：

```powershell
$env:TRACE_LOG="1"
```

4) 运行：

```bash
python backend/defense_replay.py
```

脚本做了什么（对应“功能点→步骤”的实现闭环）：

1) 建立连接（失败则重试）
2) step=0：同步设置初始位姿并直接跳过移动 step（避免从默认出生点慢慢移动到起点）
3) step>=1：并行下发 `moveToPositionAsync` 并统一 join
4) 对 `engagements[]`：
   - 激光：触发 `simFireLaser`，等待 duration 后调用 `takeDamage`
   - 导弹：触发 `simFireMissile` 获取导弹对象名；Python 侧按固定步长追踪目标并判定命中，命中后伤害结算并销毁导弹对象
5) 为避免 msgpackrpc IOLoop 冲突：交战线程默认使用独立 client（并保留 RPC 串行锁）

验收：

- UE 中出现激光/导弹效果（取决于 UE 端 Blueprint/武器实现）。
- 终端出现 `laser_fire/laser_damage` 或 `missile_spawn/missile_hit` 等日志。

## 功能点9：日志与排障（按现象→定位→修复）

目标：当“移动不对/高度异常/开火失败/连不上”时，用最短路径定位原因。

### 9.1 连不上 UE（connect_fail）

步骤：

1) 确认 UE 场景处于运行状态（AirSim RPC 已启动）。
2) 跨机器/WSL2：设置 `HOST_IP` 指向 UE 所在机器 IP。
3) 运行 `python backend/tests/connect_airsim.py` 复测。

### 9.2 高度异常/上下波动/不按 trace 走

步骤：

1) 检查 trace.json 的 `z` 是否按“向上为正”填写。
2) 检查脚本是否走的是 `moveToPositionAsync`（而不是每帧 teleport）。
3) 检查 step=0 是否做了同步初始化（run_trace/defense_replay 都包含该逻辑）。

### 9.3 开火失败：IOLoop is already running

步骤：

1) 确认使用的是最新的 defense_replay.py（交战线程默认独立 client）。
2) 保持 `THREAD_CLIENT_PER_ENGAGEMENT=True`（脚本默认值）。
3) 若仍出现并发问题，先临时降低并发强度（减少 engagements 数量）用于验证链路，再逐步增大压力定位。

### 9.4 开火失败：server could not find function simGetDefenseGroups

结论：

- UE 端未注册该 RPC，无法自动发现武器 Actor。

修复：

- 使用环境变量手工指定 `DEFENDER_ID/LASER_GUN_NAME/MISSILE_GUN_NAME` 运行（见“功能点8”）。
