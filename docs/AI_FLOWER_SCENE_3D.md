# AI 场景 3D 生成系统 — 产品与架构文档（历史 SSOT）

> **实现状态与启动方式请以 [README.md](../README.md) 与 [ARCHITECTURE.md](./ARCHITECTURE.md) 为准。**  
> 本文保留完整产品愿景、成本与部署设计；部分章节描述的是规划能力，未必已全部落地。  
> 版本：v1.0 · 更新：2026-05-22

> 目标：用户输入场景描述 → 自动生成或迭代丰富 3D 场景 → **Web 实时预览** → 导出 GLB / Blender 源文件

---

## 1. 项目概述

### 1.1 背景

需要一套可产品化的 **AI + Blender** 流水线：以自然语言（可选参考图）描述花卉与场景，系统生成或增量编辑三维场景，并在浏览器中预览，最终导出可在游戏引擎、短视频、AR 中使用的可动画模型。

### 1.2 设计原则（国内 · 低成本 · 效果好）

| 原则 | 做法 |
|------|------|
| **国内可部署** | 大模型、对象存储、容器镜像、CDN 均选用国内云或自建；数据不出境 |
| **低成本** | AI 只做「理解与编排」；几何体由 **程序化 + 资产库** 生成，避免每条请求都调用昂贵图生 3D API |
| **效果好** | 花卉主体用 Geometry Nodes 参数化模板保证形态；风格与布局由 LLM + 规则引擎控制；预览用 GLB + Three.js |
| **可预览** | 每轮生成必出 `preview.glb` + 缩略图 +（可选）10s 预览视频 |
| **可迭代** | 场景版本化（`scene.json` + `session_vN.blend`），支持「在原有场景上不断丰富」 |
| **可落地** | LLM 不直接写 bpy 脚本，只输出受 Schema 约束的 **Scene DSL**，由固定 Blender 脚本执行 |

### 1.3 非目标（v1 不做）

- 照片级单株植物学名级解剖建模（如标本级花瓣数量）
- 实时多人协同编辑 Blender 视口
- 移动端原生 App（v1 仅 Web 预览，响应式适配）

### 1.4 成功标准（验收）

1. 用户输入「樱花小路，春风花瓣」→ 90s 内返回可旋转预览的 GLB  
2. 在同一 session 追加「路边再加薰衣草」→ 保留原对象，仅增量添加  
3. 导出 GLB 含至少一种动画（风摆或花瓣粒子烘焙）  
4. 单次生成 LLM + 算力成本 **< 0.5 元**（见 §8）  
5. 主路径不依赖境外 API

---

## 2. 系统架构

### 2.1 逻辑架构图

```
┌─────────────────────────────────────────────────────────────────┐
│                         前端 (Web)                               │
│  文本/图片输入 │ 会话历史 │ Three.js 预览 │ 下载 GLB/Blend       │
└────────────────────────────┬────────────────────────────────────┘
                             │ HTTPS
┌────────────────────────────▼────────────────────────────────────┐
│                    scene-api (FastAPI)                           │
│  POST /sessions  POST /generate  POST /enrich  GET /preview     │
└────────────────────────────┬────────────────────────────────────┘
                             │
        ┌────────────────────┼────────────────────┐
        ▼                    ▼                    ▼
┌───────────────┐   ┌────────────────┐   ┌───────────────────┐
│ scene-        │   │ asset-service  │   │ preview-service   │
│ orchestrator  │   │ 资产检索/上传   │   │ 缩略图/短视频      │
│ LLM→DSL 校验  │   │ pgvector       │   │ EEVEE 低清渲染      │
└───────┬───────┘   └────────────────┘   └───────────────────┘
        │ enqueue
        ▼
┌───────────────────────────────────────────────────────────────┐
│ Redis 任务队列 + blender-worker (无头 Blender 4.2 LTS)         │
│ 输入: base.blend + scene_dsl.json → 输出: blend/glb/png/mp4    │
└────────────────────────────┬──────────────────────────────────┘
                             ▼
┌───────────────────────────────────────────────────────────────┐
│ MinIO / 阿里云 OSS（与现有 FILE_SERVICE 对齐）                  │
│ sessions/{id}/v{n}/scene.blend | preview.glb | thumb.png      │
└───────────────────────────────────────────────────────────────┘
```

### 2.2 与现有工厂设计服务的关系

本系统为 **独立子项目**，可复用你们已有的：

