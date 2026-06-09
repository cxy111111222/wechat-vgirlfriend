#!/usr/bin/env python3
"""Verify GPT-SoVITS voice stack."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.services.tts_service import gpt_sovits_status
from api.services import gpt_sovits_client


def main() -> int:
    print(json.dumps(gpt_sovits_status(), indent=2, ensure_ascii=False))
    ok, err = gpt_sovits_client.check_available()
    if not ok:
        print(f"\nGPT-SoVITS not reachable: {err}")
        print("Start: .\\scripts\\start_gpt_sovits.ps1")
        return 1
    sample = next(ROOT.glob(".work/conversations/*/input/voice_ref.*"), None)
    if sample:
        wav, err2 = gpt_sovits_client.synthesize_wav("你好，这是语音测试。", sample)
        print(f"smoke synth: {'OK' if wav else err2}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
