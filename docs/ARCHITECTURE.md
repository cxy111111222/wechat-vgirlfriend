# 架构说明

> 日常开发以 [README.md](../README.md) 为准；本文描述模块职责与数据流。  
> 产品愿景见 [AI_FLOWER_SCENE_3D.md](./AI_FLOWER_SCENE_3D.md)（历史 SSOT，部分章节尚未与实现完全同步）。

## 数据流

```mermaid
flowchart LR
  UI[web Vue3] --> API[FastAPI api/]
  API --> ORCH[orchestrator/]
  ORCH --> DSL[Scene DSL JSON]
  API --> Q[job_queue]
  Q --> W[worker/tasks]
  W --> BL[Blender headless]
  BL --> OUT[".work/sessions/{id}/v{n}/"]
  OUT --> FILES["GET /files/..."]
  FILES --> UI
```

1. 用户输入 prompt → `build_scene_dsl()`（LLM 或 `scene_planner` stub）
2. DSL 经 `normalize` + `validator` → 入队 `run_blender_job`
3. Blender 执行 `worker/blender_scene.py` → 写出 `preview.glb`、`scene.blend`、`scene.json`
4. 前端轮询 job → 加载 `/files/.../preview.glb`

## 目录与职责

| 路径 | 职责 |
|------|------|
| `api/` | HTTP：会话、生成、enrich、任务、静态 `/files` |
| `orchestrator/` | LLM、DSL 规范化、校验、无 Key 时的场景规划 |
| `orchestrator/enums.py` | 白名单枚举（物种、物体、环境 preset） |
| `orchestrator/mapping.py` | 从中文/英文关键词推断枚举 |
| `orchestrator/summary_context.py` | enrich 时格式化 `scene.json` 给 LLM |
| `worker/tasks.py` | 子进程调用 Blender、版本目录、会话回写 |
| `worker/blender_scene.py` | DSL → bpy 场景（程序化几何） |
| `worker/run_scene_dsl.py` | Blender `-P` 入口 |
| `schema/scene_dsl.v1.json` | DSL JSON Schema |
| `web/` | Vue3 + Three.js 预览 |
| `assets/` | `empty_scene.blend`；`library/` Poly Haven 同步缓存 |
| `api/services/asset_sync.py` | Poly Haven API 自动同步 |
| `orchestrator/asset_catalog.py` | manifest 检索、`pick_assets` |
| `blender_addons/flower_gen/` | GN 模板预留（执行逻辑在 worker） |
| `.work/` | 运行时产物（gitignore） |

## Scene DSL 操作一览

| op | create | enrich | 说明 |
|----|--------|--------|------|
| `add_environment` | ✓ | 跳过 | 新建地面与天空 |
| `update_environment` | — | ✓ | 仅改地面/天空 preset |
| `add_curve` | ✓ | 跳过 | 小路样条 |
| `spawn_flower` | ✓ | ✓ | 5 种花卉 |
| `spawn_prop` | ✓ | ✓ | 树、石、凳、灯、亭、池、建筑块等 |
| `remove` | — | ✓ | 按 `id` 或 `filter.kind/species` |
| `add_animation` | ✓ | ✓ | 风摆关键帧 |
| `set_camera` | ✓ | 跳过 | 预览相机 |
| `add_particles` | 预留 | 预留 | 未 bake |
| `place_asset` | ✓ | ✓ | 从 `assets/library/` 导入 Poly Haven glTF |

枚举定义：`orchestrator/enums.py`。  
执行实现：`worker/blender_scene.py`。

## enrich 约定

- 必须存在上一版 `v{n-1}/scene.blend`
- Blender 打开该 blend，只执行增量 operations
- `scene.json` 含 `inventory`、`environment`，合并后作为 LLM 上下文
- 默认跳过重复的 `add_environment` / `add_curve` / `set_camera`

## 运行模式

| 模式 | 配置 | 说明 |
|------|------|------|
| 同步 | `RUN_WORKER_SYNC=true` | API 进程内跑 Blender，无需 Redis |
| 队列 | `RUN_WORKER_SYNC=false` + Redis | `python -m worker.consumer` |

## 测试

```bash
python -m pytest tests/ -q
```
