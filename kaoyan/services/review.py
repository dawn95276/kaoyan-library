# -*- coding: utf-8 -*-
"""错题本 + 艾宾浩斯复习队列。

复习间隔固定为 1 / 2 / 4 / 7 / 15 / 30 天，按阶段（stage 0–5）递进：
- 会：进入下一阶段，下次复习时间 = 今天 + 新阶段间隔；
- 模糊：阶段不变，按当前间隔再来一次；
- 不会：回到第一阶段，明天再来。
每次作答都写入 review_logs，同时通过计时器的内容行为记录（study_events）
计入「学习期间做了什么」，但不额外写 study_logs，避免影响已有的时长统计口径。
"""

import json
import os
import uuid
from datetime import date, datetime, timedelta

from ..config import UPLOAD_DIR
from ..db import execute, query
from ..utils import IMAGE_EXT, file_ext, now_str, safe_filename
from .study_timer import track_event
from .subjects import subject_scope

INTERVALS = (1, 2, 4, 7, 15, 30)
RESULT_LABELS = {"known": "会", "fuzzy": "模糊", "unknown": "不会"}
RESULT_ORDER = ("known", "fuzzy", "unknown")

# 错题原图与知识点导入的图片分开存放，沿用 data/uploads 约定
REVIEW_IMAGE_DIR = os.path.join(UPLOAD_DIR, "review")
DATA_ROOT = os.path.dirname(UPLOAD_DIR)
STALE_DRAFT_DAYS = 7


def today_iso():
    return date.today().isoformat()


# ------------------------------------------------------------------ 图片存储

def store_image(storage):
    """保存错题原图，返回 (相对路径, 原始文件名)。格式不合法时抛 ValueError。"""
    original = safe_filename(getattr(storage, "filename", ""), "错题图片")
    if file_ext(original) not in IMAGE_EXT:
        raise ValueError("只支持图片格式（png / jpg / webp / bmp 等）")
    os.makedirs(REVIEW_IMAGE_DIR, exist_ok=True)
    stored = "%s_%s" % (uuid.uuid4().hex[:10], original)
    abs_path = os.path.join(REVIEW_IMAGE_DIR, stored)
    storage.save(abs_path)
    return os.path.relpath(abs_path, DATA_ROOT).replace("\\", "/"), original


def image_abs(rel_path):
    """把库里的相对路径还原成绝对路径；只允许 uploads/review 下的文件。"""
    if not rel_path:
        return None
    root = os.path.realpath(REVIEW_IMAGE_DIR)
    try:
        abs_path = os.path.realpath(os.path.join(DATA_ROOT, rel_path))
        if os.path.commonpath([root, abs_path]) != root:
            return None
    except ValueError:
        return None
    return abs_path


def remove_image(rel_path):
    abs_path = image_abs(rel_path)
    if abs_path and os.path.isfile(abs_path):
        try:
            os.remove(abs_path)
        except OSError:
            pass


# ------------------------------------------------------------ 答案 / 题干附图

ATTACH_QUESTION = "question"
ATTACH_ANSWER = "answer"


def _path_shared(rel_path):
    """同一张图可能被错题原图、草稿、附图同时引用，全部不用了才删文件。"""
    if not rel_path:
        return True
    for sql in ("SELECT COUNT(*) c FROM review_attachments WHERE image_path = ?",
                "SELECT COUNT(*) c FROM review_cards WHERE image_path = ?",
                "SELECT COUNT(*) c FROM review_drafts WHERE image_path = ?"):
        if query(sql, (rel_path,), one=True)["c"]:
            return True
    return False


def _owner_sql(card_id=None, draft_id=None, token=None, slot=None):
    sql = "card_id IS ? AND draft_id IS ? AND token IS ?"
    args = [card_id, draft_id, token]
    if slot:
        sql += " AND slot = ?"
        args.append(slot)
    return sql, tuple(args)


def attachments_of(card_id=None, draft_id=None, token=None, slot=None):
    sql, args = _owner_sql(card_id, draft_id, token, slot)
    return [dict(row) for row in query(
        "SELECT id, image_path, slot FROM review_attachments WHERE %s "
        "ORDER BY sort_order, id" % sql, args)]


