from __future__ import annotations

import re
from collections import Counter
from statistics import median

from wechat_distill.models import ChatMessage

EMOJI_TAG = re.compile(r"\[([^\[\]]{1,12})\]")


def build_style_profile(messages: list[ChatMessage]) -> str:
    texts = [m.content.strip() for m in messages if m.content.strip()]
    if not texts:
        return "- 无可用文本样本"

    lens = [len(t) for t in texts]
    total = len(texts)
    short_ratio = _ratio(sum(1 for n in lens if n <= 20), total)
    long_ratio = _ratio(sum(1 for n in lens if n >= 60), total)
    q_ratio = _ratio(sum(1 for t in texts if t.endswith(("?", "？"))), total)

    emoji_counter = Counter()
    for t in texts:
        for tag in EMOJI_TAG.findall(t):
            emoji_counter[tag] += 1
    top_emoji = [f"[{k}]" for k, _ in emoji_counter.most_common(6)]

    phrase_counter = Counter()
    for t in texts:
        if len(t) > 18:
            continue
        if EMOJI_TAG.fullmatch(t):
            continue
        if t.startswith("http://") or t.startswith("https://"):
            continue
        phrase_counter[t] += 1
    top_phrases = [p for p, _ in phrase_counter.most_common(10)]

    lines = [
        f"- 样本条数: {total}",
        f"- 字数分布: 中位数 {int(median(lens))} 字；<=20 字 {short_ratio}；>=60 字 {long_ratio}",
        f"- 句尾问句比例: {q_ratio}",
        f"- 高频表情: {', '.join(top_emoji) if top_emoji else '无明显高频'}",
        f"- 高频短句样本: {' | '.join(top_phrases) if top_phrases else '无'}",
        "- 写作约束: 规则应尽量贴近上述统计，不要写与分布冲突的绝对化口径。",
    ]
    return "\n".join(lines)


def _ratio(n: int, d: int) -> str:
    if d <= 0:
        return "0.0%"
    return f"{(n * 100.0 / d):.1f}%"
