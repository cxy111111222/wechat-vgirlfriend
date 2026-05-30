"""Lip-sync 口型同步模块 - 将文本/语音转换为口型动画"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class Viseme(Enum):
    """口型形状枚举 - 标准 14 个 viseme"""
    SIL = 0    # 静音/休息状态
    PP = 1     # B, P, M - 闭嘴
    FF = 2     # F, V - 咬唇
    TH = 3     # TH - 伸舌
    DD = 4     # D, T - 舌尖抵齿
    KK = 5     # K, G - 舌根抬起
    CH = 6     # CH, J, SH - 圆唇收舌
    SS = 7     # S, Z - 齿间嘶声
    NN = 8     # N - 舌尖抵上颚
    RR = 9     # R - 卷舌
    AA = 10    # AA, AH - 大张嘴
    EH = 11    # EH, AE - 咧嘴
    IH = 12    # IH, IY - 眯眼咧嘴
    OH = 13    # OH - 圆嘴
    UW = 14    # UW, UH - 嘟嘴


# 中文拼音到 viseme 的映射
PINYIN_VEMISE_MAP: Dict[str, Viseme] = {
    # 声母
    'b': Viseme.PP, 'p': Viseme.PP, 'm': Viseme.PP,
    'f': Viseme.FF, 'v': Viseme.FF,
    'd': Viseme.DD, 't': Viseme.DD, 'n': Viseme.NN, 'l': Viseme.NN,
    'g': Viseme.KK, 'k': Viseme.KK, 'h': Viseme.KK,
    'j': Viseme.CH, 'q': Viseme.CH, 'x': Viseme.SS,
    'zh': Viseme.CH, 'ch': Viseme.CH, 'sh': Viseme.CH, 'r': Viseme.RR,
    'z': Viseme.SS, 'c': Viseme.SS, 's': Viseme.SS,
    # 韵母
    'a': Viseme.AA, 'ai': Viseme.AA, 'ao': Viseme.AA, 'an': Viseme.AA, 'ang': Viseme.AA,
    'e': Viseme.EH, 'ei': Viseme.EH, 'en': Viseme.EH, 'eng': Viseme.EH,
    'i': Viseme.IH, 'ia': Viseme.IH, 'ie': Viseme.IH, 'iu': Viseme.IH, 'in': Viseme.IH, 'ing': Viseme.IH,
    'o': Viseme.OH, 'ou': Viseme.OH, 'ong': Viseme.OH,
    'u': Viseme.UW, 'ua': Viseme.UW, 'uo': Viseme.UW, 'ui': Viseme.UW, 'un': Viseme.UW, 'uang': Viseme.UW,
    'v': Viseme.IH, 've': Viseme.IH, 'vn': Viseme.IH,
    'er': Viseme.RR,
}


@dataclass
class PhonemeFrame:
    """音素帧 - 包含时间和 viseme 信息"""
    time: float        # 时间（秒）
    viseme: Viseme     # 口型形状
    weight: float = 1.0  # 权重（0-1）


@dataclass
class LipSyncResult:
    """口型同步结果"""
    frames: List[PhonemeFrame]
    duration: float
    fps: int = 30


class LipSyncEngine:
    """口型同步引擎"""
    
    def __init__(self, fps: int = 30):
        self.fps = fps
        self.phone_duration = 0.08  # 每个音素的默认持续时间（秒）
    
    def text_to_phonemes(self, text: str) -> List[str]:
        """将中文文本转换为音素序列（简化版）"""
        text = text.strip().lower()
        
        # 简单的拼音规则（实际应用中应该使用专业的中文分词和拼音转换库）
        phonemes = []
        
        # 常见中文发音模式
        patterns = [
            (r'zh|ch|sh', lambda m: m.group()),
            (r'[bpmfdtnlgkhjqxyzcsr]', lambda m: m.group()),
            (r'[aeiouv][aiueoangnr]*', lambda m: m.group()),
        ]
        
        # 简化处理：假设输入已经是拼音或简单字符
        for char in text:
            if char.isalpha():
                # 尝试匹配声母+韵母
                matched = False
                for pattern, handler in patterns:
                    match = re.match(pattern, text)
                    if match:
                        phonemes.append(handler(match))
                        text = text[len(match.group()):]
                        matched = True
                        break
                if not matched:
                    phonemes.append(char)
            elif char in '，。！？、':
                phonemes.append('sil')
            elif char in ' \t\n':
                continue
        
        return phonemes
    
    def phoneme_to_viseme(self, phoneme: str) -> Viseme:
        """将音素转换为 viseme"""
        phoneme = phoneme.lower().strip()
        
        if phoneme in {'sil', 'silence', '', ' '}:
            return Viseme.SIL
        
        # 查找拼音映射
        for pinyin, viseme in PINYIN_VEMISE_MAP.items():
            if phoneme.startswith(pinyin):
                return viseme
        
        # 默认返回静音
        return Viseme.SIL
    
    def generate_lipsync(self, text: str, duration: Optional[float] = None) -> LipSyncResult:
        """生成口型同步数据"""
        if not text.strip():
            return LipSyncResult(frames=[], duration=0.0)
        
        # 简化处理：按字符生成口型
        phonemes = list(text)
        frames: List[PhonemeFrame] = []
        
        # 计算每个字符的时间
        char_count = len([c for c in text if c not in ' \t\n，。！？、'])
        if char_count == 0:
            return LipSyncResult(frames=[], duration=0.0)
        
        target_duration = duration or max(0.5, char_count * 0.15)
        char_duration = target_duration / char_count
        
        time = 0.0
        for char in text:
            if char in ' \t\n':
                continue
            
            viseme = self._char_to_viseme(char)
            frames.append(PhonemeFrame(time=time, viseme=viseme, weight=1.0))
            
            if char in '，。！？、':
                time += char_duration * 0.5
            else:
                time += char_duration
        
        return LipSyncResult(
            frames=frames,
            duration=time,
            fps=self.fps
        )
    
    def _char_to_viseme(self, char: str) -> Viseme:
        """将中文字符映射到 viseme（简化版）"""
        # 元音字符
        vowels = {'a', 'e', 'i', 'o', 'u', 'v', '啊', '哦', '呃', '一', '呜', '于'}
        # 闭嘴辅音
        close_mouth = {'b', 'p', 'm', '波', '坡', '摸'}
        # 咬唇音
        lip_bite = {'f', 'v', '佛', '乌'}
        # 舌尖音
        tongue_tip = {'d', 't', 'n', 'l', '得', '特', '呢', '了'}
        # 舌根音
        back_tongue = {'g', 'k', 'h', '哥', '科', '喝'}
        # 卷舌音
        retroflex = {'zh', 'ch', 'sh', 'r', '知', '吃', '诗', '日'}
        # 平舌音
        flat_tongue = {'z', 'c', 's', '资', '呲', '思'}
        
        char_lower = char.lower()
        
        if char_lower in vowels:
            # 根据字符选择合适的元音 viseme
            if char_lower in {'a', '啊'}:
                return Viseme.AA
            elif char_lower in {'e', '呃'}:
                return Viseme.EH
            elif char_lower in {'i', '一'}:
                return Viseme.IH
            elif char_lower in {'o', '哦'}:
                return Viseme.OH
            elif char_lower in {'u', '呜'}:
                return Viseme.UW
            elif char_lower in {'v', '于'}:
                return Viseme.IH
        elif char_lower in close_mouth:
            return Viseme.PP
        elif char_lower in lip_bite:
            return Viseme.FF
        elif char_lower in tongue_tip:
            return Viseme.DD
        elif char_lower in back_tongue:
            return Viseme.KK
        elif char_lower in retroflex:
            return Viseme.CH
        elif char_lower in flat_tongue:
            return Viseme.SS
        
        # 默认：如果是中文字符，使用张嘴状态
        if '\u4e00' <= char <= '\u9fff':
            return Viseme.AA
        
        return Viseme.SIL
    
    def export_to_blender_shape_keys(self, result: LipSyncResult) -> str:
        """导出为 Blender 形状键动画脚本"""
        script_lines = [
            "import bpy",
            "import math",
            "",
            "# Lip-sync animation generated by LipSyncEngine",
            "scene = bpy.context.scene",
            "scene.frame_start = 1",
            f"scene.frame_end = {int(result.duration * result.fps) + 1}",
            "scene.render.fps = 30",
            "",
            "# Get head object",
            "head = bpy.data.objects.get('AvatarHead')",
            "if not head or head.type != 'MESH':",
            "    raise Exception('AvatarHead not found')",
            "",
            "# Ensure shape keys exist",
            "if not head.data.shape_keys:",
            "    head.shape_key_add(name='Basis')",
            "",
            "# Define viseme to shape key mapping",
            "viseme_map = {",
            "    'SIL': 0.0,  # Rest",
            "    'PP': 0.8,   # BPM - mouth closed",
            "    'FF': 0.6,   # FV - lip bite",
            "    'TH': 0.4,   # TH - tongue out",
            "    'DD': 0.5,   # DT - tongue tip",
            "    'KK': 0.3,   # KG - back tongue",
            "    'CH': 0.4,   # CHJSH - rounded",
            "    'SS': 0.5,   # SZ - hiss",
            "    'NN': 0.3,   # N - tongue up",
            "    'RR': 0.4,   # R - rolled",
            "    'AA': 1.0,   # AA - wide open",
            "    'EH': 0.7,   # EH - smile",
            "    'IH': 0.5,   # IH - narrow",
            "    'OH': 0.8,   # OH - rounded",
            "    'UW': 0.6,   # UW - pout",
            "}",
            "",
            "# Create animation data",
            "shape_keys = head.data.shape_keys",
            "if 'jaw_open' not in shape_keys.key_blocks:",
            "    jaw = head.shape_key_add(name='jaw_open')",
            "else:",
            "    jaw = shape_keys.key_blocks['jaw_open']",
            "",
            "# Keyframe animation",
        ]
        
        for frame in result.frames:
            frame_num = int(frame.time * result.fps) + 1
            viseme_name = frame.viseme.name
            weight = self._viseme_to_jaw_weight(frame.viseme)
            
            script_lines.extend([
                f"# Frame {frame_num}: {viseme_name} (time={frame.time:.2f}s)",
                f"jaw.value = {weight}",
                f"jaw.keyframe_insert('value', frame={frame_num})",
            ])
        
        script_lines.append("\nprint('Lip-sync animation applied successfully')")
        
        return '\n'.join(script_lines)
    
    def _viseme_to_jaw_weight(self, viseme: Viseme) -> float:
        """将 viseme 转换为 jaw_open 形状键的权重"""
        # 静音/休息状态
        if viseme == Viseme.SIL:
            return 0.0
        # 闭嘴音
        if viseme in {Viseme.PP}:
            return 0.1
        # 轻微张嘴
        if viseme in {Viseme.FF, Viseme.TH, Viseme.KK, Viseme.NN}:
            return 0.3
        # 中等张嘴
        if viseme in {Viseme.DD, Viseme.CH, Viseme.SS, Viseme.RR, Viseme.IH, Viseme.UW}:
            return 0.5
        # 较大张嘴
        if viseme == Viseme.EH:
            return 0.7
        # 最大张嘴
        if viseme in {Viseme.AA, Viseme.OH}:
            return 1.0
        return 0.5


# 全局实例
_lipsync_engine = LipSyncEngine()


def generate_lipsync(text: str, duration: Optional[float] = None) -> LipSyncResult:
    """便捷函数：生成口型同步数据"""
    return _lipsync_engine.generate_lipsync(text, duration)


def lipsync_to_blender_script(text: str, duration: Optional[float] = None) -> str:
    """便捷函数：生成 Blender 动画脚本"""
    result = _lipsync_engine.generate_lipsync(text, duration)
    return _lipsync_engine.export_to_blender_shape_keys(result)