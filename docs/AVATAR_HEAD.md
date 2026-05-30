# Avatar Head Pipeline Spec (Agent-A)

> 版本：v1.0 · 2026-05-27  
> 目标：实现“上传正面照 -> 生成可旋转、可驱动表情的 `head.glb`”。

---

## 1. 范围与边界

本文件只负责“头模型生成链路”，不改语音克隆。

- 输入：`front.jpg`（可选 `side.jpg`）
- 输出：`.work/conversations/{id}/head.glb`
- 验收：正面相似度、90 度旋转连贯、`jaw_open/blink` 可用

不在本任务内：

- 参考音上传、voice profile、语音播放开关
- GPT-SoVITS/edge-tts 逻辑

---

## 2. 文件所有权（并行不冲突）

Agent-A 可修改：

- `worker/*`（含 `head_reconstruct.py`、`run_emoca_subprocess.py`、`run_head_pipeline.py`）
- `api/routes/avatar.py`
- `worker/tasks.py`（仅 head job 相关分支）
- `schema/head_dsl.v1.json`
- `assets/head/*`

Agent-A 不修改：

- `api/routes/voice_*`
- `api/services/tts_service.py`
- `web/src/studio/VoiceClonePanel.vue`

共享文件规则：

- `api/config.py` 仅改 head 相关字段（`EMOCA_*`、`HEAD_*`）
- `api/services/studio_db.py` 仅改头像字段，不碰语音字段

---

## 3. 实现主链路

```text
POST /api/v1/conversations/{id}/avatar-from-photo
  -> 写入 .work/conversations/{id}/input/front.jpg
  -> run_head_job(payload)
     1) face_preprocess
     2) reconstruct_head (优先 EMOCA，失败可降级 bust)
     3) texture_enhance (可选)
     4) run_head_pipeline (Blender 导出 head.glb)
  -> 复制到 .work/conversations/{id}/head.glb
  -> WS: avatar.reload
```

---

## 4. 配置契约

```bash
EMOCA_PYTHON=E:\Anaconda\envs\emoca\python.exe
EMOCA_DIR=./models/EMOCA/EMOCA_v2_lr_mse_20
EMOCA_ASSETS_DIR=./third_party/emoca/assets
EMOCA_TIMEOUT_SEC=600
EMOCA_MODEL_STAGE=auto        # auto | coarse | detail（CPU 无 coarse 时用 detail）
HEAD_PIPELINE_PREFER=auto     # auto | emoca | bust
BLENDER_BIN=...
RUN_WORKER_SYNC=true
JOB_TIMEOUT_SEC=180
```

**资产与权重（Windows）：**

```powershell
.\scripts\download_emoca_assets.ps1    # FLAME / DECA / FaceRecognition
# 权重包（须含 coarse + detail checkpoints）：
# https://download.is.tue.mpg.de/emoca/assets/EMOCA/models/EMOCA_v2_lr_mse_20.zip
# 解压到 models\EMOCA\EMOCA_v2_lr_mse_20\
python scripts\verify_emoca.py
```

---

## 5. 最小任务清单（按顺序）

1. `face_preprocess.py`：对齐、质量校验、失败码标准化。  
2. `head_reconstruct.py`：EMOCA 优先路由，失败再 bust。  
3. `run_emoca_subprocess.py` + `emoca_infer_cli.py`：独立 python 推理与结果导出。  
4. `run_head_pipeline.py`：坐标归一、材质、morph、动画、GLB 导出。  
5. `avatar.py` + `tasks.py`：job 生命周期与错误透明化。  
6. `schema/head_dsl.v1.json`：字段与运行时一致。  

---

## 6. 完成定义（DoD）

以下全部通过即完成：

- 上传照片后 `avatar_jobs.status=done`，并生成 `head.glb > 500KB`
- `pipeline.json` 可区分 `photo_head_emoca` 与 `photo_head_bust`
- 3D 视图旋转 90 度，头型不是纸片/面具
- 播放表演时 `jaw_open` 生效，无爆炸变形
- 失败时返回 `error_code`，不能静默回退 sample 球

---

## 7. 测试命令

```powershell
curl http://127.0.0.1:8000/health
python scripts\verify_emoca.py
python scripts\test_upload_avatar.py
```

**已知阻塞：** 仅有 `detail/checkpoints` 而无 `coarse/checkpoints` 时，CPU 默认 `coarse` 会导致 `EMOCA manifest missing`；需下载完整权重包或将 `EMOCA_MODEL_STAGE=detail`。

人工检查：

- 正面相似度 >= 4/5
- OrbitControls 旋转侧面连贯
- 眼部无黑洞（启用 `add_eyes` 时）



你是 Agent-A，负责 Avatar Studio 的“头模型生成链路”实现。

先阅读并严格遵循文档：
1) docs/AVATAR.md（并行开发入口）
2) docs/AVATAR_HEAD.md（你的主执行文档）

你的目标（只做这些）：
- 打通 上传照片 -> 重建 -> Blender 导出 -> 会话 head.glb 更新 -> WS avatar.reload
- 优先 EMOCA，失败可降级 bust
- 保证错误透明，不允许静默回退 sample 球

文件边界（必须遵守）：
- 允许修改：worker/*、api/routes/avatar.py、worker/tasks.py（仅 head job 分支）、schema/head_dsl.v1.json、assets/head/*
- 禁止修改：api/routes/voice_*、api/services/tts_service.py、web/src/studio/VoiceClonePanel.vue
- 共享文件如 api/config.py、api/services/studio_db.py 仅修改头模型字段，不得动语音字段

实施要求：
- 按 docs/AVATAR_HEAD.md 的顺序执行（先最小可用，再完善）
- 每完成一个里程碑就运行对应验证
- 保持改动最小、可回归、可读

完成定义（DoD）：
- 上传后生成 .work/conversations/{id}/head.glb（>500KB）
- 90度旋转连贯，不是纸片/面具
- jaw_open/blink 驱动可用，无爆炸变形
- 失败时返回 error_code（不是静默降级）

交付格式：
1) 修改文件清单
2) 关键实现说明（按链路）
3) 测试结果（命令 + 结果）
4) 未完成项与阻塞项（如有）