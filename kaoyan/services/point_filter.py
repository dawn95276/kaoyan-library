# -*- coding: utf-8 -*-
"""知识点抽取的出口规则：不依赖模型自律，统一在这里过滤碎片。

两条链路（知识点导入 / 错题拍照）都走 build 与 normalize：
- 丢弃：选项标记开头的行、引导语开头的行、以冒号结尾的残句、纯公式或没有中文的行、
  长度过短或过长的条目、语义高度重复的条目；
- 被丢弃的内容不会直接消失，而是并入相邻条目的正文（或题干），并记进报告供确认页留痕。
"""

import re
from difflib import SequenceMatcher

MAX_POINTS = 5          # 单次识别最多产出 5 条，宁少勿滥
MIN_TITLE = 4
MAX_TITLE = 60
STRICT_TITLE = 24       # 规则抽取（无大模型时）只收教材级短概念名
CONTENT_LIMIT = 1200    # 合并正文的上限，避免无限膨胀

NUMBER_MARKER = re.compile(
    r"^(?:\d{1,2}\s*[.、)）]|[（(]\s*\d+\s*[）)]|[一二三四五六七八九十]{1,3}\s*、|[①②③④⑤⑥⑦⑧⑨⑩])"
)
OPTION_MARK = re.compile(r"^\s*[（(\[]?\s*[A-Ha-h]\s*[)）\].．、]\s*")
LEAD_IN = re.compile(
    r"^\s*(?:请\s*)?(?:给出|列出|写出|选出|选择|指出|回答|判断下列|下列|以下|如下|下面)"
)
QUESTION_HINT = re.compile(
    r"(?:^|[:：])\s*(?:求|计算|证明|判断|已知|设|若|试|讨论|解|化简)|[？?]|（\s*）|\(\s*\)"
)
SENTENCE_HINT = re.compile(r"[，,；;。]|(?:则|所以|因此|因为|从而)")
COLON_END = re.compile(r"[:：]\s*$")
NOISE = re.compile(r"^[\s\-—_=·.。]+$")
CHINESE = re.compile(r"[\u4e00-\u9fff]")

REASON_OPTION = "选择题选项"
REASON_LEAD_IN = "引导语，不是知识点"
REASON_QUESTION = "题干原句，不是知识点"
REASON_COLON = "以冒号结尾的残句"
REASON_NO_CHINESE = "纯公式或没有中文"
REASON_SHORT = "太短（不足 %d 字）" % MIN_TITLE
REASON_LONG = "太长（超过 %d 字）" % MAX_TITLE
REASON_SENTENCE = "是句子或复述原文，不是概念名"


