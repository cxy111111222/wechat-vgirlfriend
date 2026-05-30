# Avatar Studio 产品需求文档（PRD）

> **唯一产品文档（SSOT）** · **v4.0** · 2026-05-28  
> **产品定位：** 本地运行的「微信 + 网页」一体数字人工作室 — 3D 头像、聊天记录、OpenClaw 人设对话、克隆音色播报。  
> **相关文档：** [AVATAR_HEAD.md](./AVATAR_HEAD.md)（头模型实施）· [AVATAR_VOICE.md](./AVATAR_VOICE.md)（语音实施）· [AVATAR_IMPLEMENTATION.md](./AVATAR_IMPLEMENTATION.md)（STEP 细则）  
> **Schema：** [head_dsl.v1.json](../schema/head_dsl.v1.json) · [performance.v1.json](../schema/performance.v1.json) · [文档索引](./README.md)

---

## 1. 产品愿景

用户在本机打开浏览器访问 `/studio`，完成四件事：

1. **上传一张正面照**，得到可旋转、会点头的 **3D 头像**（`head.glb`），尽量像本人。  
2. **在网页或微信**与同一 AI 人设聊天，消息统一存入本地数据库。  
3. **上传一段参考录音**，后续助手回复用 **克隆音色** 朗读（可一键静音）。  
4. **观看 3D 表演**：点头、口型近似、与 TTS 同步。

**外部依赖：** OpenClaw Gateway（`127.0.0.1:18789`）负责 LLM、人设与微信通道；本仓库负责存储、3D、TTS 与 Web UI。

**与「AI 场景 3D」关系：** 共用同一 FastAPI 进程；Avatar 使用 `studio.db` + `.work/conversations/`，场景生成使用 `.work/sessions/`，数据隔离。

---

## 2. 用户与典型场景

| 角色 | 场景 |
|------|------|
| 个人用户 | 用微信和「数字分身」聊天，同时在 Studio 网页看到 3D 形象与历史记录 |
| 开发者 | 本地调试 OpenClaw 人设、头像管线、GPT-SoVITS |
| 运营/创作 | 上传新照片更新头像、换参考音更新声线 |

---

## 3. 功能需求

### 3.1 3D 头像（FR-HEAD）

| ID | 需求 | 优先级 |
|----|------|--------|
| FR-HEAD-01 | 用户上传合规 **正面照**（`front.jpg`），系统在 **120s 内** 生成会话级 `head.glb` | P0 |
| FR-HEAD-02 | 正脸主观相似度 **≥ 4/5**（内部评测）；侧面旋转时头型连贯、非「贴图面具」 | P0 |
| FR-HEAD-03 | 优先 **EMOCA v2** 重建；失败时 **显式降级** `photo_head_bust`，并返回 `error_code`（禁止静默替换占位球） | P0 |
| FR-HEAD-04 | 导出 GLB：朝向 **脸朝 -Y**、三角面 **≤25k**、含 `jaw_open` / `blink` morph 与 `Idle`/`Nod` 动画 | P0 |
| FR-HEAD-05 | 可选 `side.jpg` 上传并落盘；**侧面参与重建**为 P2，当前可仅存储 | P2 |
| FR-HEAD-06 | 眼球/眼窝简化几何，避免正面「黑洞」 | P1 |
| FR-HEAD-07 | 模板绑骨 `head_rig_v1` + Data Transfer（EMOCA 路径）；禁止对 EMOCA mesh 直接 Auto Weight | P1 |

**输入 / 输出：**

```text
输入：multipart front（+ 可选 side）
输出：.work/conversations/{id}/head.glb
      GET /files/conversations/{id}/head.glb
      WS avatar.reload
```

**重建管线（逻辑）：**

```text
front.jpg → 预处理 → head_reconstruct
              ├─ photo_head_emoca（EMOCA + FLAME 资产 + 权重可用）
              └─ photo_head_bust（MediaPipe + Blender，降级）
           → 贴图增强（可选）→ Blender 导出 head.glb
```

### 3.2 聊天与 OpenClaw（FR-CHAT）

