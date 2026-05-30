# AI 场景 3D — 后续实施清单

> 更新：2026-05-22  
> **状态：Phase 1 预览闭环已打通**；通用 `spawn_prop`、enrich 增量、scene.json 摘要、面数预算、job.log 已实现。

---

## 当前已完成（近期）

| 模块 | 内容 |
|------|------|
| 端到端 | LLM/stub → DSL → Blender → `/files` GLB 预览 |
| 通用场景 | `spawn_prop`（树/石/凳/灯/亭/池/建筑块等）+ 主题 stub |
| enrich | 基于 `v{n-1}/scene.blend` 打开；增量 op；`scene.json` 库存摘要喂给 LLM |
| 增量操作 | `update_environment`、`remove`（按 kind/species/id） |
| 预算 | `max_triangles` 导出前裁剪 |
| 前端 | 示例 prompt、版本缩略图、物体统计、job.log 链接 |
| 测试 | `tests/test_validator.py`（5 项） |

---

## 仍待完善（按优先级）

### P1 — 观感

- Geometry Nodes / `.blend` 花卉与树木模板（替换程序化占位）
- 材质与 HDRI 增强
- `thumb.png` 渲染稳定性（EEVEE 版本差异）

### P2 — enrich / 动画

- enrich 版本 diff UI（本版新增/删除列表）
- `add_particles` 花瓣 bake 导出
- GLB 动画在前端播放控制完善

### P3 — 生产

- Redis Worker 常驻、OSS、PostgreSQL
- 参考图 VL、`place_asset` 资产库
- 黄金集 CI、监控与成本

---

## 推荐下一步（单人）

```
GN 樱花/树模板 → 粒子 bake → OSS/DB → 监控
```

- 架构：[ARCHITECTURE.md](./ARCHITECTURE.md)  
- Avatar Studio：[AVATAR.md](./AVATAR.md)  
- 启动：[README.md](../README.md)
