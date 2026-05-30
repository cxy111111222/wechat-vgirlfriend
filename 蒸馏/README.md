# 微信聊天记录 → Cursor Skill 蒸馏

将**与某位联系人的微信聊天记录**自动提炼为 [Cursor Agent Skill](https://cursor.com/docs/context/skills)。

## 项目结构

```
wechat_distill/
├── cli.py              # 命令行入口
├── config.py           # 配置加载
├── models.py           # ChatMessage 数据模型
├── pipeline.py         # 过滤 → 分块 → 蒸馏 → 写 Skill
├── runner.py           # init / distill_contact 统一编排
├── extract/
│   ├── base.py         # 数据源路由 (wx4 / pywxdump / 文件)
│   ├── file_source.py  # JSON / TXT 导入
│   ├── pywxdump_source.py  # 微信 3.x
│   └── wx4/            # 微信 4.x（Weixin.exe + xwechat_files）
│       ├── crypto.py   # 内存扫密钥 + SQLCipher 解密
│       └── store.py    # 联系人解析、消息读取
├── process/            # 过滤、分块
├── distill/            # DeepSeek Map-Reduce
└── skill/              # SKILL.md 写出
```

## 环境要求

- Windows 10/11，Python 3.10+
- 微信 **4.x** PC 版已登录（`Weixin.exe`），或 **3.x** + `pywxdump`
- [DeepSeek API Key](https://platform.deepseek.com)

## 安装

```powershell
cd "c:\Users\1\Desktop\蒸馏"
pip install -e .
# 仅微信 3.x 需要：
# pip install -e ".[wechat3]"
```

## 快速开始

```powershell
copy .env.example .env          # 填入 DEEPSEEK_API_KEY
copy config.example.yaml config.yaml

wechat-distill init             # 解密本地库（4.x 自动识别）
wechat-distill list-contacts -k Chen
wechat-distill preview --contact Chen
wechat-distill run --contact Chen
# 一键蒸馏并替换当前 OpenClaw 的 weixin-human-chat
wechat-distill run --contact Chen --deploy --deploy-skill-id weixin-human-chat --restart-gateway
```

输出：`.cursor/skills/chen/SKILL.md`（目录名由联系人自动 slug 化）

## 命令

| 命令 | 说明 |
|------|------|
| `init` | 解密数据库（`--refresh` 强制重新解密） |
| `list-contacts` | 列出联系人（`-k` 关键词筛选） |
| `preview` | 预览过滤后的样本 |
| `run --contact <名>` | 完整蒸馏 |
| `run --deploy` | 蒸馏后自动部署到 OpenClaw（默认替换 `weixin-human-chat`） |
| `from-file <path>` | 从 JSON/TXT 蒸馏，不读微信 |
| `eval --input <path> --skill <SKILL.md>` | 自动评测“真人聊天拟真度”并输出改进建议 |

## 配置要点

| 字段 | 说明 |
|------|------|
| `wechat.backend` | `auto` / `wx4` / `pywxdump` |
| `wechat.contact` | 昵称、备注或 wxid |
| `skill.focus` | `them`（默认）/ `me` / `both` |
| `wechat.max_messages` | 参与蒸馏的上限条数 |
| `wechat.include_private` | 是否包含私聊（默认 true） |
| `wechat.include_group` | 是否包含该联系人在**所有群聊**中的发言（默认 true） |

## 数据流

1. **提取**：4.x 解密后读取私聊表 `Msg_<md5(wxid)>`，并扫描全部群聊表 `Msg_<md5(群id@chatroom)>`，用 `Name2Id` 匹配该联系人的 `real_sender_id`
2. **预处理**：过滤图片/系统消息 → `focus` 筛选 → 按字符分块
3. **蒸馏**：DeepSeek Map（每块笔记）→ Reduce（合并为 SKILL.md）
4. **输出**：`.cursor/skills/<name>/SKILL.md`

导出缓存（可选）：`data/exports/<name>.json`

## 隐私

- 聊天记录会发送至 DeepSeek API
- 密钥仅在本机从微信进程内存读取，不上传

## 许可

MIT