- Python 任务模式（入参 JSON → 异步 Worker → 返回 `*_url`）
- MinIO / `FILE_SERVICE_HOST` 文件上传链路
- K8s Job + Harbor 镜像发布习惯

后续可选：将厂区 BIM 轮廓作为 `layout.footprint` 约束摆放区域（Phase 3）。

---

## 3. 技术选型（国内 · 低成本）

### 3.1 推荐栈

| 层级 | 选型 | 说明 |
|------|------|------|
| API | **FastAPI** + Uvicorn | 与现有 Python 栈一致 |
| 队列 | **Redis** + Celery 或 RQ | 轻量，易运维 |
| LLM | **通义千问 qwen-plus** 或 **智谱 glm-4-air** | 结构化 JSON 输出稳定；按 token 计费低 |
| 向量检索 | **pgvector**（PostgreSQL） | 资产描述检索，无额外 SaaS |
| 3D 引擎 | **Blender 4.2 LTS** headless | 程序化 + 导出，无授权费 |
| 预览 | **Three.js** + `GLTFLoader` | 浏览器直接加载 GLB |
| 存储 | **MinIO**（已有）或阿里云 OSS | 内网优先 |
| 容器 | 国内镜像站基础镜像 + Harbor | `blender-worker` CPU 即可 |
| 前端 | **Vue3** 或 React + Vite | 单页预览器 |

### 3.2 刻意不采用的方案

| 方案 | 原因 |
|------|------|
| 每条请求调用境外 Meshy / Luma API | 成本高、合规与延迟差 |
| LLM 直接生成完整 bpy 脚本 | 不可复现、难调试、失败率高 |
| 云端 GPU 实时渲染预览 | v1 用 GLB 客户端渲染即可，省 GPU |
| Unity 客户端作为唯一预览 | 部署重，Web GLB 足够 |

### 3.3 可选增强（按需开启）

| 能力 | 国内选项 | 触发条件 |
|------|----------|----------|
| 参考图理解 | 通义千问-VL / 智谱 GLM-4V | 用户上传参考图时 |
| 图生 3D 兜底 | 腾讯混元 3D / 其他国内图生模 API | 资产库无匹配物种且用户坚持 |
| 文生环境贴图 | 通义万相 | 需要特定天空/地面风格时 |

默认关闭图生 3D，以控制成本。

---

## 4. 核心数据流（技术实现流程）

### 4.1 端到端流程（总览）

```mermaid
sequenceDiagram
    participant U as 用户
    participant W as Web 前端
    participant A as scene-api
    participant O as orchestrator
    participant L as 国内 LLM
    participant Q as Redis 队列
    participant B as blender-worker
    participant S as 对象存储

    U->>W: 输入描述 / 上传参考图
    W->>A: POST /sessions/{id}/generate
    A->>O: 创建任务
    O->>L: prompt + scene摘要 → Scene DSL
    L-->>O: JSON operations
    O->>O: Schema 校验 + 规则引擎
    O->>Q: job(scene_dsl, base_blend?)
    Q->>B: dequeue
    B->>B: run_scene_dsl.py
    B->>S: upload preview.glb, thumb.png, scene.blend
    B-->>A: job done
    A-->>W: preview_url, status=done
    W->>W: Three.js 加载 GLB 预览
```

### 4.2 新建场景（create）

| 步骤 | 执行方 | 输入 | 输出 |
|------|--------|------|------|
| 1 | Web | 用户 prompt、可选图片 | `session_id` |
| 2 | orchestrator | prompt | 意图：`create`、物种、密度、风格 |
| 3 | LLM | 系统提示 + 物种枚举表 | `scene_dsl.json` |
| 4 | 规则引擎 | DSL | 修正非法参数、面数预算 |
| 5 | blender-worker | 空场景模板 + DSL | `v1.blend`, `preview.glb` |
| 6 | preview-service | blend 截图 | `thumb.png`（可选 `preview.mp4`） |
| 7 | API | — | `{ preview_url, glb_url, blend_url, version: 1 }` |

### 4.3 丰富场景（enrich）

| 步骤 | 说明 |
|------|------|
| 1 | 加载 `sessions/{id}/scene.json`（逻辑状态）与最新 `vN.blend` |
| 2 | LLM 仅生成 **增量** `operations`（append / modify / animate） |
| 3 | 带 `locked: true` 的对象不可删除 |
| 4 | Worker 基于 `vN.blend` 执行 diff → `v{N+1}.blend` |
| 5 | 重新导出 GLB，版本号 +1 |

