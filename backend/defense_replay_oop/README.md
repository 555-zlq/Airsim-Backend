# defense_replay_oop

## 运行

推荐继续使用兼容入口：

```bash
python backend/defense_replay.py
```

也可以直接运行模块入口：

```bash
python -m backend.defense_replay_oop.cli
```

环境变量仍沿用旧版（如 `AIRSIM_PYTHON_PATH`、`HOST_IP`、`TRACE_FILE`、`DEFENDER_ID/LASER_GUN_NAME/MISSILE_GUN_NAME` 等）。

## 测试

安装依赖：

```bash
pip install -r backend/requirements.txt
```

运行 pytest：

```bash
python -m pytest backend/tests -q
```
