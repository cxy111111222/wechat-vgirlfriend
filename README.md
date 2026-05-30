# AI 场景 3D

自然语言描述户外场景 → **Scene DSL** → **Blender 4.2** 无头建模 → 浏览器 **GLB 预览** → 下载 `.blend` / `.glb`。

---

## 快速启动（完整流程）

### 1. 启动后端 API

```powershell
cd c:\Users\1\Desktop\3d
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

### 2. 启动前端开发服务器

```powershell
cd c:\Users\1\Desktop\3d\web
npm install
npm run dev
```

### 3. 启动 OpenClaw Gateway（微信同步）

```powershell
# 设置 Node.js 环境变量
$env:Path = "C:\Program Files\nodejs;$env:APPDATA\npm;" + $env:Path

# 检查 Node.js 版本
node --version

# 启动 OpenClaw Gateway
openclaw gateway run --force
```

### 4. 访问应用

- 主页面：http://localhost:5173
- Avatar Studio：http://localhost:5173/studio
- 健康检查：http://localhost:8000/health

| 文档 | 用途 |
|------|------|
| [docs/AVATAR.md](docs/AVATAR.md) | **Avatar Studio SSOT** — 3D 头像、聊天、OpenClaw、语音 |
| [docs/AVATAR_HEAD.md](docs/AVATAR_HEAD.md) | 头模型 / EMOCA 流水线（Agent-A） |
| [docs/AVATAR_VOICE.md](docs/AVATAR_VOICE.md) | GPT-SoVITS 语音克隆（Agent-B） |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 模块职责、数据流、DSL 一览 |
| [docs/NEXT_STEPS.md](docs/NEXT_STEPS.md) | 待办与里程碑 |
| [docs/AI_FLOWER_SCENE_3D.md](docs/AI_FLOWER_SCENE_3D.md) | 产品愿景与部署设计（历史 SSOT） |

---

## 功能

- **新建场景**：公园、森林、海滩、城市、庭院、花卉等
- **增量 enrich**：在上一版 `scene.blend` 上追加/删除物体或改环境
- **本地预览**：`.work/` + API `/files/...`
- **LLM / stub**：有 Key 走 DeepSeek 等；无 Key 用 `scene_planner` 规则生成
- **开发模式**：`RUN_WORKER_SYNC=true` 时无需 Redis
- **资产库**：启动时自动从 [Poly Haven](https://polyhaven.com)（CC0）同步 glTF 模型；有库时优先 `place_asset`，否则回退程序化 `spawn_prop`

---

## 资产库（Poly Haven 自动同步）

首次启动 API 或执行 `python scripts/sync_assets.py --force` 会下载户外相关模型到 `assets/library/`（默认最多 35 个，可在 `.env` 调整）。

| 变量 | 说明 | 默认 |
|------|------|------|
| `ASSET_AUTO_SYNC` | 启动时后台同步 | `true` |
| `ASSET_SYNC_INTERVAL_HOURS` | 再次同步间隔（小时） | `168` |
| `ASSET_SYNC_MAX_COUNT` | 单次最多下载数量 | `35` |
| `ASSET_MAX_POLYCOUNT` | 跳过高面数模型 | `120000` |
| `ASSET_MAX_PACKAGE_MB` | 跳过过大包 | `12` |

- 状态：`GET /health` → `asset_count`；`GET /api/v1/assets/status`
- 手动同步：`POST /api/v1/assets/sync` 或 `python scripts/sync_assets.py --force`

---

## 快速开始

```powershell
cd c:\Users\1\Desktop\3d
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
copy .env.example .env
# 编辑 .env：BLENDER_BIN、可选 LLM_API_KEY

# 首次：生成空场景
& "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe" -b -P scripts/blender_create_empty_scene.py

# 终端 A
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000

# 终端 B
cd web
npm install
npm run dev
```

打开 http://localhost:5173 → 生成场景 → 可 enrich 丰富。

健康检查：http://localhost:8000/health

---

## 目录结构

```
api/                 FastAPI、会话、任务、/files
orchestrator/        LLM、DSL 规范化、校验、场景规划
  enums.py           白名单枚举
  mapping.py         关键词 → 枚举
  scene_planner.py   无 LLM 时的 stub DSL
  summary_context.py enrich 场景摘要
