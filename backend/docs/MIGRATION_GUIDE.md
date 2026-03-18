# 系统迁移配置指南

本指南说明如何将完整的 AirSim 防御仿真系统迁移到一台全新的 Windows 机器上。

---

## 目录

1. [系统概述](#1-系统概述)
2. [硬件与系统要求](#2-硬件与系统要求)
3. [第一步：安装基础软件](#第一步安装基础软件)
4. [第二步：复制项目文件](#第二步复制项目文件)
5. [第三步：编译 AirLib（C++ 核心库）](#第三步编译-airlibC-核心库)
6. [第四步：生成并编译 Unreal 项目](#第四步生成并编译-unreal-项目)
7. [第五步：配置 Python 环境](#第五步配置-python-环境)
8. [第六步：配置仿真参数](#第六步配置仿真参数)
9. [第七步：运行系统](#第七步运行系统)
10. [常见问题排查](#常见问题排查)

---

## 1. 系统概述

本系统由三个层次组成：

```
┌─────────────────────────────────────────────────────┐
│  Unreal Engine 4.27 (可视化 + 物理仿真)              │
│  ├── AirSim Plugin (C++ 核心，含 HP/Status/武器系统) │
│  └── Blocks 环境 (地图 + 防御组 Actor)               │
├─────────────────────────────────────────────────────┤
│  Python 后端（本仓库 backend/ 目录）                 │
│  ├── 多机轨迹回放：backend/run_trace.py              │
│  ├── 防御交战回放：backend/defense_replay.py         │
│  └── 通过 RPC (端口 41451) 与 UE 通信               │
└─────────────────────────────────────────────────────┘
```

---

## 2. 硬件与系统要求

| 项目 | 最低要求 | 推荐配置 |
|------|---------|---------|
| 操作系统 | Windows 10 64-bit | Windows 10/11 64-bit |
| CPU | 4 核 | 8 核以上 |
| 内存 | 16 GB | 32 GB |
| 显卡 | NVIDIA GTX 1060 / AMD RX 580 | NVIDIA RTX 2070 以上 |
| 显存 | 4 GB | 8 GB |
| 磁盘空间 | 100 GB（SSD 推荐） | 200 GB SSD |
| 网络 | 仅本机运行时不需要 | — |

---

## 第一步：安装基础软件

### 1.1 Visual Studio 2022

1. 下载 [Visual Studio 2022 Community](https://visualstudio.microsoft.com/vs/)（免费）
2. 安装时勾选以下工作负载：
   - **使用 C++ 的桌面开发**（Desktop development with C++）
3. 在"单个组件"中额外勾选：
   - **Windows 10 SDK (10.0.19041.0)**（版本必须匹配）
   - **MSVC v143 - VS 2022 C++ x64/x86 生成工具**
4. 完成安装后，确认开始菜单中存在：
   `x64 Native Tools Command Prompt for VS 2022`

### 1.2 Unreal Engine 4.27

1. 下载并安装 [Epic Games Launcher](https://www.epicgames.com/store/download)
2. 登录 Epic 账号（免费注册）
3. 在 Launcher 中进入 **Unreal Engine → Library**
4. 点击 **+** 添加引擎版本，选择 **4.27.x**（任意 4.27 子版本均可）
5. 等待下载完成（约 30-40 GB）

### 1.3 Python 3.x

1. 下载 [Python 3.9 或 3.10](https://www.python.org/downloads/)（推荐 3.9，兼容性最好）
2. 安装时勾选 **Add Python to PATH**
3. 验证安装：
   ```
   python --version
   pip --version
   ```

### 1.4 CMake（编译 AirLib 需要）

1. 下载 [CMake 3.14+](https://cmake.org/download/)
2. 安装时选择 **Add CMake to the system PATH for all users**
3. 验证：`cmake --version`

---

## 第二步：复制项目文件

将源机器上的整个 AirSim 目录完整复制到目标机器。

**推荐目标路径：** `F:\AirSim\`（与源机器保持一致，避免路径问题）

> 如果目标机器没有 F 盘，可以放在 `C:\AirSim\` 或 `D:\AirSim\`，
> 但需要在后续步骤中相应修改路径。

### 需要复制的内容

复制整个 `F:\AirSim\` 目录，包含：

```
AirSim/
├── AirLib/                    ← C++ 核心库（必须）
├── Unreal/
│   ├── Plugins/AirSim/        ← UE 插件源码（必须）
│   └── Environments/Blocks/   ← Blocks 项目（必须）
│       ├── backend/           ← 本仓库 Python 后端（建议放这里）
│       │   └── data/
│       │       └── trace.json ← 仿真数据（必须）
│       ├── Content/           ← UE 资产（必须）
│       ├── Config/            ← UE 配置（必须）
│       └── Source/            ← Blocks 项目源码（必须）
├── PythonClient/              ← Python 客户端库（必须）
│   └── airsim/
└── cmake/                     ← CMake 构建脚本（必须）
```

**可以不复制的目录**（体积大，可重新生成）：
- `Unreal/Environments/Blocks/Binaries/`
- `Unreal/Environments/Blocks/Intermediate/`
- `Unreal/Environments/Blocks/DerivedDataCache/`
- `Unreal/Environments/Blocks/Saved/`

---

## 第三步：编译 AirLib（C++ 核心库）

AirLib 是 AirSim 的纯 C++ 核心库，必须在目标机器上重新编译。

1. 打开 **x64 Native Tools Command Prompt for VS 2022**
   （在开始菜单搜索 "x64 Native Tools"）

2. 进入 AirSim 根目录：
   ```
   cd F:\AirSim
   ```

3. 运行编译脚本：
   ```
   build.cmd
   ```

4. 等待编译完成（首次约 10-20 分钟）。成功后会看到：
   ```
   ====Build Succeeded====
   ```

> **注意：** 必须使用 x64 Native Tools 命令提示符，普通 CMD 或 PowerShell 会失败。

---

## 第四步：生成并编译 Unreal 项目

### 4.1 同步插件文件

在 x64 Native Tools 命令提示符中：

```
cd F:\AirSim\Unreal\Environments\Blocks
update_from_git.bat
```

此脚本会将编译好的 AirLib 和插件文件同步到 Blocks 项目中。

### 4.2 生成 Visual Studio 解决方案

```
GenerateProjectFiles.bat
```

成功后会生成 `Blocks.sln`。

### 4.3 在 Visual Studio 中编译

1. 双击打开 `F:\AirSim\Unreal\Environments\Blocks\Blocks.sln`
2. 在 Visual Studio 中：
   - 将解决方案配置设为 `DebugGame_Editor`
   - 将平台设为 `Win64`
   - 右键点击 `Blocks` 项目 → **生成（Build）**
3. 等待编译完成（首次约 15-30 分钟）

### 4.4 验证 Unreal Editor 可以启动

编译成功后，按 **F5** 或点击 **本地 Windows 调试器** 启动 Unreal Editor。
编辑器打开后，点击工具栏的 **Play** 按钮，确认仿真可以正常启动。

---

## 第五步：配置 Python 环境

### 5.1 安装 Python 依赖

打开普通命令提示符（CMD）或 PowerShell：

```
pip install -r backend/requirements.txt
```

> 本项目后端依赖以 `backend/requirements.txt` 为准。

### 5.2 安装 AirSim Python 客户端

```
cd F:\AirSim\PythonClient
pip install -e .
```

或者直接设置环境变量（无需安装）：

```
set AIRSIM_PYTHON_PATH=F:\AirSim\PythonClient
```

> 推荐将此环境变量永久写入系统环境变量，避免每次手动设置。

### 5.3 验证 Python 客户端

```python
python -c "import airsim; print('airsim OK')"
```

---

## 第六步：配置仿真参数

### 6.1 AirSim settings.json

将本仓库提供的模板复制到 AirSim 默认配置目录：

- 源文件：`configs/airsim/settings.json`
- 目标路径：`C:\Users\<用户名>\Documents\AirSim\settings.json`

该文件中的 `Vehicles` 必须包含你要仿真的无人机名称（例如 `Drone1..Drone10`），并与 trace 中使用的无人机编号对应。

一个最小示例：

```json
{
  "SeeDocsAt": "https://github.com/Microsoft/AirSim/blob/main/docs/settings.md",
  "SettingsVersion": 1.2,
  "SimMode": "Multirotor",
  "ClockSpeed": 1,
  "Vehicles": {
    "Drone1": { "VehicleType": "SimpleFlight", "X": 0, "Y": 0, "Z": -2, "AllowAPIAlways": true, "DefaultVehicleState": "Armed" }
  }
}
```

> `Z` 为 AirSim NED（向下为正），所以“高度 2m”对应 `Z=-2`。

### 6.2 配置 trace.json

仿真数据文件默认位于本仓库：

- `backend/data/trace.json`

运行时可通过环境变量覆盖：

- `run_trace.py`：`TRACE_PATH`
- `defense_replay.py`：`TRACE_FILE`

文件格式说明：

本项目后端支持两种 trace 格式：

**A) 直接 steps 列表（传统格式）**

```json
[
  {
    "time": 0.0,
    "drones": [
      { "id": 1, "x": 0.0, "y": 0.0, "z": 10.0, "hp": 100.0, "status": "ACTIVE" }
    ],
    "engagements": []
  },
  {
    "time": 2.0,
    "drones": [...],
    "engagements": [
      {
        "defender_id": 1,
        "weapon": "LaserCannon",
        "target_drone_id": 2,
        "damage": 40.0,
        "duration": 1.5
      }
    ]
  }
]
```

**B) 生成式配置（推荐，便于控制规模/步数/开火频率）**

```json
{
  "generated": {
    "drones": 10,
    "steps": 40,
    "dt": 1.0,
    "advance_per_step": 5.0,
    "seed": 2026,
    "formations": [
      { "start_id": 1, "origin": [0.0, 0.0], "rows": 4, "x_step": 2.0, "y_step": 2.0, "z": 2.0 }
    ],
    "engagements": {
      "laser_damage": 15.0,
      "missile_damage": 100.0,
      "laser_duration": [0.8, 1.5],
      "force_every_n_steps": 10,
      "force_count": 1,
      "count_weights": [0.8, 0.18, 0.02]
    }
  }
}
```

字段说明：
- `time`：仿真时间（秒）
- `drones[].id`：无人机编号（默认使用 `1..N` 对应 `Drone1..DroneN`）
- `drones[].x/y/z`：位置（米，trace 中 `z` 按“向上为正”填写；脚本会自动转换为 AirSim NED 的 `-z`）
- `drones[].hp`：血量（0-100）
- `drones[].status`：`"ACTIVE"` 或 `"DESTROYED"`
- `engagements[].weapon`：`"LaserCannon"` 或 `"MissileLauncher"`
- `engagements[].damage`：伤害值
- `engagements[].duration`：激光持续时间（秒，仅 LaserCannon 需要）

### 6.3 配置 defense_replay.py

本项目的 `backend/defense_replay.py` 是入口包装器，不需要手改配置区。运行参数通过环境变量配置：

- `AIRSIM_PYTHON_PATH`：指向你编译/修改过的 `F:\AirSim\PythonClient`（避免误用 pip 版 airsim）
- `HOST_IP`：跨机器运行时指定 UE 所在机器 IP（本机可不设置）
- `TRACE_FILE`：trace 文件路径（默认 `backend/data/trace.json`）
- `TRACE_LOG`：是否输出详细日志（默认 `1`）
- 防御武器名称映射（优先级从高到低）：
  - `DEFENSE_GUNS_JSON`：多防御组映射（JSON 字符串）
  - `DEFENDER_ID` + `LASER_GUN_NAME` / `MISSILE_GUN_NAME`：单防御组映射
  - UE 端实现 `simGetDefenseGroups` 时自动发现
- 激光扣血策略：
  - `LASER_APPLY_BACKEND=0/1`：是否由后端额外结算激光伤害（默认 0，避免与 UE 重复扣血）
  - `LASER_SYNC_PADDING`：UE 同步血量后的等待 padding（秒，默认 0.1）

无人机名称默认映射为 `1..30 → Drone1..Drone30`，如需自定义可设置 `DRONE1_NAME`、`DRONE2_NAME` 等覆盖。

---

## 第七步：运行系统

### 7.1 启动 Unreal Editor

1. 打开 `F:\AirSim\Unreal\Environments\Blocks\Blocks.sln`
2. 按 F5 启动 Unreal Editor
3. 在编辑器中点击 **Play** 按钮
4. 等待仿真初始化完成（屏幕左上角出现 `=== Engagements (0) ===` 表示就绪）

### 7.2 运行 Python 后端

打开新的命令提示符窗口，进入 Blocks 目录：

```
cd F:\AirSim\Unreal\Environments\Blocks
set AIRSIM_PYTHON_PATH=F:\AirSim\PythonClient
python backend/defense_replay.py
```

### 7.3 观察仿真

- **UE 视口左上角**：显示交战指令日志（格式：`#001  Def:1  Laser  Drone2  dmg:40  dur:1.5s`）
- **无人机 Widget**：每架无人机头顶显示 HP 条和状态
- **Python 控制台**：输出每步的执行日志

---

## 常见问题排查

### Q: build.cmd 失败，提示找不到 cmake 或 cl.exe

**原因：** 未使用 x64 Native Tools Command Prompt for VS 2022。

**解决：** 关闭当前窗口，从开始菜单搜索并打开 "x64 Native Tools Command Prompt for VS 2022"，重新运行 `build.cmd`。

---

### Q: GenerateProjectFiles.bat 失败，提示找不到 UE4

**原因：** Unreal Engine 4.27 未安装，或安装路径未注册到注册表。

**解决：**
1. 确认 Epic Games Launcher 中 UE 4.27 已安装完成
2. 在 Epic Launcher 中点击 UE 4.27 旁边的 **...** → **Verify**（验证文件完整性）
3. 重新运行 `GenerateProjectFiles.bat`

---

### Q: Visual Studio 编译失败，提示 Windows SDK 版本不匹配

**解决：** 在 Visual Studio Installer 中安装 **Windows 10 SDK 10.0.19041.0**。

---

### Q: Python 连接失败，提示 `Connection refused` 或 `timeout`

**原因：** UE 仿真未启动，或 RPC 服务器未就绪。

**解决：**
1. 确认 UE Editor 中已点击 **Play**
2. 等待约 5 秒让 RPC 服务器初始化
3. 确认防火墙未阻止端口 **41451**

---

### Q: 无人机不出现在场景中

**原因：** `settings.json` 中的无人机名称/数量与后端使用的不一致，或 `settings.json` 路径不正确。

**解决：**
1. 确认 `settings.json` 位于 `C:\Users\<用户名>\Documents\AirSim\settings.json`
2. 确认 `Vehicles` 中存在 `Drone1..DroneN`（N 为 trace 中无人机数量），并与后端映射一致：
   - 默认：`1..30 → Drone1..Drone30`
   - 如有自定义：设置 `DRONE1_NAME`、`DRONE2_NAME` ... 覆盖映射，并确保 `Vehicles` 里也使用相同名称
3. 确认 trace 中无人机 `id` 与映射一致（推荐使用 `1..N`）

---

### Q: 修改了 C++ 代码后，UE 没有反映变化

**解决：** 对任意含 Unreal 头文件的 `.cpp` 文件做一个空白行修改，强制 Unreal Build System 重新识别变更，然后重新编译。

---

### Q: 路径不是 F:\AirSim，如何修改

如果 AirSim / 项目放在其他路径（如 `D:\AirSim`），一般不需要改代码，优先通过环境变量配置：

1. 系统环境变量 `AIRSIM_PYTHON_PATH`：指向 `...\AirSim\PythonClient`
2. trace 路径：
   - 运行 `backend/defense_replay.py`：设置 `TRACE_FILE`（可用绝对路径）
   - 运行 `backend/run_trace.py`：设置 `TRACE_PATH`（可用绝对路径）

其余路径由脚本自动推导，无需手动修改。

---

## 附录：文件清单

迁移后确认以下关键文件存在：

```
F:\AirSim\
├── build.cmd                                          ✓ 编译脚本
├── AirLib\include\vehicles\multirotor\api\
│   ├── MultirotorApiBase.hpp                          ✓ HP/Status/武器 API
│   ├── MultirotorCommon.hpp                           ✓ DroneStatusValue 常量
│   └── MultirotorRpcLibAdaptors.hpp                   ✓ msgpack 序列化
├── AirLib\src\vehicles\multirotor\api\
│   ├── MultirotorApiBase.cpp                          ✓ reset 逻辑
│   └── MultirotorRpcLibServer.cpp                     ✓ RPC 注册
├── Unreal\Plugins\AirSim\Source\
│   ├── WorldSimApi.h                                  ✓ 交战日志接口
│   ├── WorldSimApi.cpp                                ✓ 武器逻辑 + 日志实现
│   ├── SimHUD\SimHUD.cpp                              ✓ 屏幕日志显示
│   ├── DefenseGroup\                                  ✓ 防御组 Actor
│   └── Vehicles\Multirotor\
│       ├── MultirotorPawnSimApi.h                     ✓ 爆炸/隐藏状态追踪
│       ├── MultirotorPawnSimApi.cpp                   ✓ 爆炸粒子 + Pawn 隐藏
│       ├── FlyingPawn.h                               ✓ Widget 接口
│       └── FlyingPawn.cpp                             ✓ HP Widget 更新
├── PythonClient\airsim\client.py                      ✓ Python RPC 客户端
└── Unreal\Environments\Blocks\
    ├── backend\
    │   ├── defense_replay.py                          ✓ 防御交战回放入口
    │   ├── run_trace.py                               ✓ 多机轨迹回放入口
    │   └── data\trace.json                            ✓ 仿真数据
    ├── Config\DefaultEngine.ini                       ✓ UE 配置
    └── Content\                                       ✓ UE 资产
```