| ID | 需求 | 优先级 |
|----|------|--------|
| FR-CHAT-01 | 网页 `POST .../messages` 写入 user/assistant 消息（`channel=web`） | P0 |
| FR-CHAT-02 | 助手文本 **默认经 OpenClaw** `model=openclaw`，与微信 **同一 session key、同一人设** | P0 |
| FR-CHAT-03 | 微信经 `avatar-studio-sync` 插件 `POST /hooks/openclaw/ingest` 入库（`channel=wechat`） | P0 |
| FR-CHAT-04 | 消息持久化 SQLite；支持按会话拉取历史 | P0 |
| FR-CHAT-05 | 微信同步为 **回合制**（`agent_end`）；不要求历史回填 | P1 |
| FR-CHAT-06 | 多会话 API；UI 可先以 **单主会话** `/primary` 为主 | P1 |
| FR-CHAT-07 | `performance_json` **写入数据库** 并 WebSocket 广播 | P0 |

**设计原则：**

- OpenClaw 管 **Agent、人设、记忆**；Studio 管 **存储、3D、TTS、展示**。  
- `OPENCLAW_ALLOW_LLM_FALLBACK=false` 时，禁止静默回退其他 LLM。

### 3.3 语音克隆（FR-VOICE）

| ID | 需求 | 优先级 |
|----|------|--------|
| FR-VOICE-01 | 用户上传参考音（wav/mp3/m4a），生成会话级 `voice_profile`（`pending→ready/failed`） | P0 |
| FR-VOICE-02 | 助手回复优先 **GPT-SoVITS**（本地 `127.0.0.1:9880` api_v2）；不可用时 **回退 edge-tts** | P0 |
| FR-VOICE-03 | 合成音频落盘 `GET /files/audio/{message_id}.mp3`，消息记录 `tts_source` | P0 |
| FR-VOICE-04 | 会话级 **语音播放开关** `voice_play_enabled`；关闭后不自动播，文本与表演仍正常 | P0 |
| FR-VOICE-05 | 克隆只替换 **发声层**；「你是谁？」等回复仍符合 OpenClaw 蒸馏人设 | P0 |
| FR-VOICE-06 | 模型与依赖放 **D 盘** 可配置（`GPT_SOVITS_MODEL_DIR`） | P0 |

### 3.4 3D 表演（FR-PERF）

| ID | 需求 | 优先级 |
|----|------|--------|
| FR-PERF-01 | 助手消息后推送 `performance.start` / `performance.end`（见 performance schema） | P0 |
| FR-PERF-02 | 规则驱动动作：问候→点头、疑问→思考、感谢→点头等 | P0 |
| FR-PERF-03 | TTS 驱动 `jaw_open` 近似口型 | P0 |
| FR-PERF-04 | 基于音素的 **viseme** 口型 | P2 |

---

## 4. 非功能需求

| ID | 类别 | 要求 |
|----|------|------|
| NFR-01 | 性能 | 连聊 5 轮 UI 不卡顿；Viewer **≥30fps** |
| NFR-02 | 本地优先 | 头像与语音推理默认本机；无强制云端 API |
| NFR-03 | 可观测 | `/health` 暴露 `emoca_*`、`gpt_sovits`、`asset_count`；job 失败有 `error_code` |
| NFR-04 | 降级 | EMOCA / GPT-SoVITS 失败可降级且 **状态可见** |
| NFR-05 | 安全 | `.env` 含密钥不入库；仅本地绑定 `127.0.0.1` |
| NFR-06 | 开发体验 | API 支持 `--reload`；提供 `verify_emoca.py` / `verify_voice.py` |

---

## 5. 验收标准（产品级）

**自动化脚本：** `python scripts/accept_avatar.py` → 报告 `.work/accept_report.json`

| # | 标准 | 自动化验收（2026-05-28） |
|---|------|--------------------------|
| AC-01 | 合规正面照 → **120s 内** `head.glb` | ✅ 54s，486KB（`photo_head_emoca` 已跑通） |
| AC-02 | 正脸 **4/5** 像本人 | 👤 人工（打开 `/studio` 旋转查看） |
| AC-03 | 微信「你好」→ Studio 见消息 + **10s 内** 表演 | ✅ ingest 1.4s |
| AC-04 | 网页发消息 → 存库 + 回复 + 表演 | ✅（OpenClaw 离线时有固定兜底文案） |
| AC-05 | 上传参考音 → **克隆音色** | ⚠️ 服务已启；需上传 `voice_ref` 人工试听 |
| AC-06 | 关闭播放开关 → 刷新后状态保持 | ✅ |
| AC-07 | 切换会话 → 历史 + `head.glb` | ⚠️ API 有，UI 默认 primary |
| AC-08 | `head.glb` 有效体积；连聊流畅 | ✅ 498KB；pytest 19/19 |

---

## 6. 实现状态（2026-05-28）

