# -*- coding: utf-8 -*-
"""本地离线 OCR：基于 RapidOCR（ONNXRuntime），首次调用加载模型后常驻内存。"""

from .base import OcrError, OcrProvider


class LocalOcrProvider(OcrProvider):
    name = "local"
    label = "本地 OCR（RapidOCR · 离线）"
    _engine = None

    @classmethod
    def status(cls):
        try:
            import rapidocr_onnxruntime  # noqa: F401
            return True, "RapidOCR 已安装，可离线识别中英文"
        except ImportError:
            return False, "未安装 rapidocr_onnxruntime，可运行 pip install rapidocr_onnxruntime"

    @classmethod
    def _get_engine(cls):
        if cls._engine is None:
            try:
                from rapidocr_onnxruntime import RapidOCR
            except ImportError as exc:
                raise OcrError("本地 OCR 引擎未安装：pip install rapidocr_onnxruntime") from exc
            cls._engine = RapidOCR()
        return cls._engine

    def recognize(self, image_path):
        engine = self._get_engine()
        try:
            output = engine(image_path)
        except Exception as exc:  # 第三方引擎异常类型不统一，统一包成 OcrError
            raise OcrError("本地 OCR 识别失败：%s" % exc) from exc

        # 兼容 1.x 的 (result, elapse) 与新版直接返回 result
        result = output[0] if isinstance(output, tuple) else output
        if not result:
            return ""
        lines = []
        for item in result:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                text = str(item[1]).strip()
                if text:
                    lines.append(text)
        return "\n".join(lines)
