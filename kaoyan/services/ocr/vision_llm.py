# -*- coding: utf-8 -*-
"""视觉大模型 OCR 适配器（OpenAI 兼容接口）。

默认不启用：只有当用户在设置里把识别后端切换为 vision、并在本地配置里
填入具备读图能力的模型与 key 后才会调用。文本模型（如 deepseek-chat）
不支持读图，会返回错误，此时仍应使用本地 OCR。
"""

import base64
import json
import mimetypes
import os
import urllib.error
import urllib.request

from .base import OcrError, OcrProvider
from .prompts import (KNOWLEDGE_POINTS_PROMPT, MISTAKE_PROMPT, TRANSCRIBE_PROMPT)


class VisionLlmProvider(OcrProvider):
    name = "vision"
    label = "视觉大模型（OpenAI 兼容）"

    def __init__(self, config):
        self.base_url = (config.get("base_url") or "").rstrip("/")
        self.model = config.get("model") or ""
        self.api_key = config.get("api_key") or ""

    @classmethod
    def status(cls):
        from ...local_config import load_local_config
        config = load_local_config()["vision"]
        if not config.get("api_key"):
            return False, "未填写视觉模型 API Key"
        if not config.get("base_url") or not config.get("model"):
            return False, "缺少 base_url 或 model 配置"
        return True, "已配置 %s（需确认该模型支持读图）" % config.get("model")

    def _chat(self, prompt, image_path):
        if not self.api_key:
            raise OcrError("未配置视觉模型 API Key")
        if not self.base_url or not self.model:
            raise OcrError("视觉模型 base_url / model 未配置")

        mime = mimetypes.guess_type(image_path)[0] or "image/png"
        with open(image_path, "rb") as handle:
            encoded = base64.b64encode(handle.read()).decode("ascii")

        payload = {
            "model": self.model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % (mime, encoded)}},
                ],
            }],
            "temperature": 0,
        }
        request = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self.api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise OcrError("视觉模型返回 %s：%s" % (exc.code, detail)) from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise OcrError("调用视觉模型失败：%s" % exc) from exc

        try:
            return (data["choices"][0]["message"]["content"] or "").strip()
        except (KeyError, IndexError) as exc:
            raise OcrError("视觉模型返回格式异常") from exc

    def recognize(self, image_path):
        return self._chat(TRANSCRIBE_PROMPT, image_path)

    def recognize_points(self, image_path):
        """结构化抽取知识点：返回 {points, raw}，points 为 [{title, content, ...}]。"""
        data = _load_json(self._chat(KNOWLEDGE_POINTS_PROMPT, image_path))
        if not isinstance(data, dict):
            raise OcrError("视觉模型没有返回结构化结果")
        points = _clean_points(data.get("points"))
        raw = str(data.get("raw") or "").strip()
        if not points and not raw:
            raise OcrError("视觉模型没有返回知识点内容")
        return {"points": points, "raw": raw}

    def recognize_mistake(self, image_path):
        """结构化识别错题：返回 {question, answer, reason, points, raw}。"""
        text = self._chat(MISTAKE_PROMPT, image_path)
        data = _load_json(text)
        if not isinstance(data, dict):
            raise OcrError("视觉模型没有返回结构化结果")
        fields = {key: str(data.get(key) or "").strip()
                  for key in ("question", "answer", "reason", "raw")}
        if not fields["question"] and not fields["raw"]:
            raise OcrError("视觉模型没有返回题干内容")
        fields["points"] = _clean_points(data.get("points"))
        return fields


def _clean_points(items):
    """只保留结构合法的知识点，其余交给 point_filter 统一过滤。"""
    points = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        points.append({
            "title": title,
            "content": str(item.get("content") or "").strip(),
            "confidence": item.get("confidence"),
            "basis": str(item.get("basis") or "").strip(),
            "chapter_hint": str(item.get("chapter_hint") or "").strip(),
        })
    return points



def _load_json(text):
    """从模型输出里取出 JSON（容忍 ```json 包裹与前后废话）。"""
    if not text:
        return None
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("```")[1] if "```" in cleaned[3:] else cleaned[3:]
        cleaned = cleaned.lstrip("json").strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(cleaned[start:end + 1])
    except ValueError:
        return None
