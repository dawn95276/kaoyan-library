# -*- coding: utf-8 -*-
"""知识点服务：图片识别结果的抽取、归类建议、草稿与入库。"""

import json
import re

from ..db import execute, query
from ..utils import now_str
from .point_filter import MAX_POINTS, build, normalize
from .search import match_ids, remove as remove_index, sync_knowledge
from .subjects import (children_of, get_subject_by_id, subject_scope,
                       subject_tree)

# 章节 / 小节缓存
def chapter_rows():
    return [dict(row) for row in query(
        "SELECT * FROM chapters ORDER BY subject_id, parent_id IS NOT NULL, sort_order, id")]


def chapter_options():
    """给前端联动下拉用的扁平数据。"""
    return [{"id": row["id"], "subject_id": row["subject_id"],
             "parent_id": row["parent_id"], "name": row["name"]}
            for row in chapter_rows()]


def _match(text, keywords):
    """关键词命中统计：返回 (加权得分, 命中的关键词列表)。"""
    total, hits = 0, []
    for keyword in re.split(r"[,，、\s]+", keywords or ""):
        keyword = keyword.strip()
        if len(keyword) < 2:
            continue
        count = text.count(keyword)
        if not count:
            continue
        total += count * max(2, len(keyword))
        hits.append(keyword)
    return total, hits


def _blank_suggestion(subject_id, basis="没有命中章节关键词，待归类"):
    return {"subject_id": subject_id, "chapter_id": None, "section_id": None, "score": 0,
            "basis": basis, "chapter_name": "", "section_name": "", "unclassified": True}


def classify(text, subject_id=None):
    """按关键词为文本打分，给出 科目 / 章 / 节 建议与匹配依据。

    命中节时同时带上所属章；只命中章（没命中任何节）时落章并标为「待归类」。
    """
    if not text:
        return _blank_suggestion(subject_id, "")

    if subject_id:
        subject = get_subject_by_id(subject_id)
        candidates = []
        if subject:
            candidates = [subject["id"]] + [c["id"] for c in children_of(subject["id"])]
    else:
        candidates = [s["id"] for s in subject_tree() if s["children"]] + \
                     [s["id"] for s in subject_tree() if not s["children"]]

    rows = [row for row in chapter_rows() if row["subject_id"] in candidates]
    chapters = [row for row in rows if not row["parent_id"]]

    best = None
    for chapter in chapters:
        chapter_score, chapter_hits = _match(
            text, "%s,%s" % (chapter["keywords"] or "", chapter["name"]))
        sections = [row for row in rows if row["parent_id"] == chapter["id"]]
        section, section_score, section_hits = None, 0, []
        for item in sections:
            score, hits = _match(text, "%s,%s" % (item["keywords"] or "", item["name"]))
            if score > section_score:
                section, section_score, section_hits = item, score, hits
        total = chapter_score + section_score
        if total <= 0 or (best and total <= best["score"]):
            continue
        if section_score > 0 and section is not None:
            basis = "命中「%s」关键词：%s" % (section["name"], "、".join(section_hits[:4]))
            best = {"subject_id": chapter["subject_id"], "chapter_id": chapter["id"],
                    "section_id": section["id"], "score": total, "basis": basis,
                    "chapter_name": chapter["name"], "section_name": section["name"],
                    "unclassified": False}
        else:
            basis = "只命中章节「%s」（%s），节待归类" % (
                chapter["name"], "、".join(chapter_hits[:4]) or "章节名")
            best = {"subject_id": chapter["subject_id"], "chapter_id": chapter["id"],
                    "section_id": None, "score": total, "basis": basis,
                    "chapter_name": chapter["name"], "section_name": "",
                    "unclassified": True}

    return best or _blank_suggestion(subject_id)


