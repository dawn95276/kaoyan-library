# -*- coding: utf-8 -*-
"""OCR 工厂：根据本地配置选择识别后端，并暴露可用性状态。"""

from ...local_config import load_local_config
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
