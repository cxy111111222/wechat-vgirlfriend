# Avatar Studio · 微信 AI 女友

上传正面照生成 3D 头像 → 网页聊天 / 微信聊天 → 实时口型同步 + 语音合成 + 蒸馏人设。

---

## 功能一览

| 模块 | 说明 |
|------|------|
| **3D 头像生成** | 上传照片 → MediaPipe 人脸检测 → Blender 建模 → GLB 预览，含 morph targets（张嘴、微笑、皱眉等） |
| **实时唇形同步** | 基于 viseme + AU 的音频驱动口型动画，支持 jaw_open / mouth_smile / mouth_frown 等形变键 |
| **语音合成 (TTS)** | GPT-SoVITS 语音克隆 + Edge TTS 降级，上传参考音即可克隆声音 |
| **网页聊天** | Vue3 + WebSocket 实时对话，头像随语音自动张嘴 |
| **微信集成** | 通过 OpenClaw Gateway 同步微信消息，人在微信聊、头像在网页动 |
| **人设蒸馏** | 从微信聊天记录提取语料 → DeepSeek 蒸馏风格 → 部署到 OpenClaw Agent |
| **Poly Haven 资产库** | 启动时自动同步 CC0 3D 模型（树木、花卉、建筑等） |

---

## 系统架构

```
┌──────────────┐     WebSocket      ┌──────────────┐
│   Vue3 前端   │ ◄──────────────► │  FastAPI 后端  │
│  localhost:   │                   │  localhost:   │
│    5173       │   HTTP REST       │    8000       │
└──────────────┘                   └──────┬───────┘
                                          │
                    ┌─────────────────────┼─────────────────────┐
                    │                     │                     │
              ┌─────▼─────┐    ┌─────────▼────────┐    ┌───────▼───────┐
              │  Blender   │    │    DeepSeek LLM   │    │  GPT-SoVITS   │
              │  无头建模   │    │   对话 / 蒸馏      │    │   语音合成     │
              └───────────┘    └─────────────────┘    └───────────────┘
                    │
              ┌─────▼─────┐    ┌──────────────────┐
              │  MediaPipe │    │  OpenClaw Gateway │
              │  人脸检测   │    │   微信消息桥接     │
              └───────────┘    └──────────────────┘
```

---

## 快速启动

### 环境要求

- Python 3.10+
- Node.js 18+
- Blender 4.2+（仅头像生成需要）
- Redis（可选，开发模式可跳过）

### 1. 克隆并配置环境

```powershell
cd avatar-studio
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

# 配置环境变量
copy .env.example .env
# 编辑 .env 填入 LLM_API_KEY（DeepSeek）、BLENDER_BIN 等
```

### 2. 启动后端

```powershell
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

### 3. 启动前端

```powershell
cd web
npm install
npm run dev
```

### 4. 打开浏览器

访问 http://localhost:5173 进入 Avatar Studio。

---

## 头像流水线

```
上传照片 → face_preprocess（对齐/裁剪）
         → head_reconstruct（MediaPipe Landmark → OBJ）
         → run_head_pipeline（Blender: 材质/形变键/UV/导出 GLB）
         → AvatarViewer（Three.js 渲染 + 唇形同步）
```

形变键（morph targets）输出在 GLB 中：

| 形变键 | 用途 |
|--------|------|
| `jaw_open` | 张嘴（唇形同步核心） |
| `mouth_smile` | 微笑 |
| `mouth_frown` | 嘟嘴/不高兴 |
| `blink` | 眨眼 |
| `brow_up` / `brow_down` | 眉毛 |
| `eye_squint` | 眯眼 |
| `cheek_puff` | 鼓腮 |

---

## 语音克隆

```powershell
# 1. 启动 GPT-SoVITS API（需单独部署）
# 2. 在 Studio 界面上传参考音频 → 自动训练 → 合成
```

详见 [docs/AVATAR_VOICE.md](docs/AVATAR_VOICE.md)。

---

## 微信集成

通过 OpenClaw Gateway 实现微信与网页共用同一会话：

```powershell
# 安装 OpenClaw
npm install -g openclaw