def _chapter_by_hint(hint, subject_id=None):
    """把模型给的章节名对到本地章节；对不上就交给关键词归类。"""
    hint = (hint or "").strip()
    if not hint:
        return None
    rows = chapter_rows()
    if subject_id:
        scope = {subject_id} | {child["id"] for child in children_of(subject_id)}
        rows = [row for row in rows if row["subject_id"] in scope]
    ordered = [row for row in rows if not row["parent_id"]] + \
              [row for row in rows if row["parent_id"]]
    for row in ordered:
        if hint == row["name"] or hint in row["name"] or row["name"] in hint:
            parent = next((item for item in rows if item["id"] == row["parent_id"]), None)
            return {"subject_id": row["subject_id"],
                    "chapter_id": row["parent_id"] or row["id"],
                    "section_id": row["id"] if row["parent_id"] else None,
                    "chapter_name": parent["name"] if parent else row["name"],
                    "section_name": row["name"] if parent else "",
                    "score": 0, "basis": "模型建议：%s" % hint,
                    "unclassified": not row["parent_id"]}
    return None


def _attach_suggestions(points, subject_id=None):
    """补上科目 / 章 / 节建议与匹配依据：模型的章节名优先，其次关键词打分。"""
    for point in points:
        text = " ".join(part for part in (point.get("title"), point.get("content")) if part)
        suggestion = classify(text, subject_id)
        hint = _chapter_by_hint(point.get("chapter_hint"), subject_id)
        picked = hint or suggestion
        point["subject_id"] = picked["subject_id"] or subject_id
        point["chapter_id"] = picked["chapter_id"]
        point["section_id"] = picked["section_id"]
        point["score"] = suggestion["score"]
        point["match_basis"] = ("模型建议：%s" % point["chapter_hint"]) if hint \
            else suggestion["basis"]
        point["unclassified"] = not picked["chapter_id"] or not picked["section_id"]
        point["chapter_name"] = hint["chapter_name"] if hint else suggestion["chapter_name"]
        point["section_name"] = hint["section_name"] if hint else suggestion["section_name"]
    return points


def analyze_text(raw_text, subject_id=None, max_points=MAX_POINTS, no_target_into="识别原文"):
    """纯文本 → {points, dropped, merged}（无大模型时的兜底路径）。"""
    report = build(raw_text, max_points, no_target_into)
    _attach_suggestions(report["points"], subject_id)
    return report


def analyze_items(items, subject_id=None, max_points=MAX_POINTS, no_target_into="识别原文"):
    """模型给出的结构化知识点 → 同样过一遍出口规则。"""
    report = normalize(items, max_points, no_target_into)
    _attach_suggestions(report["points"], subject_id)
    return report


def extract_points(raw_text, subject_id=None, max_points=MAX_POINTS):
    """把 OCR 文本切成若干条知识点，并逐条给出归类建议。"""
    return analyze_text(raw_text, subject_id, max_points)["points"]


def create_draft(image_path, provider, raw_text="", error="", subject_id=None,
                 material_id=None, source_type="image", batch_token=None,
                 page_no=None, page_total=None, source_name=None, points=None):
    """保存一次识别草稿（此时还不会写入知识点表）。

    points 不为空表示视觉模型已给出结构化知识点，仍会过一遍出口规则。
    """
    report = analyze_items(points, subject_id) if points else \
        analyze_text(raw_text, subject_id)
    draft_id = execute(
        """INSERT INTO import_drafts (subject_id, material_id, image_path, raw_text, points_json,
                                      provider, source_type, batch_token, page_no, page_total,
                                      source_name, status, error, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)""",
        (subject_id, material_id, image_path, raw_text,
         json.dumps(report, ensure_ascii=False), provider, source_type, batch_token,
         page_no, page_total, source_name, error, now_str()),
    )
    return draft_id


def get_draft(draft_id):
    row = query("SELECT * FROM import_drafts WHERE id = ?", (draft_id,), one=True)
    return dict(row) if row else None


def refresh_draft(draft_id, raw_text, provider=None):
    """用户修改原始文字后重新抽取。"""
    draft = get_draft(draft_id)
    if not draft:
        return None
    report = analyze_text(raw_text, draft.get("subject_id"))
    execute("""UPDATE import_drafts SET raw_text = ?, points_json = ?, provider = ?,
                      error = '', status = 'pending' WHERE id = ?""",
            (raw_text, json.dumps(report, ensure_ascii=False),
             provider or draft["provider"], draft_id))
    return report["points"]


