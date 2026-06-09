from __future__ import annotations

import re
from collections import Counter
from statistics import median

from wechat_distill.models import ChatMessage

EMOJI_TAG = re.compile(r"\[[^\[\]]{1,12}\]")


def evaluate_human_likeness(messages: list[ChatMessage], skill_text: str) -> dict:
    texts = [m.content.strip() for m in messages if m.content.strip()]
    if not texts:
        return {
            "score": 0,
            "checks": {"data": False},
            "metrics": {},
            "suggestions": ["样本为空，无法评测。"],
        }

    lower = skill_text.lower()
    lens = [len(t) for t in texts]
    total = len(texts)
    short_ratio = _pct(sum(1 for n in lens if n <= 20), total)
    emoji_ratio = _pct(sum(1 for t in texts if EMOJI_TAG.search(t)), total)
    q_ratio = _pct(sum(1 for t in texts if t.endswith(("?", "？"))), total)

    required = {
        "has_section": "微信真人聊天执行规则" in skill_text,
        "has_len_rule": bool(re.search(r"15\s*-\s*60|15~60|短句", skill_text)),
        "has_split_rule": "分条" in skill_text or "拆成" in skill_text,
        "has_anti_ai": "ai腔" in lower or "客服腔" in skill_text or "公告腔" in skill_text,
        "has_followup": "追问" in skill_text or "确认" in skill_text,
        "has_examples": "正例" in skill_text and "反例" in skill_text,
    }

    phrase_hits = _phrase_overlap(texts, skill_text)
    score = 0
    score += 20 if required["has_section"] else 0
    score += 10 if required["has_len_rule"] else 0
    score += 10 if required["has_split_rule"] else 0
    score += 10 if required["has_anti_ai"] else 0
    score += 10 if required["has_followup"] else 0
    score += 10 if required["has_examples"] else 0
    score += min(20, phrase_hits * 2)
    if short_ratio >= 85:
        score += 5
    if emoji_ratio >= 3:
        score += 3
    if q_ratio >= 0.5:
        score += 2

    suggestions: list[str] = []
    if not required["has_split_rule"]:
        suggestions.append("补充“超过2句就分条发送”的明确触发条件。")
    if not required["has_followup"]:
        suggestions.append("补充“信息后以追问/确认收尾”的规则。")
    if phrase_hits < 6:
        suggestions.append("增加聊天原句短例，提升语气拟真度。")
    if short_ratio >= 90 and not required["has_len_rule"]:
        suggestions.append("样本短句占比很高，建议写入明确短句约束。")
    if not suggestions:
        suggestions.append("总体已达高拟真，可继续做A/B回放微调语气词密度。")

    return {
        "score": int(min(100, score)),
        "checks": required,
        "metrics": {
            "total_messages": total,
            "median_len": int(median(lens)),
            "short_ratio_pct": round(short_ratio, 1),
            "emoji_ratio_pct": round(emoji_ratio, 1),
            "question_ratio_pct": round(q_ratio, 1),
            "phrase_overlap_hits": phrase_hits,
        },
        "suggestions": suggestions,
    }


def _pct(n: int, d: int) -> float:
    if d <= 0:
        return 0.0
    return n * 100.0 / d


def _phrase_overlap(texts: list[str], skill_text: str) -> int:
    c = Counter()
    for t in texts:
        s = t.strip()
        if len(s) < 2 or len(s) > 12:
            continue
        if s.startswith("http://") or s.startswith("https://"):
            continue
        c[s] += 1
    top = [p for p, _ in c.most_common(20)]
    return sum(1 for p in top if p and p in skill_text)