### 4.4 预览实现（必达）

**主路径：浏览器 GLB 预览（零 GPU 成本）**

```
对象存储 preview.glb
    → 前端 GET（CDN/签名 URL）
    → Three.js Scene + OrbitControls
    → AnimationMixer 播放风摆等骨骼动画
    → 显示缩略图、版本列表、下载按钮
```

**辅助预览**

| 类型 | 生成方式 | 用途 |
|------|----------|------|
| `thumb.png` | Blender EEVEE 单帧 512² | 列表卡片、分享 |
| `preview.mp4` | EEVEE 10s 360° 环绕 | 弱网或低配设备 |
| `scene.blend` | 源文件 | 设计师二次编辑 |

**前端预览器最小功能**

- 旋转 / 缩放 / 平移  
- 播放 / 暂停动画  
- 切换版本（v1 / v2 / …）  
- 全屏  
- 加载进度与错误提示（GLB 损坏、超时）

### 4.5 导出流程

```
Blender 场景
  → 应用修改器（按需）
  → 烘焙粒子为网格（若含花瓣飘落）
  → 导出 glTF 2.0（GLB，embed 贴图）
  → 校验：骨骼命名、缩放=1、无孤立顶点
  → 上传 + 返回 download_url
```

支持格式：`glb`（默认）、`fbx`（可选）、`blend`（源文件）。

---

## 5. Scene DSL 规范（AI 与 Blender 契约）

### 5.1 设计要点

- 版本字段 `version`，便于向后兼容  
- `operations` 为有序数组，逐条执行  
- 所有 `species`、`preset` 必须为 **枚举值**（LLM 不得自造字符串）  
- 每条操作带 `id`，便于 enrich 时引用与锁定  

### 5.2 操作类型（v1）

| op | 作用 |
|----|------|
| `spawn_flower` | 按布局生成 N 株程序化花 |
| `place_asset` | 从资产库实例化（盆栽、石头、栏杆） |
| `add_environment` | 地面、天空、雾、灯光预设 |
| `add_curve` | 小路、河道样条（供布局引用） |
| `add_animation` | 风摆、开花（骨骼 / Shape Key） |
| `add_particles` | 花瓣飘落（导出前 bake） |
| `set_camera` | 预览默认视角 |
| `remove` | 按 id 删除（不可删 locked） |

### 5.3 示例

```json
{
  "version": 1,
  "session_id": "8f3c2a1e-...",
  "mode": "create",
  "operations": [
    {
      "op": "add_environment",
      "preset": "spring_meadow_overcast"
    },
    {
      "op": "add_curve",
      "id": "path_main",
      "preset": "gentle_s_curve",
      "length_m": 24
    },
    {
      "op": "spawn_flower",
      "species": "cherry_blossom",
      "count": 14,
      "layout": {
        "type": "along_curve",
        "curve_id": "path_main",
        "side": "both",
        "spacing_m": 2.0
      },
      "variant": { "bloom": 0.75, "height_m": [3.2, 4.5] }
    },
    {
      "op": "add_animation",
      "target": "flowers/cherry_blossom/*",
      "preset": "wind_sway_gentle",
      "strength": 0.3
    },
    {
      "op": "set_camera",
      "preset": "path_overview"
    }
  ],
  "export": {
    "glb": { "animations": true, "apply_modifiers": true }
  },
  "budget": { "max_triangles": 400000 }
}
```

完整 JSON Schema 见附录 A（实施阶段放入 `schema/scene_dsl.v1.json`）。

---

## 6. Blender 侧实现

### 6.1 目录结构（建议独立仓库）

```
ai-flower-scene/
├── api/                    # FastAPI
├── orchestrator/           # LLM 调用、DSL 校验
├── worker/
│   ├── Dockerfile          # blender 4.2 + Python
│   └── run_scene_dsl.py    # 无头入口
├── blender_addons/
│   └── flower_gen/         # Geometry Nodes 模板
├── assets/
│   ├── flowers/            # 物种 .blend 模板
│   ├── environments/
│   └── metadata.json       # 检索用标签
├── schema/
│   └── scene_dsl.v1.json
├── web/                    # 预览前端
└── docs/
    └── AI_FLOWER_SCENE_3D.md  # 本文档
```

### 6.2 Worker 执行命令

```bash
blender -b /assets/empty_scene.blend \
  -P /app/run_scene_dsl.py -- \
  /work/job.json
```

