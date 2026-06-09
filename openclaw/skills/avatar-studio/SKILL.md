# Avatar Studio — OpenClaw Agent 在回复用户后调用此 Tool

## 何时调用

每次通过微信或网页收到用户消息并生成 **assistant 文字回复** 之后，**必须** POST 一次 ingest，把用户消息、助手回复和 3D 表演 JSON 写入 Avatar Studio。

## HTTP

```http
POST http://127.0.0.1:8000/hooks/openclaw/ingest
Content-Type: application/json
```

## 请求体示例

```json
{
  "conversation_id": "可选，若仅有 openclaw_session_key 可省略",
  "openclaw_session_key": "wechat:wxid_xxx",
  "messages": [
    {
      "role": "user",
      "content": "你好",
      "channel": "wechat",
      "external_id": "wx_msg_123"
    },
    {
      "role": "assistant",
      "content": "你好，有什么可以帮你？",
      "channel": "wechat"
    }
  ],
  "performance": {
    "version": "1.0",
    "utterance": { "text": "你好，有什么可以帮你？", "lang": "zh-CN" },
    "performance": {
      "emotion": "happy",
      "gestures": [
        { "clip": "nod", "at_ms": 0, "duration_ms": 1200 },
        { "clip": "talk", "at_ms": 1200, "duration_ms": null }
      ]
    },
    "audio": { "url": "http://127.0.0.1:8000/files/audio/msg_uuid.mp3" }
  }
}
```

## 手势规则

| 用户说 | gestures | emotion |
|--------|----------|---------|
| 你好 / hi | nod → talk | happy |
| 提问 | think → talk | thinking |
| 谢谢 | nod → talk | happy |
| 不行 / 不要 | shake_head → talk | neutral |
| 普通 | talk | neutral |

## 注意

- Tool 失败 **不得** 阻塞向微信发送文字回复
- `external_id` 用于微信消息去重
- 首次带 `openclaw_session_key` 时会自动创建 Studio 会话
