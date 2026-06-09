"""GPT-SoVITS client payload tests."""

from pathlib import Path

from api.services.gpt_sovits_client import build_tts_payload


def test_build_tts_payload_v2_fields():
    ref = Path("C:/tmp/voice_ref.wav")
    payload = build_tts_payload("你好", ref, prompt_text="参考文本", lang="zh-CN")
    assert payload["text"] == "你好"
    assert payload["text_lang"] == "zh"
    assert payload["ref_audio_path"] == str(ref.resolve())
    assert payload["prompt_lang"] == "zh"
    assert payload["prompt_text"] == "参考文本"
    assert payload["media_type"] == "wav"
    assert "speaker_id" not in payload