worker/              Blender 子进程与 DSL 执行
  blender_scene.py   bpy 场景构建（程序化几何）
  tasks.py           版本化输出、job.log
schema/              scene_dsl.v1.json
web/                 Vue3 + Three.js
assets/              empty_scene.blend
scripts/             初始化脚本
.work/               运行时产物（gitignore）
docs/                架构与路线图
```

---

## 环境变量（常用）

| 变量 | 说明 |
|------|------|
| `BLENDER_BIN` | Blender 可执行文件（可自动检测） |
| `RUN_WORKER_SYNC` | `true` = API 内同步跑 Blender |
| `LLM_API_KEY` | 空则 stub |
| `WORK_ROOT` | 默认 `./.work` |

完整列表见 [.env.example](.env.example)。

---

## API 摘要

| 方法 | 路径 |
|------|------|
| `POST` | `/api/v1/sessions` |
| `POST` | `/api/v1/sessions/{id}/generate` |
| `POST` | `/api/v1/sessions/{id}/enrich` |
| `GET` | `/api/v1/sessions/{id}` |
| `GET` | `/api/v1/jobs/{job_id}` |
| `GET` | `/files/sessions/{id}/v{n}/preview.glb` |

---

## Scene DSL（简表）

| 操作 | 说明 |
|------|------|
| `add_environment` | 新建地面与天空 |
| `update_environment` | enrich 时改环境 preset |
| `add_curve` | 小路样条 |
| `spawn_flower` | 5 种花卉 |
| `spawn_prop` | 树、石、凳、灯、亭、池、建筑块、路标等 |
| `remove` | 按 id 或 filter 删除 |
| `add_animation` | 风摆 |
| `set_camera` | 预览相机 |

枚举见 `orchestrator/enums.py`；细节见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

---

## 产物

```
.work/sessions/{session_id}/v{n}/
  preview.glb    # Web 预览
  scene.glb      # 下载
  scene.blend    # Blender 源文件
  scene.json     # 库存摘要（enrich 用）
  thumb.png      # 缩略图
  job.log        # Blender 日志
```

---

## 测试与检查

```powershell
python -m pytest tests/ -q
make lint          # 需安装 ruff
```

---

## Avatar Studio（3D 头像 + 聊天）

**产品文档（SSOT）：** [AVATAR.md](AVATAR.md)（v3.1）

本地 Web 应用：上传正面照生成 3D 头、网页/微信聊天共用 OpenClaw Agent 人设、SQLite 存历史、WebSocket 驱动表演。

```powershell
# 一键启动（Windows）
.\scripts\start-studio.ps1

# OpenClaw 微信同步（首次）
.\scripts\install-openclaw-studio-sync.ps1

# 或手动（开发推荐 venv + --reload）
.\.venv\Scripts\uvicorn.exe api.main:app --reload --host 127.0.0.1 --port 8000
cd web && npm run dev
# → http://localhost:5173/studio
```

| 功能 | 路径 |
|------|------|
| Studio 界面 | `/studio` |
| 主会话 | `GET /api/v1/conversations/primary` |
| 网页聊天 | `POST /api/v1/conversations/{id}/messages` → OpenClaw |
| 上传照片 | `POST .../avatar-from-photo` |
| 微信 Hook | `POST /hooks/openclaw/ingest` |
| 实时事件 | `WS /ws/studio` |

验证：`python scripts/test_studio_flow.py` · 详见 AVATAR.md §10、§13

---

## 常见问题

**Blender 找不到** — 在 `.env` 设置 `BLENDER_BIN`，并运行 `scripts/blender_create_empty_scene.py`。

**生成失败** — 查 API 终端、`/api/v1/jobs/{id}` 的 `error`，或 `.work/.../job.log`。

**enrich 报错** — 需先有 v1；且存在 `v{n-1}/scene.blend`。

**无 LLM** — 不填 `LLM_API_KEY` 仍可用 stub 生成占位场景。

---

## 许可证

内部项目；勿将 `.env` 提交至公开仓库。