```text
Avatar Studio（自动化验收已通过，见 scripts/accept_avatar.py）
  ├─ ✅ 聊天 / ingest / performance_json / 播放开关 / head.glb 生成（59s）
  ├─ ✅ EMOCA photo_head_emoca 端到端跑通（CPU + detail 权重）
  ├─ ✅ GPT-SoVITS :9880 可连（克隆试听需上传 voice_ref）
  ├─ ⚠️ OpenClaw 离线时网页聊天有兜底文案（非人设）
  ├─ 👤 AC-02 像不像本人 — 需人工打开 /studio 判定
  └─ ❌ viseme、侧面重建、多会话 UI 完善
```

| 模块 | 状态 | 说明 |
|------|------|------|
| SQLite / API / WS / Studio 前端 | ✅ | |
| OpenClaw 网页 + 微信插件 | ✅ | Gateway 须开启 chatCompletions |
| TTS edge 兜底 | ✅ | |
| GPT-SoVITS 克隆 | ⚠️ | `.\scripts\start_gpt_sovits.ps1` |
| EMOCA 推理 | ⚠️ | `models/EMOCA_v2_lr_mse_20` + `download_emoca_assets.ps1` |
| Head bust 降级 | ✅ | 质量未达产品目标 |
| performance_json 落库 | ✅ | |
| viseme | ❌ | |

---

## 7. 范围外（明确不做）

- 全身建模、精细发型、换衣  
- 每条消息重新建头像（**每会话建一次**）  
- 群聊、云端多租户、Canvas 嵌入  
- 替换 OpenClaw 的人设/记忆系统  

---

## 8. 系统架构

```
┌────────────── Studio 浏览器 /studio ──────────────┐
│  ChatPanel · AvatarViewer · PhotoUpload · Voice │
└────────────┬──────────────────┬─────────────────┘
             │ HTTP + WS        │
┌────────────▼──────────────────▼─────────────────┐
│  FastAPI :8000  ·  studio.db  ·  /files /assets │
└────────────┬────────────────────┬───────────────┘
             │                    │
    ┌────────▼────────┐   ┌───────▼──────────────┐
    │ OpenClaw :18789  │   │ Worker（同步线程）   │
    │ Agent + 微信插件 │   │ EMOCA → Blender     │
    └────────┬────────┘   └─────────────────────┘
             │
        微信 / 网页用户
```

| 层级 | 路径 |
|------|------|
| 前端 | `web/src/studio/` |
| API | `api/routes/`、`api/services/`、`api/ws/studio_hub.py` |
| Worker | `worker/head_reconstruct.py`、`run_emoca_subprocess.py`、`run_head_pipeline.py` |
| 插件 | `openclaw/plugins/avatar-studio-sync/` |

---

## 9. 接口与数据（摘要）

**Base URL：** `http://127.0.0.1:8000`

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 含 `emoca_weights_ok`、`gpt_sovits`、`head_reconstruction` |
| GET/POST | `/api/v1/conversations/...` | 会话与消息 |
| POST | `.../avatar-from-photo` | 上传 `front`（+ 可选 `side`） |
| POST/GET | `.../voice-profile` | 参考音与状态 |
| PATCH | `.../voice-playback` | 播放开关 |
| POST | `/hooks/openclaw/ingest` | 微信入库 + TTS + 表演 |
| WS | `/ws/studio?conversation_id=` | `message.new`、`performance.*`、`avatar.reload` |
| GET | `/files/conversations/{id}/head.glb` | 头像 |
| GET | `/files/audio/{message_id}.mp3` | TTS |

**WebSocket 事件：** `connection.ack` · `message.new` · `performance.start` · `performance.end` · `avatar.reload`

**核心表：** `conversations`（含 `openclaw_session_key`、`voice_play_enabled`、`avatar_glb_url`）· `messages`（含 `performance_json`、`tts_source`）· `voice_profiles` · `avatar_jobs`

---

## 10. 配置与启动

### 10.1 关键环境变量

```bash
# OpenClaw
OPENCLAW_GATEWAY_URL=http://127.0.0.1:18789
OPENCLAW_MODEL=openclaw
OPENCLAW_ALLOW_LLM_FALLBACK=false

# 语音
TTS_BACKEND=gpt_sovits
GPT_SOVITS_API_URL=http://127.0.0.1:9880
GPT_SOVITS_MODEL_DIR=D:\models\GPT-SoVITS

# 头像 / Worker
BLENDER_BIN=C:\Program Files\Blender Foundation\Blender 4.2\blender.exe
RUN_WORKER_SYNC=true
EMOCA_PYTHON=E:\Anaconda\envs\emoca\python.exe
EMOCA_DIR=./models/EMOCA_v2_lr_mse_20
EMOCA_ASSETS_DIR=./third_party/emoca/assets
EMOCA_MODEL_STAGE=auto          # 仅 detail 权重时 auto→detail（CPU）
HEAD_PIPELINE_PREFER=auto
```

