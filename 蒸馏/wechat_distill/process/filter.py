from __future__ import annotations

import re

from wechat_distill.models import ChatMessage

# 系统/无意义短消息
NOISE = re.compile(
    r"^(你已添加了|以上是打招呼|撤回了一条消息|拍了拍|开启了朋友验证|"
    r"\[动画表情\]|\[图片\]|\[语音\]|\[视频\]|\[文件\]|\[链接\]|\[位置\]|"
    r"微信转账|语音通话|视频通话).*$",
    re.I,
)


def filter_messages(messages: list[ChatMessage]) -> list[ChatMessage]:
    out: list[ChatMessage] = []
    for m in messages:
        text = m.content.strip()
        if len(text) < 2:
            continue
        if NOISE.match(text):
            continue
        out.append(m)
    return out
