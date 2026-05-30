# 头发资产库

Avatar Studio 的头发与场景道具库（`assets/library/`）分开管理。

## 用法

1. 将发型 **GLB/GLTF** 放到本目录，例如 `short_01.glb`
2. 在 `manifest.json` 的 `assets` 中登记（可选）
3. 重新上传正面照生成头像，管线会自动缩放并绑定到头顶

## 推荐来源（CC0 / 可商用）

- [Poly Haven](https://polyhaven.com/models) — 搜索 hair / head（如有）
- [Sketchfab](https://sketchfab.com) — 筛选 Downloadable + CC0
- [Kenney](https://kenney.nl/assets) — 部分角色包含发型

## 模型要求

- 格式：`.glb` 优先
- 朝向：大致 Y-up，发型罩在头顶（脚本会按头围自动缩放）
- 面数：建议 &lt; 30k 三角面
- 材质：Principled / 基础 PBR，避免仅 Cycles 节点

## 当前状态

已内置（来源 [KurtKUT/MODEL3D](https://github.com/KurtKUT/MODEL3D)）：

| 文件 | 风格 |
|------|------|
| `short_01.glb` | 短发（TestWebALL 最短款） |
| `long_01.glb` | 长发（ForWebNewA） |

重新下载：`powershell -ExecutionPolicy Bypass -File scripts/download_hair_assets.ps1`

未找到资产时，管线使用内置 **哑光发盖**。