def draft_bundle(draft):
    """草稿里保存的抽取结果：{points, dropped, merged}；兼容旧的纯列表格式。"""
    try:
        data = json.loads(draft.get("points_json") or "[]")
    except ValueError:
        data = []
    if isinstance(data, dict):
        return {"points": data.get("points") or [],
                "dropped": data.get("dropped") or [],
                "merged": data.get("merged") or []}
    return {"points": data, "dropped": [], "merged": []}


def draft_points(draft):
    return draft_bundle(draft)["points"]


def create_points(items, material_id=None, source="ocr", image_path=None):
    """批量写入知识点（含全文索引同步），返回新建 id 列表。"""
    stamp = now_str()
    created = []
    for point in items:
        title = (point.get("title") or "").strip()
        subject_id = point.get("subject_id")
        if not title or not subject_id:
            continue
        point_id = execute(
            """INSERT INTO knowledge_points (subject_id, chapter_id, section_id, material_id,
                                             title, content, source, image_path, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (subject_id, point.get("chapter_id") or None, point.get("section_id") or None,
             material_id, title, (point.get("content") or "").strip(), source,
             image_path, stamp, stamp),
        )
        sync_knowledge(point_id)
        created.append(point_id)
    return created


def confirm_draft(draft_id, points):
    """把用户在确认页调整后的知识点写入知识库。"""
    draft = get_draft(draft_id)
    if not draft:
        return 0
    created = create_points(
        points, draft.get("material_id") or None,
        "pdf" if draft.get("source_type") == "pdf" else "ocr",
        draft["image_path"],
    )
    if created:
        execute("UPDATE import_drafts SET status = 'confirmed' WHERE id = ?", (draft_id,))
    return len(created)


def update_point(point_id, title, content=None):
    """修改知识点标题 / 正文，并刷新全文索引（改名后旧词不再命中）。"""
    title = (title or "").strip()
    if not title:
        return False
    if content is None:
        execute("UPDATE knowledge_points SET title = ?, updated_at = ? WHERE id = ?",
                (title, now_str(), point_id))
    else:
        execute("UPDATE knowledge_points SET title = ?, content = ?, updated_at = ? WHERE id = ?",
                (title, content, now_str(), point_id))
    sync_knowledge(point_id)
    return True


def list_points(subject_slug="", keyword="", limit=200):
    subject_ids = []
    if subject_slug:
        _, subject_ids = subject_scope(subject_slug)
    keyword = (keyword or "").strip()

    ranked_ids = None
    if keyword:
        ranked_ids = match_ids("knowledge", keyword, subject_ids or None, limit=1000)

    points = []
    if ranked_ids != []:
        sql = """SELECT k.*, s.name AS subject_name, s.color AS subject_color,
                        c.name AS chapter_name, sec.name AS section_name,
                        m.title AS material_title
                 FROM knowledge_points k
                 JOIN subjects s ON s.id = k.subject_id
                 LEFT JOIN chapters c ON c.id = k.chapter_id
                 LEFT JOIN chapters sec ON sec.id = k.section_id
                 LEFT JOIN materials m ON m.id = k.material_id
                 WHERE 1 = 1"""
        args = []
        if subject_ids:
            sql += " AND k.subject_id IN (%s)" % ",".join(["?"] * len(subject_ids))
            args.extend(subject_ids)
        if ranked_ids is not None:
            sql += " AND k.id IN (%s)" % ",".join(["?"] * len(ranked_ids))
            args.extend(ranked_ids)
        sql += " ORDER BY k.created_at DESC, k.id DESC LIMIT ?"
        args.append(limit)
        points = [dict(row) for row in query(sql, args)]
        if ranked_ids is not None:
            order = {point_id: index for index, point_id in enumerate(ranked_ids)}
            points.sort(key=lambda point: order.get(point["id"], len(order)))
    return points


def delete_point(point_id):
    execute("DELETE FROM knowledge_points WHERE id = ?", (point_id,))
    remove_index("knowledge", point_id)


def knowledge_stats():
    total = query("SELECT COUNT(*) AS c FROM knowledge_points", one=True)["c"]
    images = query("SELECT COUNT(DISTINCT image_path) AS c FROM knowledge_points "
                   "WHERE image_path IS NOT NULL", one=True)["c"]
    pending = query("SELECT COUNT(*) AS c FROM import_drafts WHERE status = 'pending'",
                    one=True)["c"]
    return {"total": total, "images": images, "pending": pending}