`job.json` 包含：`base_blend_path`、`scene_dsl`、`output_dir`。

### 6.3 花卉生成策略（效果 vs 成本）

```
用户描述
    ├─ 物种在模板库？ ──是──► Geometry Nodes 参数化（主路径，¥0 额外）
    ├─ 物种在资产库？ ──是──► place_asset 实例化（次路径）
    └─ 否 ──► 提示用户换描述 / 可选开启国内图生3D（按次计费）
```

**v1 模板物种（建议先做 5 种）**

1. 樱花 `cherry_blossom`  
2. 玫瑰 `rose`  
3. 薰衣草 `lavender`  
4. 向日葵 `sunflower`  
5. 郁金香 `tulip`  

### 6.4 动画与可动性

| 动画 | Blender 实现 | 导出 |
|------|--------------|------|
| 风摆 | 主干 Armature + 顶点组 | 烘焙为 GLB 骨骼动画 |
| 开花 | Shape Key 0→1 | glTF Morph Target |
| 花瓣落 | Particle → Bake to Mesh | 导出前必须 bake |

---

## 7. API 设计

### 7.1 接口列表

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/sessions` | 创建会话 |
| POST | `/api/v1/sessions/{id}/generate` | 新建场景 |
| POST | `/api/v1/sessions/{id}/enrich` | 增量丰富 |
| GET | `/api/v1/sessions/{id}` | 会话状态与版本列表 |
| GET | `/api/v1/sessions/{id}/versions/{v}/preview` | 预览资源 URL |
| POST | `/api/v1/sessions/{id}/versions/{v}/export` | 重新导出指定格式 |
| GET | `/api/v1/jobs/{job_id}` | 异步任务轮询 |

### 7.2 请求 / 响应示例

**生成请求**

```json
{
  "prompt": "樱花小路，春风里花瓣飘落，偏日系清新",
  "reference_image_urls": [],
  "export": { "formats": ["glb"], "animations": true }
}
```

**生成响应**

```json
{
  "job_id": "job_xxx",
  "status": "queued"
}
```

**任务完成**

```json
{
  "status": "done",
  "session_id": "8f3c2a1e-...",
  "version": 1,
  "preview_url": "https://minio.../preview.glb",
  "thumbnail_url": "https://minio.../thumb.png",
  "blend_url": "https://minio.../scene.blend",
  "glb_url": "https://minio.../scene.glb",
  "triangle_count": 286000,
  "cost_estimate_yuan": 0.18
}
```

---

## 8. 成本估算（国内单价参考）

> 价格为 2025–2026 量级估算，以实际账单为准。

| 环节 | 单次成本 | 说明 |
|------|----------|------|
| LLM（qwen-plus，~2k token） | ¥0.02–0.08 | 仅编排 DSL |
| 参考图 VL（可选） | ¥0.05–0.15 | 仅上传图时 |
| Blender CPU（8 核 90s） | ¥0.05–0.12 | 自建 K8s 摊销 |
| 存储 + CDN 流量 | ¥0.01 | 单场景 < 50MB |
| 图生 3D（默认关闭） | ¥1–5 / 次 | 仅兜底 |
| **主路径合计** | **¥0.1–0.35** | 满足 < 0.5 元目标 |

**降本手段**

- 程序化为主，零第三方 3D API  
- 预览用客户端 Three.js，不做云端 GPU 渲染  
- LLM 用 air/lite 模型 + 短 prompt（物种表放系统提示缓存）  
- 同一物种模板实例化（Collection Instance）减少面数  
- enrich 只传 `scene.json` 摘要，不传全量 blend  

---

## 9. 实施计划

### Phase 1 — 预览闭环（4 周）

| 周 | 交付 |
|----|------|
| W1 | Scene DSL Schema、`run_scene_dsl.py` 骨架、空场景导出 GLB |
| W2 | 2 种花（樱花、薰衣草）GN 模板 + `spawn_flower` |
| W3 | FastAPI + Redis Worker + MinIO 上传；`generate` 接口 |
| W4 | Web 预览器（Three.js）+ 缩略图；端到端演示 |

**里程碑 M1**：输入一句话 → 90s 内网页可预览 GLB。

### Phase 2 — 迭代与动画（3 周）

- `enrich` 接口 + `scene.json` 版本管理  
- 风摆动画导出  
- 再增加 3 种花模板  
- 会话历史与版本切换 UI  

**里程碑 M2**：连续 3 轮 enrich 不丢对象，动画可播放。

### Phase 3 — 效果与运营（3 周）

- 花瓣粒子 + bake 导出  
- 资产库 + pgvector 检索 `place_asset`  
- 参考图 VL 约束色系  
- 监控：耗时、面数、失败率、单次成本  

**里程碑 M3**：生产可用的内网/国内云部署。

### Phase 4 — 可选扩展

- 图生 3D 国内 API 兜底  
- 与厂区 BIM 轮廓联动摆放  
- 小程序 / 分享页  

---

## 10. 部署架构（国内云）

```
┌─────────────────────────────────────────┐
│ 阿里云 / 腾讯云 K8s 集群（.region 国内）  │
│  ┌─────────────┐  ┌──────────────────┐ │
│  │ scene-api   │  │ blender-worker   │ │
│  │ Deployment  │  │ Job / HPA CPU    │ │
│  └─────────────┘  └──────────────────┘ │
│  ┌─────────────┐  ┌──────────────────┐ │
│  │ Redis       │  │ PostgreSQL       │ │
│  └─────────────┘  │ + pgvector       │ │
│                   └──────────────────┘ │
└─────────────────────────────────────────┘
          │                    │
          ▼                    ▼
     MinIO/OSS            CDN（预览 GLB）
