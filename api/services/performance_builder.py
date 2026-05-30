"""Build Performance JSON from assistant text (gesture rules from AVATAR.md §7.3)."""

from __future__ import annotations

import re
from typing import Any


def infer_gestures(user_text: str, assistant_text: str) -> tuple[str, list[dict[str, Any]]]:
    u = (user_text or "").strip().lower()
    text = assistant_text or ""

    if re.search(r"你好|hi\b|hello|嗨", u, re.I):
        emotion, gestures = "happy", ["nod", "talk"]
    elif re.search(r"\?|？|吗|什么|怎么|为何|why|how", u):
        emotion, gestures = "thinking", ["think", "talk"]
    elif re.search(r"谢谢|感谢|thanks|thank you", u, re.I):
        emotion, gestures = "happy", ["nod", "talk"]
    elif re.search(r"不行|不要|别|no\b|don't|cannot", u, re.I):
        emotion, gestures = "neutral", ["shake_head", "talk"]
    else:
        emotion, gestures = "neutral", ["talk"]

    at = 0
    out: list[dict[str, Any]] = []
    for i, clip in enumerate(gestures):
        if clip == "talk":
            out.append({"clip": clip, "at_ms": at, "duration_ms": None})
        else:
            dur = 1200 if clip == "nod" else 1000
            out.append({"clip": clip, "at_ms": at, "duration_ms": dur})
            at += dur
    return emotion, out


def build_performance(
    *,
    text: str,
    user_text: str = "",
    lang: str = "zh-CN",
    audio_url: str | None = None,
) -> dict[str, Any]:
    emotion, gestures = infer_gestures(user_text, text)
    perf: dict[str, Any] = {
        "version": "1.0",
        "utterance": {"text": text, "lang": lang},
        "performance": {
            "emotion": emotion,
            "gestures": gestures,
            "lip_sync": {"morph": "jaw_open", "drive": "audio"},
        },
    }
    if audio_url:
        perf["audio"] = {"url": audio_url}
    return perf
