#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Jarvis TTS — 中英双语语音合成

英文 → Piper (JARVIS 英音, jgkawell/jarvis, 22050Hz)
中文 → VITS MeloTTS (vits-melo-tts-zh_en, 44100Hz)

自动检测文本语言并路由到对应引擎
"""

import re
from threading import Event

import numpy as np

from assistants.tts import AssistantTTS

# 中文 Unicode 范围
_CHINESE_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")


def _has_chinese(text: str) -> bool:
    return bool(_CHINESE_RE.search(text))


class JarvisTTS(AssistantTTS):

    def is_available(self) -> bool:
        """至少一个引擎可用即可"""
        from assistants.jarvis import tts_piper
        import tts_vits
        return tts_piper.is_available() or tts_vits.is_available()

    def _select_backend(self, text: str):
        """
        根据文本语言选择引擎：
        - 含中文 → VITS MeloTTS (中文自然度更好)
        - 纯英文 → Piper Jarvis (英音原声)
        """
        if _has_chinese(text):
            import tts_vits
            return tts_vits, "vits"
        else:
            from assistants.jarvis import tts_piper
            return tts_piper, "piper"

    def synthesize(self, text: str, output_path: str = None, **kwargs) -> str | None:
        backend, _ = self._select_backend(text)
        return backend.synthesize(text, output_path=output_path, **kwargs)

    def synthesize_to_array(self, text: str, **kwargs) -> tuple[np.ndarray, int] | None:
        backend, _ = self._select_backend(text)
        return backend.synthesize_to_array(text, **kwargs)

    def synthesize_streaming(self, text: str, stop_event: Event = None,
                             volume: float = 1.5) -> bool:
        backend, _ = self._select_backend(text)
        return backend.synthesize_streaming(
            text, stop_event=stop_event, volume=volume,
        )
