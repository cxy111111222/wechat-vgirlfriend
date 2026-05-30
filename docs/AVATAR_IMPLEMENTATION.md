# Avatar Studio — 实施细则（实施 AI / 开发）

> **产品需求以 [AVATAR.md](./AVATAR.md) 为准。**  
> 本文件描述「怎么落地」，不重复 PRD 中的业务目标。

---

## 1. 实施分工

| 轨道 | 文档 | 负责范围 |
|------|------|----------|
| 头模型 | [AVATAR_HEAD.md](./AVATAR_HEAD.md) | 上传照 → EMOCA/bust → Blender → `head.glb` |
| 语音 | [AVATAR_VOICE.md](./AVATAR_VOICE.md) | 参考音 → GPT-SoVITS → 消息 mp3 + 播放开关 |

共享文件 `api/config.py`、`api/services/studio_db.py` 仅改各自字段分区，避免同一段逻辑冲突。

---

## 2. 头模型流水线（执行顺序）

```text
POST /api/v1/conversations/{id}/avatar-from-photo
  → api/routes/avatar.py（写 front.jpg、avatar_jobs=queued）
  → worker/tasks.py::run_head_job
       1. face_preprocess.py      → preprocess/aligned.jpg
       2. head_reconstruct.py     → recon/raw_head.obj（EMOCA 优先）
       3. texture_enhance.py      → recon/face_texture.jpg（可选）
       4. run_head_pipeline.py    → out/head.glb（Blender -P）
  → 复制 head.glb 到 .work/conversations/{id}/
  → WS avatar.reload
```

**EMOCA 子进程：** `run_emoca_subprocess.py` → `emoca_infer_cli.py`（`EMOCA_PYTHON` 环境）

**禁止：**

- EMOCA mesh 上 Blender Automatic Weights  
- 失败时静默回退 `sample_head.glb` 且不报错  

---

## 3. 语音流水线（执行顺序）

```text
POST /messages 或 POST /hooks/openclaw/ingest
  → OpenClaw 文本（人设不变）
  → tts_service.synthesize_with_profile
       ├─ voice_profile.ready → GPT-SoVITS POST /tts
       └─ 否则 / 失败 → edge-tts
  → /files/audio/{message_id}.mp3
  → update_message_performance（含 performance_json）
  → WS performance.start / end
```

---

## 4. 环境与脚本

| 步骤 | 命令 |
|------|------|
| FLAME 等资产 | `.\scripts\download_emoca_assets.ps1` |
| EMOCA 权重 | 官方 zip → `models/EMOCA_v2_lr_mse_20/` |
| 验证 EMOCA | `python scripts\verify_emoca.py` |
| GPT-SoVITS 模型 | `.\scripts\download_gpt_sovits_models.ps1` |
| 启动 SoVITS | `.\scripts\start_gpt_sovits.ps1` |
| 验证语音 | `python scripts\verify_voice.py` |
| 启动 Studio | `.\scripts\start-studio.ps1` |

---

## 5. 绑骨与眼部（Phase B 要点）

- 模板：`assets/head/rig_templates/head_rig_v1.blend`（API 启动可 bootstrap）  
- EMOCA 路径：`use_rig_transfer=true`，Append 模板 + Data Transfer  
- `add_eyes: true`：消除 bust/EMOCA 正面眼窝黑洞（见 `run_head_pipeline.py`）  
- 验收：`scripts/validate_head_rig.py`、旋转 90° 头型连贯  

---

## 6. 完成定义（工程）

**头模型 DoD：** 见 [AVATAR_HEAD.md §6](./AVATAR_HEAD.md)

**语音 DoD：** 见 [AVATAR_VOICE.md §8](./AVATAR_VOICE.md)

**产品 AC：** 见 [AVATAR.md §5](./AVATAR.md)

---

## 7. 排障速查

| 现象 | 检查 |
|------|------|
| `EMOCA manifest missing` | `verify_emoca.py`；仅 detail 权重时 CPU 须 `EMOCA_MODEL_STAGE=auto`（代码会选 detail） |
| `emoca_weights_ok: false` | `detail/` 或 `coarse/` 下是否有 ≥1MB 的 `.ckpt` |
| `SERVICE_UNAVAILABLE` 语音 | GPT-SoVITS 是否在 :9880 运行 |
| 网页回复不像人设 | Gateway `chatCompletions.enabled`；`OPENCLAW_MODEL=openclaw` |
| 仍是占位球 | 是否上传新照；`avatar_jobs.error_code`；强刷 GLB 缓存 |
