"""Avatar Studio database tests."""

import uuid

from api.services import studio_db
from api.services.performance_builder import build_performance, infer_gestures


def test_migrate_and_create_conversation():
    studio_db.migrate()
    conv = studio_db.get_or_create_primary_conversation()
    assert conv["id"]
    assert conv["avatar_status"] in ("none", "ready", "queued", "running", "failed")
    assert conv["channel"] in ("mixed", "wechat", "web")
    listed = studio_db.list_conversations()
    assert len(listed) == 1
    assert listed[0]["id"] == conv["id"]


def test_wechat_binds_to_primary():
    studio_db.migrate()
    primary = studio_db.get_or_create_primary_conversation()
    wx_key = "agent:main:openclaw-weixin:test@im.wechat"
    bound = studio_db.ensure_conversation_for_session_key(wx_key)
    assert bound["id"] == primary["id"]
    assert bound["openclaw_session_key"] == wx_key
    assert bound["channel"] == "mixed"
    assert len(studio_db.list_conversations()) == 1


def test_messages_and_dedup():
    studio_db.migrate()
    conv = studio_db.get_or_create_primary_conversation()
    cid = conv["id"]
    ext = f"wx_test_{uuid.uuid4().hex}"
    m1 = studio_db.insert_message(
        conversation_id=cid,
        role="user",
        content="你好",
        channel="wechat",
        external_id=ext,
    )
    m2 = studio_db.insert_message(
        conversation_id=cid,
        role="user",
        content="你好",
        channel="wechat",
        external_id=ext,
    )
    assert m1 and m2 and m1["id"] == m2["id"]
    msgs = [m for m in studio_db.list_messages(cid) if m.get("external_id") == ext]
    assert len(msgs) == 1


def test_performance_gestures():
    emotion, gestures = infer_gestures("你好", "你好呀")
    assert emotion == "happy"
    assert gestures[0]["clip"] == "nod"
    perf = build_performance(text="回复", user_text="谢谢")
    assert perf["performance"]["emotion"] == "happy"


def test_voice_profile_and_playback_toggle():
    studio_db.migrate()
    conv = studio_db.get_or_create_primary_conversation()
    cid = conv["id"]

    updated = studio_db.update_conversation(cid, voice_play_enabled=False)
    assert updated is not None
    assert updated["voice_play_enabled"] is False

    ref = studio_db.voice_ref_path(cid, ext=".wav")
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_bytes(b"RIFF" + b"\x00" * 12000)
    profile = studio_db.upsert_voice_profile(
        cid,
        backend="gpt_sovits",
        state="ready",
        ref_audio_path=str(ref.resolve()),
        speaker_id="spk_test",
        prompt_text="测试参考音",
        error_code=None,
    )
    assert profile["conversation_id"] == cid
    assert profile["backend"] == "gpt_sovits"
    assert profile["state"] == "ready"
