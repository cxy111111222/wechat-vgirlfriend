# Avatar Voice Clone Spec (Agent-B)

> 版本：v1.0 · 2026-05-27  
> 目标：实现“上传参考音 -> 克隆音色 -> 后续对话默认用该音色播放（可开关）”。

---

## 1. 范围与边界

本文件只负责“语音克隆链路”，不改头模型生成。

- 输入：用户上传 `voice_ref.wav/mp3/m4a`
- 输出：`/files/audio/{message_id}.mp3`（优先克隆音色）
- 约束：方案 A（本地 GPT-SoVITS），模型路径在 D 盘

不在本任务内：

- EMOCA、Blender、`head.glb` 质量问题
- 头像 job 调度逻辑（除非需要读取消息）

---

## 2. 文件所有权（并行不冲突）

Agent-B 可修改：

- `api/services/tts_service.py`
- `api/routes/voice_profile.py`（新增）或既有 conversations 子路由里的语音接口
- `api/routes/studio_messages.py`（仅 TTS 调用分支）
- `api/routes/openclaw_hooks.py`（仅 TTS 调用分支）
- `web/src/studio/VoiceClonePanel.vue`（新增）
- `web/src/studio/StudioPage.vue`（语音播放开关）
- `web/src/studio/ChatPanel.vue`（展示音色来源）

Agent-B 不修改：

- `worker/*`
- `api/routes/avatar.py`
- `schema/head_dsl.v1.json`

共享文件规则：

- `api/config.py` 只改语音相关字段（`TTS_BACKEND`、`GPT_SOVITS_*`、`VOICE_*`）
- `api/services/studio_db.py` 只改语音字段/表，不碰头像字段逻辑

---

## 3. 运行配置契约

```bash
TTS_BACKEND=gpt_sovits
GPT_SOVITS_API_URL=http://127.0.0.1:9880
GPT_SOVITS_MODEL_DIR=D:\models\GPT-SoVITS
VOICE_PROFILE_STORAGE=.work/voice_profiles
VOICE_PLAY_ENABLED_DEFAULT=true
```

硬约束：

- `GPT_SOVITS_MODEL_DIR` 必须支持 D 盘路径。
- GPT-SoVITS 不可用时必须回退 `edge-tts`，并可观察失败状态。

---

## 4. API 契约

1) `POST /api/v1/conversations/{id}/voice-profile`  
上传参考音并生成/更新音色 profile。

2) `GET /api/v1/conversations/{id}/voice-profile`  
查询 profile 状态：`pending|ready|failed`。

3) `PATCH /api/v1/conversations/{id}/voice-playback`  
切换 `voice_play_enabled`。

---

## 5. 数据契约（SQLite）

建议最小结构：

- `conversations.voice_play_enabled`（bool，默认 true）
- `voice_profiles`：
  - `conversation_id`（unique）
  - `backend`（`gpt_sovits|edge`）
  - `state`（`pending|ready|failed`）
  - `ref_audio_path`
  - `speaker_id`
  - `error_code`
  - `updated_at`

---

## 6. 对话时序（必须落地）

```text
POST /messages or /hooks/openclaw/ingest
  -> OpenClaw 产出 assistant 文本（蒸馏人设不变）
  -> 读取 voice_profile + voice_play_enabled
  -> gpt_sovits synth (ready 时) / fallback edge-tts
  -> 落盘 audio 文件
  -> WS performance.start/end
  -> 前端按 voice_play_enabled 决定 autoplay
```

---

## 7. 最小任务清单（按顺序）

1. `config.py` 新增语音配置字段。  
2. `studio_db.py` 新增语音 profile 与播放开关持久化。  
3. 新增语音 profile 路由（POST/GET/PATCH）。  
4. `tts_service.py` 实现 GPT-SoVITS 优先 + edge 回退。  
5. 将 `studio_messages.py` 与 `openclaw_hooks.py` 统一接入同一 TTS 入口。  
6. 前端接入上传面板和播放开关。  

---

## 8. 完成定义（DoD）

以下全部通过即完成：

- 上传参考音后 `voice_profile.state=ready`
- 新消息语音优先使用克隆音色
- 关闭播放开关后不自动播音频，但文本/表演照常
- “你是谁？”回复仍符合 OpenClaw 蒸馏人设
- GPT-SoVITS 故障时自动回退 edge-tts，并且状态可见

---

## 9. 测试要点

```powershell
.\scripts\start_gpt_sovits.ps1          # 另开终端，:9880
.\scripts\download_gpt_sovits_models.ps1 # 首次
python scripts\verify_voice.py
```

- API：上传参考音 → 查询 profile → 发消息 → 检查 `/files/audio/{id}.mp3`
- UI：切换播放按钮后刷新页面状态仍正确
- 兼容：未上传参考音时 edge-tts；GPT-SoVITS 宕机时自动回退且 `tts_source` 可见


你是 Agent-B，负责 Avatar Studio 的“语音克隆链路”实现（方案A：本地 GPT-SoVITS）。

先阅读并严格遵循文档：
1) docs/AVATAR.md（并行开发入口）
2) docs/AVATAR_VOICE.md（你的主执行文档）

你的目标（只做这些）：
- 上传参考音 -> 生成/更新 voice_profile
- 后续消息优先 GPT-SoVITS 合成，失败回退 edge-tts
- 实现会话级“是否播放语音”开关
- 保持 OpenClaw 蒸馏人设不变（只替换发声层）

文件边界（必须遵守）：
- 允许修改：api/services/tts_service.py、api/routes/voice_profile.py（可新建）、
  api/routes/studio_messages.py（仅TTS分支）、api/routes/openclaw_hooks.py（仅TTS分支）、
  web/src/studio/VoiceClonePanel.vue、web/src/studio/StudioPage.vue、web/src/studio/ChatPanel.vue
- 禁止修改：worker/*、api/routes/avatar.py、schema/head_dsl.v1.json
- 共享文件如 api/config.py、api/services/studio_db.py 仅修改语音字段，不得动头模型字段

强约束：
- GPT_SOVITS_MODEL_DIR 使用 D 盘路径（例：D:\models\GPT-SoVITS）
- GPT-SoVITS 不可用时必须自动回退 edge-tts，并暴露可见状态

必须落地的接口：
- POST /api/v1/conversations/{id}/voice-profile
- GET /api/v1/conversations/{id}/voice-profile
- PATCH /api/v1/conversations/{id}/voice-playback

完成定义（DoD）：
- 上传参考音后 voice_profile.state=ready
- 新消息优先克隆音色输出 mp3
- 关闭播放开关后不自动播音，但文本/表演正常
- “你是谁？”口吻仍符合 OpenClaw 人设
- GPT-SoVITS 故障时可回退且状态可见

交付格式：
1) 修改文件清单
2) API契约与数据结构落地说明
3) 测试结果（T10/T11/T12/T13）
4) 未完成项与阻塞项（如有）