def attachments_map(card_ids):
    """批量取多道错题的附图（列表页用），按题干 / 答案分组。"""
    if not card_ids:
        return {}
    rows = query("SELECT id, card_id, slot FROM review_attachments "
                 "WHERE card_id IN (%s) ORDER BY sort_order, id"
                 % ",".join(["?"] * len(card_ids)), list(card_ids))
    grouped = {}
    for row in rows:
        bucket = grouped.setdefault(row["card_id"], {ATTACH_QUESTION: [], ATTACH_ANSWER: []})
        bucket.setdefault(row["slot"] or ATTACH_ANSWER, []).append(
            {"id": row["id"], "slot": row["slot"] or ATTACH_ANSWER})
    return grouped


def add_attachment(storage, card_id=None, draft_id=None, token=None, slot=ATTACH_ANSWER):
    """保存一张附图；slot 区分题干 / 答案，不触发 OCR。"""
    if slot not in (ATTACH_QUESTION, ATTACH_ANSWER):
        slot = ATTACH_ANSWER
    rel_path, original = store_image(storage)
    sql, args = _owner_sql(card_id, draft_id, token, slot)
    order = query("SELECT COALESCE(MAX(sort_order), 0) AS n FROM review_attachments "
                  "WHERE %s" % sql, args, one=True)["n"] + 1
    att_id = execute(
        """INSERT INTO review_attachments (card_id, draft_id, token, slot, image_path,
                                           sort_order, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (card_id, draft_id, token, slot, rel_path, order, now_str()))
    return {"id": att_id, "image_path": rel_path, "name": original, "slot": slot}


def delete_attachment(att_id):
    row = query("SELECT image_path FROM review_attachments WHERE id = ?", (att_id,), one=True)
    if not row:
        return False
    execute("DELETE FROM review_attachments WHERE id = ?", (att_id,))
    if not _path_shared(row["image_path"]):
        remove_image(row["image_path"])
    return True


def link_attachments(card_id, draft_id=None, token=None):
    """把暂存附图挂到错题上（保存新题 / 确认草稿时调用）。"""
    if draft_id:
        execute("UPDATE review_attachments SET card_id = ?, draft_id = NULL "
                "WHERE draft_id = ? AND card_id IS NULL", (card_id, draft_id))
    if token:
        execute("UPDATE review_attachments SET card_id = ?, token = NULL "
                "WHERE token = ? AND card_id IS NULL", (card_id, token))


def drop_draft_attachments(draft_id):
    for row in attachments_of(draft_id=draft_id):
        delete_attachment(row["id"])


def purge_attachments(days=STALE_DRAFT_DAYS):
    """清理长期没有保存的暂存附图。"""
    limit = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    for row in query("SELECT id FROM review_attachments "
                     "WHERE card_id IS NULL AND created_at < ?", (limit,)):
        delete_attachment(row["id"])


# ------------------------------------------------------------------ 错题增删改

def add_card(subject_id=None, chapter_id=None, material_id=None, knowledge_id=None,
             question="", answer="", reason="", source="", image_path=None, point_ids=None):
    stamp = now_str()
    card_id = execute(
        """INSERT INTO review_cards (subject_id, chapter_id, material_id, knowledge_id,
                                     question, answer, reason, source, image_path, stage,
                                     interval_days, due_date, review_count, is_archived,
                                     created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 0, 0, ?, ?)""",
        (subject_id or None, chapter_id or None, material_id or None, knowledge_id or None,
         question, answer, reason, source, image_path, INTERVALS[0], today_iso(), stamp, stamp),
    )
    if point_ids:
        set_card_points(card_id, point_ids)
    return card_id


def update_card(card_id, subject_id=None, chapter_id=None, material_id=None,
                knowledge_id=None, question="", answer="", reason="", source="",
                point_ids=None):
    execute(
        """UPDATE review_cards SET subject_id = ?, chapter_id = ?, material_id = ?,
                  knowledge_id = ?, question = ?, answer = ?, reason = ?, source = ?,
                  updated_at = ? WHERE id = ?""",
        (subject_id or None, chapter_id or None, material_id or None, knowledge_id or None,
         question, answer, reason, source, now_str(), card_id),
    )
    if point_ids is not None:
        set_card_points(card_id, point_ids)


def delete_card(card_id):
    card = query("SELECT image_path FROM review_cards WHERE id = ?", (card_id,), one=True)
    attachments = attachments_of(card_id=card_id)
    execute("DELETE FROM review_attachments WHERE card_id = ?", (card_id,))
    execute("DELETE FROM review_cards WHERE id = ?", (card_id,))
    for item in attachments:
        if not _path_shared(item["image_path"]):
            remove_image(item["image_path"])
    if card and card["image_path"] and not _path_shared(card["image_path"]):
        remove_image(card["image_path"])


def get_card(card_id):
    row = query("""SELECT rc.*, s.name AS subject_name, s.color AS subject_color,
                          s.slug AS subject_slug, c.name AS chapter_name,
                          m.title AS material_title, k.title AS knowledge_title
                   FROM review_cards rc
                   LEFT JOIN subjects s ON s.id = rc.subject_id
                   LEFT JOIN chapters c ON c.id = rc.chapter_id
                   LEFT JOIN materials m ON m.id = rc.material_id
                   LEFT JOIN knowledge_points k ON k.id = rc.knowledge_id
                   WHERE rc.id = ?""", (card_id,), one=True)
    return dict(row) if row else None


def archive_card(card_id, archived=True):
    execute("UPDATE review_cards SET is_archived = ?, updated_at = ? WHERE id = ?",
            (1 if archived else 0, now_str(), card_id))


# ------------------------------------------------------------ 错题 ↔ 知识点

def set_card_points(card_id, point_ids):
    """整体覆盖错题的知识点关联；knowledge_id 同步为主关联（第一个），兼容旧字段。"""
    seen = []
    for point_id in point_ids or []:
        if point_id and point_id not in seen:
            seen.append(point_id)
    execute("DELETE FROM review_card_points WHERE card_id = ?", (card_id,))
    stamp = now_str()
    for point_id in seen:
        execute("""INSERT OR IGNORE INTO review_card_points (card_id, point_id, created_at)
                   VALUES (?, ?, ?)""", (card_id, point_id, stamp))
    execute("UPDATE review_cards SET knowledge_id = ? WHERE id = ?",
            (seen[0] if seen else None, card_id))


def card_points(card_id):
    return [dict(row) for row in query(
        """SELECT k.id, k.title, k.subject_id, s.name AS subject_name
           FROM review_card_points cp
           JOIN knowledge_points k ON k.id = cp.point_id
           LEFT JOIN subjects s ON s.id = k.subject_id
           WHERE cp.card_id = ? ORDER BY cp.created_at, k.id""", (card_id,))]


def cards_for_point(point_id, limit=50):
    rows = [dict(row) for row in query(
        """SELECT rc.id, rc.question, rc.due_date, rc.stage, rc.is_archived,
                  rc.review_count
           FROM review_card_points cp
           JOIN review_cards rc ON rc.id = cp.card_id
           WHERE cp.point_id = ?
           ORDER BY rc.is_archived, rc.due_date, rc.id LIMIT ?""", (point_id, limit))]
    return _decorate(rows)


def next_schedule(stage, result):
    """按作答结果返回 (新阶段, 新间隔天数)。"""
    stage = max(0, min(int(stage or 0), len(INTERVALS) - 1))
    if result == "known":
        stage = min(stage + 1, len(INTERVALS) - 1)
    elif result == "unknown":
        stage = 0
    return stage, INTERVALS[stage]


# -------------------------------------------------------------------- 队列

def due_count(point_id=None):
    sql = """SELECT COUNT(*) AS c FROM review_cards rc
             WHERE rc.is_archived = 0 AND rc.due_date <= ?"""
    args = [today_iso()]
    if point_id:
        sql += " AND rc.id IN (SELECT card_id FROM review_card_points WHERE point_id = ?)"
        args.append(point_id)
    return query(sql, args, one=True)["c"]


def next_due_card(point_id=None):
    sql = """SELECT * FROM review_cards rc
             WHERE rc.is_archived = 0 AND rc.due_date <= ?"""
    args = [today_iso()]
    if point_id:
        sql += " AND rc.id IN (SELECT card_id FROM review_card_points WHERE point_id = ?)"
        args.append(point_id)
    sql += " ORDER BY rc.due_date, rc.id LIMIT 1"
    row = query(sql, args, one=True)
    return dict(row) if row else None


def list_cards(subject_slug="", keyword="", scope="active", limit=200, point_id=None):
    """scope: active 未归档 / due 今天该复习 / archived 已归档 / all 全部。"""
    sql = """SELECT rc.*, s.name AS subject_name, s.color AS subject_color,
                    c.name AS chapter_name, m.title AS material_title
             FROM review_cards rc
             LEFT JOIN subjects s ON s.id = rc.subject_id
             LEFT JOIN chapters c ON c.id = rc.chapter_id
             LEFT JOIN materials m ON m.id = rc.material_id
             WHERE 1 = 1"""
    args = []
    if point_id:
        sql += " AND rc.id IN (SELECT card_id FROM review_card_points WHERE point_id = ?)"
        args.append(point_id)
    if scope == "due":
        sql += " AND rc.is_archived = 0 AND rc.due_date <= ?"
        args.append(today_iso())
    elif scope == "archived":
        sql += " AND rc.is_archived = 1"
    elif scope != "all":
        sql += " AND rc.is_archived = 0"
    if subject_slug:
        _subject, subject_ids = subject_scope(subject_slug)
        if subject_ids:
            sql += " AND rc.subject_id IN (%s)" % ",".join(["?"] * len(subject_ids))
            args.extend(subject_ids)
        else:
            sql += " AND 1 = 0"
    keyword = (keyword or "").strip()
    if keyword:
        like = "%%%s%%" % keyword
        sql += " AND (rc.question LIKE ? OR rc.answer LIKE ? OR rc.reason LIKE ?)"
        args.extend([like, like, like])
    sql += " ORDER BY rc.due_date, rc.id LIMIT ?"
    args.append(limit)
    return _decorate([dict(row) for row in query(sql, args)])


def _days_between(value):
    try:
        target = datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    return (target - date.today()).days


def _decorate(cards):
    for card in cards:
        delta = _days_between(card.get("due_date"))
        card["due_delta"] = delta
        if delta is None:
            card["due_label"] = "未安排"
        elif delta < 0:
            card["due_label"] = "逾期 %d 天" % abs(delta)
        elif delta == 0:
            card["due_label"] = "今天"
        else:
            card["due_label"] = "%d 天后" % delta
    return cards


# -------------------------------------------------------------------- 复习

def review_card(card_id, result, spent_seconds=0):
    """记录一次作答：更新阶段 / 间隔 / 下次复习时间，并写入复习日志。"""
    card = get_card(card_id)
    if not card:
        return None
    if result not in RESULT_LABELS:
        result = "fuzzy"
    stage, interval = next_schedule(card["stage"], result)
    due = (date.today() + timedelta(days=interval)).isoformat()
    stamp = now_str()
    execute("""UPDATE review_cards SET stage = ?, interval_days = ?, due_date = ?,
                      review_count = review_count + 1, last_reviewed_at = ?, updated_at = ?
               WHERE id = ?""", (stage, interval, due, stamp, stamp, card_id))
    execute("""INSERT INTO review_logs (card_id, result, interval_days, due_date,
                                        spent_seconds, reviewed_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (card_id, result, interval, due, max(0, int(spent_seconds or 0)), stamp))
    # 计时中复习时计入学习行为（不写 study_logs，不影响时长统计口径）
    track_event("review", card_id, (card.get("question") or "")[:60])
    return {"stage": stage, "interval_days": interval, "due_date": due,
            "result": result, "result_label": RESULT_LABELS[result]}


def card_logs(card_id, limit=20):
    return [dict(row) for row in query(
        """SELECT * FROM review_logs WHERE card_id = ?
           ORDER BY reviewed_at DESC, id DESC LIMIT ?""", (card_id, limit))]


# -------------------------------------------------------------------- 统计

def review_stats():
    row = query("""SELECT COUNT(*) AS total,
                          SUM(CASE WHEN is_archived = 0 THEN 1 ELSE 0 END) AS active,
                          SUM(CASE WHEN is_archived = 1 THEN 1 ELSE 0 END) AS archived
                   FROM review_cards""", one=True)
    today = today_iso()
    log_row = query("""SELECT COUNT(*) AS c, COALESCE(SUM(spent_seconds), 0) AS s
                       FROM review_logs WHERE substr(reviewed_at, 1, 10) = ?""",
                    (today,), one=True)
    return {
        "total": row["total"] or 0,
        "active": row["active"] or 0,
        "archived": row["archived"] or 0,
        "due": due_count(),
        "today_reviewed": log_row["c"] or 0,
        "today_seconds": log_row["s"] or 0,
    }


def stage_label(card):
    """把 stage 转成「第 N 阶段 / 间隔 X 天」的展示文案。"""
    stage = max(0, min(int(card.get("stage") or 0), len(INTERVALS) - 1))
    return "第 %d 阶段 · %d 天" % (stage + 1, INTERVALS[stage])


# ------------------------------------------------------ 图片录题的识别草稿

def create_draft(image_path, source_name="", provider="", raw_text="", fields=None,
                 subject_id=None, chapter_id=None, material_id=None, error="", points=None):
    """保存识别草稿（此时还没有写入错题表，等用户确认）。"""
    fields = fields or {}
    return execute(
        """INSERT INTO review_drafts (image_path, source_name, provider, raw_text, question,
                                      answer, reason, source, subject_id, chapter_id,
                                      material_id, points_json, error, status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)""",
        (image_path, source_name, provider, raw_text,
         fields.get("question", ""), fields.get("answer", ""), fields.get("reason", ""),
         fields.get("source", ""), subject_id, chapter_id, material_id,
         json.dumps(points or [], ensure_ascii=False), error, now_str()),
    )


def draft_points(draft):
    """识别时视觉模型给出的知识点候选（已入库前只是草稿）。"""
    try:
        data = json.loads((draft or {}).get("points_json") or "[]")
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def get_draft(draft_id):
    row = query("SELECT * FROM review_drafts WHERE id = ?", (draft_id,), one=True)
    return dict(row) if row else None


def discard_draft(draft_id):
    draft = get_draft(draft_id)
    if not draft:
        return
    drop_draft_attachments(draft_id)
    execute("DELETE FROM review_drafts WHERE id = ?", (draft_id,))
    if draft["image_path"] and not _path_shared(draft["image_path"]):
        remove_image(draft["image_path"])


def confirm_draft(draft_id, payload, point_ids=None):
    """把确认页的内容写成错题；原图直接沿用草稿里的文件。"""
    draft = get_draft(draft_id)
    if not draft:
        return None
    card_id = add_card(
        subject_id=payload.get("subject_id"),
        chapter_id=payload.get("chapter_id"),
        material_id=payload.get("material_id"),
        question=payload.get("question", ""),
        answer=payload.get("answer", ""),
        reason=payload.get("reason", ""),
        source=payload.get("source", ""),
        image_path=draft["image_path"],
        point_ids=point_ids,
    )
    execute("UPDATE review_drafts SET status = 'confirmed' WHERE id = ?", (draft_id,))
    link_attachments(card_id, draft_id=draft_id)
    return card_id


def purge_stale_drafts(days=STALE_DRAFT_DAYS):
    """清理长期没确认的草稿及其图片，避免上传目录越积越多。"""
    rows = [dict(row) for row in query(
        """SELECT id, image_path FROM review_drafts
           WHERE status = 'pending' AND created_at < ?""",
        ((datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S"),))]
    for row in rows:
        discard_draft(row["id"])
    return len(rows)