# 启动 Gateway
openclaw gateway run --force

# API 自动连接 gateway 并同步消息
```

微信消息会通过 WebSocket 实时推送到前端，头像同步表演。

---

## 人设蒸馏

从微信聊天记录中提取你的说话风格，蒸馏为 OpenClaw Agent 人设：

```
微信数据库 → 语料提取 → DeepSeek 分析风格 → 生成人设 Prompt → 部署到 OpenClaw
```

详见 `蒸馏/` 目录。

---

## 目录结构

```
├── api/                     FastAPI 后端
│   ├── routes/              路由（会话/头像/聊天/语音/人设）
│   ├── services/            业务逻辑（TTS/任务队列/资产同步）
│   ├── ws/                  WebSocket 实时通信
│   └── config.py            配置（环境变量驱动）
├── web/                     Vue3 前端
│   └── src/studio/          Avatar Studio 页面
│       ├── AvatarViewer.vue 3D 渲染 + 唇形同步
│       ├── ChatPanel.vue    聊天面板
│       ├── StudioPage.vue   主页面
│       └── VoiceClonePanel  语音克隆面板
├── worker/                  Blender 无头管道
│   ├── run_head_pipeline.py 头模型生成（MediaPipe → GLB）
│   ├── head_export.py       头部定向/材质/UV
│   ├── head_reconstruct.py  人脸重建（EMOCA/MediaPipe）
│   ├── lip_sync.py          口型同步引擎
│   └── facial_expressions.py 表情管理
├── assets/                  静态资产
│   ├── head/sample_head.glb 默认头像
│   ├── head/hair/           发型 GLB
│   ├── head/rig_templates/  骨骼模板
│   └── library/             Poly Haven 3D 资产
├── 蒸馏/                    微信人设蒸馏
│   └── wechat_distill/      提取/分析/部署
├── docs/                    文档
│   ├── AVATAR.md            产品文档
│   ├── AVATAR_HEAD.md       头像流水线
│   └── AVATAR_VOICE.md      语音克隆
└── .env.example             环境变量模板
```

---

## 常用命令

```powershell
# 一键启动
.\scripts\start-studio.ps1

# 类型检查
cd web && npx vue-tsc --noEmit

# 测试
python -m pytest tests/ -q

# 健康检查
curl http://localhost:8000/health
```

---

## 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `LLM_API_KEY` | DeepSeek API Key | — |
| `LLM_MODEL` | 模型名称 | `deepseek-chat` |
| `LLM_BASE_URL` | API 地址 | `https://api.deepseek.com` |
| `BLENDER_BIN` | Blender 路径 | 自动检测 |
| `RUN_WORKER_SYNC` | 同步运行 Blender | `true` |
| `TTS_BACKEND` | 语音引擎 | `gpt_sovits` |
| `REDIS_URL` | Redis 连接 | `redis://localhost:6379/0` |
| `CORS_ORIGINS` | 前端地址 | `http://localhost:5173` |

完整列表见 [.env.example](.env.example)。

---

## API 摘要

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health` | 健康检查 |
| `GET` | `/api/v1/conversations/primary` | 获取主会话 |
| `POST` | `/api/v1/conversations/{id}/messages` | 发送消息 |
| `POST` | `/api/v1/conversations/{id}/avatar-from-photo` | 上传照片生成头像 |
| `POST` | `/api/v1/conversations/{id}/voice-profile` | 上传语音参考 |
| `GET` | `/files/conversations/{id}/head.glb` | 下载头像模型 |
| `WS` | `/ws/studio` | 实时事件推送 |
| `POST` | `/hooks/openclaw/ingest` | 微信消息 Webhook |

---

## 许可证

内部项目。`.env` 已加入 `.gitignore`，请勿提交含密钥的配置文件。
