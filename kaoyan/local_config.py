# -*- coding: utf-8 -*-
"""本地配置（OCR / 视觉模型密钥），不写入源码，也不进入版本库。

配置保存在项目根目录的 config.local.json，可用环境变量覆盖密钥。
"""

import json
import os

from .config import BASE_DIR

CONFIG_PATH = os.path.join(BASE_DIR, "config.local.json")

DEFAULT_LOCAL_CONFIG = {
    "ocr": {"provider": "local"},
    "vision": {
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-flash",
        "api_key": "",
    },
}


def _merge(base, override):
    result = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def load_local_config():
    data = DEFAULT_LOCAL_CONFIG
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as handle:
                data = _merge(DEFAULT_LOCAL_CONFIG, json.load(handle))
        except (OSError, ValueError):
            data = DEFAULT_LOCAL_CONFIG
    # 环境变量优先，便于临时替换密钥
    if os.environ.get("KAOYAN_VISION_API_KEY"):
        data = _merge(data, {"vision": {"api_key": os.environ["KAOYAN_VISION_API_KEY"]}})
    return data


def save_local_config(updates):
    data = load_local_config()
    merged = _merge(data, updates)
    with open(CONFIG_PATH, "w", encoding="utf-8") as handle:
        json.dump(merged, handle, ensure_ascii=False, indent=2)
    return merged


def mask_key(key):
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return key[:4] + "*" * (len(key) - 8) + key[-4:]