```

- **Worker 无需 GPU**；若开启 EEVEE 视频预览，可用低价 GPU 节点池（可选）  
- 镜像走 Harbor（与 `yaxiang_factory_design_algo` 相同习惯）  
- 日志：阿里云 SLS 或 Loki  

---

## 11. 质量保障

| 检查项 | 手段 |
|--------|------|
| DSL 合法 | JSON Schema 校验，失败则让 LLM 重试 1 次 |
| 面数超标 | 自动减 `count` 或切换 LOD preset |
| GLB 可加载 | 导出后用 `gltf-validator` 脚本 |
| 动画存在 | 检查 actions 数量 > 0 |
| 回归场景 | 10 条固定 prompt 黄金集，CI 对比三角面数 ±10% |

---

## 12. 风险与对策

| 风险 | 对策 |
|------|------|
| LLM 输出非法物种 | 枚举白名单 + 自动映射到最近物种 |
| 生成耗时过长 | 面数预算、Worker 超时 180s、异步轮询 |
| 预览白屏 | GLB 校验、CDN 跨域配置、Draco 可选压缩 |
| 效果不够写实 | 加强 PBR 贴图与光照预设；热点物种精修模板 |
| 合规 | 数据存国内桶；LLM 调用国内 endpoint |

---

## 13. 团队分工建议

| 角色 | 职责 |
|------|------|
| 技术负责人 | 架构、DSL、API、成本 |
| Blender  TA | GN 模板、动画、导出脚本 |
| 后端 | FastAPI、队列、存储 |
| 前端 | 预览器、会话 UI |
| 算法 | Prompt、RAG、规则引擎 |

---

## 附录 A：Scene DSL 字段摘要（实施时展开为 JSON Schema）

```yaml
version: integer
session_id: uuid
mode: enum [create, enrich]
operations: array
  - op: enum
    id: string (optional)
    species: enum (spawn_flower)
    preset: enum (environment/animation)
    count: integer
    layout: object
    variant: object
    target: string (glob)
    locked: boolean
budget:
  max_triangles: integer
export:
  glb:
    animations: boolean
    apply_modifiers: boolean
```

---

## 附录 B：环境变量

```bash
# LLM（通义示例）
DASHSCOPE_API_KEY=
LLM_MODEL=qwen-plus

# 存储（与现有项目对齐）
FILE_SERVICE_HOST=https://zht-int.pinlandata.com
FILE_SERVER_AUTH=

# 队列
REDIS_URL=redis://redis:6379/0

# Worker
BLENDER_BIN=/usr/bin/blender
ASSETS_ROOT=/assets
JOB_TIMEOUT_SEC=180
```

---

## 附录 C：参考链接

- [Blender Python API (bpy)](https://docs.blender.org/api/current/)  
- [glTF 2.0 规范](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)  
- [Three.js GLTFLoader](https://threejs.org/docs/#examples/en/loaders/GLTFLoader)  
- [阿里云 DashScope 通义千问](https://help.aliyun.com/zh/dashscope/)  

---

*文档结束。实施时以独立仓库 `ai-flower-scene` 为准，本文档为产品与技术的单一事实来源（SSOT）。*