def _clean(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def _append(content, extra):
    """把被过滤的内容并进正文，已包含则不重复添加。"""
    content = (content or "").strip()
    extra = (extra or "").strip()
    if not extra or extra in content:
        return content
    if not content:
        return extra[:CONTENT_LIMIT]
    return (content + "\n" + extra)[:CONTENT_LIMIT]


def strip_marker(line):
    """去掉 1. / ① / 一、 这类编号前缀。"""
    return NUMBER_MARKER.sub("", _clean(line)).strip()


def drop_reason(title, strict=False):
    """返回不该成为知识点的原因；空字符串表示可以收下。"""
    title = _clean(title)
    if not title:
        return "空条目"
    if OPTION_MARK.match(title):
        return REASON_OPTION
    if LEAD_IN.match(title):
        return REASON_LEAD_IN
    if QUESTION_HINT.search(title):
        return REASON_QUESTION
    if COLON_END.search(title):
        return REASON_COLON
    if not CHINESE.search(title):
        return REASON_NO_CHINESE
    if len(title) < MIN_TITLE:
        return REASON_SHORT
    if len(title) > MAX_TITLE:
        return REASON_LONG
    if strict:
        if len(title) > STRICT_TITLE:
            return REASON_SENTENCE
        if SENTENCE_HINT.search(title):
            return REASON_SENTENCE
    return ""


def similar(left, right):
    """语义高度相似（字符级近似）用于去重。"""
    left, right = _clean(left), _clean(right)
    if not left or not right:
        return False
    if left == right:
        return True
    return SequenceMatcher(None, left, right).ratio() >= 0.85


def _confidence(value):
    if isinstance(value, (int, float)):
        score = float(value)
        return "high" if score >= 0.75 else ("medium" if score >= 0.5 else "low")
    text = _clean(value).lower()
    if text in ("high", "medium", "low"):
        return text
    if text in ("高", "较高", "确定"):
        return "high"
    if text in ("中", "一般"):
        return "medium"
    if text in ("低", "较低", "不确定"):
        return "low"
    return "medium"


def _item(title, content="", confidence="medium", basis="", chapter_hint=""):
    return {"title": _clean(title), "content": (content or "").strip(),
            "confidence": confidence, "basis": _clean(basis),
            "chapter_hint": _clean(chapter_hint)}


def _position(points, target):
    for index, point in enumerate(points):
        if point is target:
            return index + 1
    return 0


def _finalize(items, max_points=MAX_POINTS, no_target_into="识别原文"):
    """统一收口：去重、限量、把被丢弃的内容并进相邻条目，并给出过滤报告。"""
    dropped, merged, kept = [], [], []

    for order, item in enumerate(items):
        item["order"] = order
        item["state"] = "kept"

    for item in items:
        reason = drop_reason(item["title"], strict=item.pop("strict", False))
        if reason:
            item["state"] = "orphan"
            item["reason"] = reason
            continue
        duplicate = next((point for point in kept if similar(point["title"], item["title"])), None)
        if duplicate is not None:
            duplicate["content"] = _append(duplicate["content"], item["content"])
            item["state"] = "merged"
            merged.append({"text": item["title"], "reason": "与第 %d 条语义重复"
                           % _position(kept, duplicate),
                           "into": "第 %d 条正文" % _position(kept, duplicate)})
            continue
        kept.append(item)

    overflow = kept[max_points:]
    kept = kept[:max_points]
    for item in overflow:
        if kept:
            kept[-1]["content"] = _append(kept[-1]["content"], item["content"])
            item["state"] = "merged"
            merged.append({"text": item["title"],
                           "reason": "超出单次 %d 条上限" % max_points,
                           "into": "第 %d 条正文" % _position(kept, kept[-1])})
        else:
            item["state"] = "orphan"
            item["reason"] = "超出单次 %d 条上限" % max_points

    for item in items:
        if item["state"] != "orphan":
            continue
        for line in item.get("lead") or []:
            dropped.append({"text": line, "reason": REASON_LEAD_IN})
        dropped.append({"text": item["title"], "reason": item["reason"]})
        target = None
        for point in kept:
            if point["order"] < item["order"]:
                target = point
        if target is None and kept:
            target = kept[0]
        if target is not None:
            target["content"] = _append(target["content"], item["content"])
            merged.append({"text": item["title"], "reason": item["reason"],
                           "into": "第 %d 条正文" % _position(kept, target)})
        elif no_target_into:
            merged.append({"text": item["title"], "reason": item["reason"],
                           "into": no_target_into})

    for point in kept:
        for key in ("order", "state", "reason", "strict", "lead"):
            point.pop(key, None)
    return {"points": kept, "dropped": dropped, "merged": merged}


def _lines(raw_text):
    lines = []
    for raw in (raw_text or "").replace("\r\n", "\n").split("\n"):
        line = _clean(raw)
        if not line or NOISE.match(line):
            continue
        lines.append(line)
    return lines


def _segment(raw_text):
    """按编号 / 小标题切段；选项行与引导语不单独成段，留给相邻条目。"""
    segments, pending = [], []

    def start(line, kind):
        segments.append({"prefix": pending[:], "head": line, "body": [], "extra": [],
                         "kind": kind})
        del pending[:]

    for line in _lines(raw_text):
        if OPTION_MARK.match(line):
            if segments:
                segments[-1]["extra"].append(line)
            else:
                pending.append(line)
            continue
        if LEAD_IN.match(line):
            pending.append(line)
            continue
        if COLON_END.search(line):
            start(line, "heading")
            continue
        if NUMBER_MARKER.match(line):
            start(line, "marker")
            continue
        if segments:
            segments[-1]["body"].append(line)
        else:
            start(line, "plain")
    if pending:
        if segments:
            segments[-1]["extra"].extend(pending)
        else:
            start(pending[0], "plain")
            segments[-1]["body"].extend(pending[1:])
    return segments


def _compose(segment):
    """小标题取概念名当标题，正文留在 content；普通段落取首行。"""
    head = strip_marker(segment["head"])
    is_heading = segment["kind"] == "heading"
    title = head.rstrip("：: ").strip() if is_heading else head.rstrip("：:。.，,、；;").strip()
    body = segment["body"]
    lines = segment["prefix"] + (body if is_heading else [segment["head"]] + body) \
        + segment["extra"]
    content = "\n".join(lines).strip()
    confidence = "medium" if segment["kind"] in ("heading", "marker") else "low"
    basis = {"heading": "按小标题切分", "marker": "按编号条目切分",
             "plain": "按段落首句"}[segment["kind"]]
    item = _item(title, content, confidence, basis)
    item["strict"] = True      # 规则抽取只收教材级短概念名，避免照抄原文
    item["lead"] = [line for line in segment["prefix"] if line]
    return item


def build(raw_text, max_points=MAX_POINTS, no_target_into="识别原文"):
    """纯文本 → 知识点报告（无大模型时的兜底路径）。"""
    items = [_compose(segment) for segment in _segment(raw_text)]
    return _finalize(items, max_points, no_target_into)


def normalize(items, max_points=MAX_POINTS, no_target_into="识别原文"):
    """模型给出的结构化知识点 → 过滤后的报告（不依赖模型自律）。"""
    cleaned = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        title = _clean(item.get("title"))
        if not title:
            continue
        cleaned.append(_item(title, item.get("content"),
                             _confidence(item.get("confidence")),
                             item.get("basis"), item.get("chapter_hint")))
    return _finalize(cleaned, max_points, no_target_into)
