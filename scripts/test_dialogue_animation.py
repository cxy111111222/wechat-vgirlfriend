"""测试对话驱动动画功能"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_lipsync():
    """测试口型同步模块"""
    from worker.lip_sync import generate_lipsync, Viseme
    
    print("Testing lip-sync module...")
    
    text = "你好，我是一个AI助手"
    result = generate_lipsync(text)
    
    print(f"  Text: {text}")
    print(f"  Duration: {result.duration:.2f}s")
    print(f"  Frame count: {len(result.frames)}")
    print(f"  First frame: {result.frames[0].viseme.name} at {result.frames[0].time:.2f}s")
    
    # 验证 viseme 分布
    viseme_counts = {}
    for frame in result.frames:
        viseme_counts[frame.viseme.name] = viseme_counts.get(frame.viseme.name, 0) + 1
    
    print(f"  Viseme distribution: {viseme_counts}")
    return True


def test_facial_expressions():
    """测试面部表情模块"""
    from worker.facial_expressions import (
        ExpressionManager,
        ExpressionType,
        set_expression,
        clear_expressions,
        generate_expression_animation,
    )
    
    print("\nTesting facial expressions module...")
    
    # 测试设置表情
    set_expression(ExpressionType.HAPPY, 0.8)
    manager = ExpressionManager()
    manager.set_expression(ExpressionType.HAPPY)
    
    shape_keys = manager.get_current_shape_keys()
    print(f"  Happy expression shape keys:")
    for key, value in shape_keys.items():
        if value != 0:
            print(f"    {key}: {value:.2f}")
    
    # 测试动画生成
    script = generate_expression_animation(2.0)
    print(f"  Animation script length: {len(script)} characters")
    
    clear_expressions()
    return True


def test_dialogue_tracker():
    """测试对话状态追踪器"""
    from worker.dialogue_tracker import (
        DialogueTracker,
        process_dialogue,
        get_dialogue_state,
        export_dialogue_animation,
    )
    
    print("\nTesting dialogue tracker...")
    
    # 模拟对话
    process_dialogue("你好！", is_user=True)
    state = get_dialogue_state()
    print(f"  After user message: state={state['state']}, emotion={state['current_emotion']}")
    
    process_dialogue("你好！我很高兴见到你！😊", is_user=False)
    state = get_dialogue_state()
    print(f"  After assistant message: state={state['state']}, emotion={state['current_emotion']}")
    
    # 测试情感分析
    tracker = DialogueTracker()
    tracker.process_message("我今天非常开心！", is_user=True)
    tracker.process_message("听到你开心我也很高兴！", is_user=False)
    
    # 导出动画
    output_dir = ROOT / "output" / "test_dialogue"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = tracker.export_animation(output_dir)
    print(f"  Animation exported to: {output_file}")
    
    return True


def test_emotion_analysis():
    """测试情感分析器"""
    from worker.dialogue_tracker import EmotionAnalyzer
    
    print("\nTesting emotion analysis...")
    
    test_cases = [
        ("我今天非常开心！", "happy"),
        ("这太令人难过了...", "sad"),
        ("我很生气！", "angry"),
        ("哇，真的吗？太惊讶了！", "surprised"),
        ("我有点害怕...", "fear"),
        ("这个东西好恶心！", "disgust"),
        ("今天天气不错。", "neutral"),
    ]
    
    all_passed = True
    for text, expected in test_cases:
        emotion, confidence = EmotionAnalyzer.analyze_text(text)
        status = "OK" if emotion == expected else "FAIL"
        if emotion != expected:
            all_passed = False
        print(f"  '{text}' -> emotion: {emotion} (expected: {expected}), confidence: {confidence:.2f} [{status}]")
    
    return all_passed


def main():
    """运行所有测试"""
    print("=" * 60)
    print("Testing Dialogue-Driven Animation System")
    print("=" * 60)
    
    tests = [
        ("Lip-sync", test_lipsync),
        ("Facial Expressions", test_facial_expressions),
        ("Emotion Analysis", test_emotion_analysis),
        ("Dialogue Tracker", test_dialogue_tracker),
    ]
    
    passed = 0
    failed = 0
    
    for name, test_func in tests:
        try:
            if test_func():
                print(f"  [PASS] {name}")
                passed += 1
            else:
                print(f"  [FAIL] {name}")
                failed += 1
        except Exception as e:
            print(f"  [ERROR] {name}: {e}")
            failed += 1
    
    print("=" * 60)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 60)
    
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())