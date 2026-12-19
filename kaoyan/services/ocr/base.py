# -*- coding: utf-8 -*-
"""OCR 提供者接口：本地引擎与视觉大模型都实现同一套方法。"""


class OcrError(Exception):
    """识别失败（引擎缺失、网络错误、模型不支持图片等）。"""


class OcrProvider:
    name = "base"
    label = "未配置"

    def recognize(self, image_path):
        """返回图片中的纯文本；失败时抛出 OcrError。"""
        raise NotImplementedError

    @classmethod
    def status(cls):
        """返回 (是否可用, 说明)。"""
        return False, "未实现"
