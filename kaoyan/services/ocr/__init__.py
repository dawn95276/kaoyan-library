# -*- coding: utf-8 -*-
"""OCR 工厂：根据本地配置选择识别后端，并暴露可用性状态。"""

from ...local_config import load_local_config
from .base import OcrError
from .local_rapid import LocalOcrProvider
from .vision_llm import VisionLlmProvider

PROVIDERS = {
    "local": LocalOcrProvider,
    "vision": VisionLlmProvider,
}


def current_provider_name():
    return load_local_config().get("ocr", {}).get("provider", "local")


def get_provider(name=None):
    """返回 OCR 实例；vision 需要本地配置里的 base_url / model / api_key。"""
    name = name or current_provider_name()
    if name == "vision":
        return VisionLlmProvider(load_local_config()["vision"])
    return LocalOcrProvider()


def provider_status():
    name = current_provider_name()
    if name == "vision":
        available, message = VisionLlmProvider.status()
    else:
        available, message = LocalOcrProvider.status()
    return {"name": name, "label": PROVIDERS.get(name, LocalOcrProvider).label,
            "available": available, "message": message}


def recognize_text(image_path, provider=None):
    """识别图片文字；视觉模型失败时自动回落本地 OCR。

    返回 (文本, 错误信息, 实际使用的 provider, 是否发生了降级)。
    """
    provider = provider or get_provider()
    try:
        return provider.recognize(image_path), "", provider, False
    except OcrError as exc:
        if provider.name == "vision":
            local = get_provider("local")
            if local.status()[0]:
                try:
                    return local.recognize(image_path), "", local, True
                except OcrError as local_exc:
                    return "", "%s；本地 OCR 兜底也失败：%s" % (exc, local_exc), provider, False
        return "", str(exc), provider, False