完整变量见 [.env.example](../.env.example)。

### 10.2 首次环境准备

```powershell
# 项目依赖
pip install -r requirements.txt
cd web && npm install

# EMOCA 运行时资产（FLAME 等）
.\scripts\download_emoca_assets.ps1

# EMOCA 权重（推荐官方 zip，含 detail；coarse 可选）
# https://download.is.tue.mpg.de/emoca/assets/EMOCA/models/EMOCA_v2_lr_mse_20.zip

# GPT-SoVITS 权重
.\scripts\download_gpt_sovits_models.ps1

# OpenClaw 插件
.\scripts\install-openclaw-studio-sync.ps1
openclaw config set gateway.http.endpoints.chatCompletions.enabled true
```

### 10.3 日常启动

```powershell
# 终端 1 — Studio
.\scripts\start-studio.ps1

# 终端 2 — GPT-SoVITS（克隆音）
.\scripts\start_gpt_sovits.ps1

# 终端 3 — OpenClaw Gateway
openclaw gateway start --port 18789
```

**验收（PRD §5）：**

```powershell
python scripts\accept_avatar.py
# 报告: .work\accept_report.json
```

**分项验证：**

```powershell
python scripts\verify_emoca.py
python scripts\verify_voice.py
curl http://127.0.0.1:8000/health
```

浏览器：`http://localhost:5173/studio`

---

## 11. 路线图

| 阶段 | 目标 | 内容 |
|------|------|------|
| **Phase A（当前）** | 像真人 P0 | EMOCA 端到端 head.glb、4/5 主观分、禁止静默降级占位球 |
| **Phase B** | 表现力 P1 | 绑骨全面启用、`add_eyes`、GPT-SoVITS 稳定一键启动 |
| **Phase C** | 打磨 P2 | viseme、side 重建、多会话 UI、性能与测试黄金集 |

---

## 12. 并行开发与文档分工

| 文档 | 读者 | 内容 |
|------|------|------|
| **本文件（AVATAR.md）** | 产品 / 全员 | 需求、验收、架构、配置 |
| [AVATAR_HEAD.md](./AVATAR_HEAD.md) | Agent-A | 头模型文件边界、DoD、测试命令 |
| [AVATAR_VOICE.md](./AVATAR_VOICE.md) | Agent-B | 语音 API、DoD、T10–T13 |
| [AVATAR_IMPLEMENTATION.md](./AVATAR_IMPLEMENTATION.md) | 实施 AI | STEP-01～12、绑骨/眼部细则 |

**文件所有权（防冲突）：**

- Agent-A：`worker/*`、`api/routes/avatar.py`、`schema/head_dsl.v1.json`、`assets/head/*`  
- Agent-B：`tts_service.py`、`voice_profile.py`、Studio 语音相关 Vue、`openclaw_hooks` 内 TTS 分支  
- 共享：`api/config.py`、`studio_db.py` — **按字段分区修改，禁止交叉改同一逻辑块**

---

## 13. 照片拍摄指引

- 正面、露额、均匀光、少遮挡  
- 分辨率 ≥512px，单人正脸  
- 失败码：`NO_FACE` · `FACE_TOO_SMALL` · `FACE_NOT_FRONT` 等  

---

## 14. 相关链接

- [EMOCA v2](https://github.com/radekd91/emoca)  
- [OpenClaw 文档](https://docs.openclaw.ai/)  
- [AI 场景 3D](./AI_FLOWER_SCENE_3D.md)（同仓库另一产品线）

---

## 15. 修订记录

| 版本 | 日期 | 说明 |
|------|------|------|
| **v4.0** | **2026-05-28** | **重写为 PRD**：需求条目化（FR/NFR/AC）；实施 STEP 迁至 AVATAR_IMPLEMENTATION.md；同步 EMOCA/语音/performance_json 现状 |
| v3.6 | 2026-05-27 | 迁入 docs/；更新 GPT-SoVITS / EMOCA 状态 |
| v3.5 | 2026-05-27 | 拆分 AVATAR_HEAD / AVATAR_VOICE |
| v3.0 | 2026-05-25 | Studio 一体化 SSOT |
