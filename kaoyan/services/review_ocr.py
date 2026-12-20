# -*- coding: utf-8 -*-
"""错题图片识别：把照片整理成「题干 / 答案 / 错因」，并给出知识点候选。

优先用视觉大模型做结构化抽取；模型不可用时回落到本地 OCR，再按「答案 / 解析 /
错因」等小标题做规则切分。切分结果只是草稿，用户确认后才入库。
"""

import re

from .knowledge import analyze_items, analyze_text
from .ocr import get_provider, recognize_text
from .ocr.base import OcrError

ANSWER_MARK = re.compile(
    r"^\s*[【\[]?\s*(?:参考)?答案(?:\s*(?:与|及)?\s*解析)?\s*[】\]]?\s*[:：]?\s*")
REASON_MARK = re.compile(
    r"^\s*[【\[]?\s*(?:错因|错误原因|易错点|错因分析|我的错误|踩坑点)\s*[】\]]?\s*[:：]?\s*")


def split_mistake_text(raw):
    """按「答案 / 解析 / 错因」等小标题把纯文本切成三块，切不出来就全塞题干。"""
    raw = (raw or "").replace("\r\n", "\n").strip()
    if not raw:
        return {"question": "", "answer": "", "reason": "", "raw": ""}

    buckets = {"question": [], "answer": [], "reason": []}
    section = "question"
    for line in raw.split("\n"):
        if REASON_MARK.match(line):
            section = "reason"
            line = REASON_MARK.sub("", line)
        elif ANSWER_MARK.match(line):
            section = "answer"
            line = ANSWER_MARK.sub("", line)
        if line.strip() or buckets[section]:
            buckets[section].append(line)

    fields = {key: "\n".join(value).strip() for key, value in buckets.items()}
    if not fields["question"] and fields["answer"]:
        fields["question"], fields["answer"] = fields["answer"], ""
    return dict(fields, raw=raw)


def _from_text(text):
    return split_mistake_text(text)


def _failed(message):
    return {"question": "", "answer": "", "reason": "", "raw": "", "points": [],
            "provider": "", "error": message, "fallback": False}


def recognize_mistake(image_path):
    """返回 {question, answer, reason, raw, points, provider, error, fallback}。"""
    provider = get_provider()
    structured = getattr(provider, "recognize_mistake", None)

    if callable(structured):
        try:
            fields = structured(image_path)
        except OcrError as vision_error:
            local = get_provider("local")
            if not local.status()[0]:
                return _failed("视觉识别失败：%s" % vision_error)
            try:
                text = local.recognize(image_path)
            except OcrError as local_error:
                return _failed("视觉识别失败：%s；本地 OCR 兜底也失败：%s"
                               % (vision_error, local_error))
            result = _from_text(text)
            result.update({
                "provider": local.name,
                "fallback": True,
                "error": "视觉模型不可用（%s），已改用本地 OCR，字段为自动切分，请核对。"
                         % vision_error,
            })
            return result

        raw = (fields.get("raw") or "").strip()
        question = (fields.get("question") or "").strip() or raw
        answer = (fields.get("answer") or "").strip()
        reason = (fields.get("reason") or "").strip()
        if not raw:
            raw = "\n".join(part for part in (question, answer) if part)
        return {"question": question, "answer": answer, "reason": reason, "raw": raw,
                "points": fields.get("points") or [],
                "provider": provider.name, "error": "", "fallback": False}

    text, error, used, _fallback = recognize_text(image_path)
    result = _from_text(text)
    result.update({"points": [], "provider": used.name, "error": error, "fallback": False})
    return result


def knowledge_candidates(question, answer="", subject_id=None, limit=4, stored=None):
    """归纳这道题考的是什么概念（教材级概念名），返回 {points, dropped, merged, source}。

    stored 是识别时视觉模型给出的结构化结果；没有就按出口规则从题干文本里兜底。
    """
    if stored:
        report = analyze_items(stored, subject_id, limit, no_target_into="题干")
        report["source"] = "model"
        return report

    text = "\n".join(part for part in (question, answer) if part)
    if not text.strip():
        return {"points": [], "dropped": [], "merged": [], "source": "rules"}
    report = analyze_text(text, subject_id, limit, no_target_into="题干")
    report["source"] = "rules"
    return report
