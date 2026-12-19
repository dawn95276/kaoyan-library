# -*- coding: utf-8 -*-
"""错题本 + 艾宾浩斯复习队列。

复习间隔固定为 1 / 2 / 4 / 7 / 15 / 30 天，按阶段（stage 0–5）递进：
- 会：进入下一阶段，下次复习时间 = 今天 + 新阶段间隔；
- 模糊：阶段不变，按当前间隔再来一次；
- 不会：回到第一阶段，明天再来。
每次作答都写入 review_logs，同时通过计时器的内容行为记录（study_events）
计入「学习期间做了什么」，但不额外写 study_logs，避免影响已有的时长统计口径。
"""

from datetime import date, datetime, timedelta

from ..db import execute, query
from ..utils import now_str
from .study_timer import track_event
from .subjects import subject_scope

INTERVALS = (1, 2, 4, 7, 15, 30)
RESULT_LABELS = {"known": "会", "fuzzy": "模糊", "unknown": "不会"}
RESULT_ORDER = ("known", "fuzzy", "unknown")


def today_iso():
    return date.today().isoformat()


def next_schedule(stage, result):
    """按作答结果返回 (新阶段, 新间隔天数)。"""
    stage = max(0, min(int(stage or 0), len(INTERVALS) - 1))
    if result == "known":
        stage = min(stage + 1, len(INTERVALS) - 1)
    elif result == "unknown":
        stage = 0
    return stage, INTERVALS[stage]


# ------------------------------------------------------------------ 增删改查

def add_card(subject_id=None, chapter_id=None, material_id=None, knowledge_id=None,
             question="", answer="", reason="", source=""):
    stamp = now_str()
    return execute(
        """INSERT INTO review_cards (subject_id, chapter_id, material_id, knowledge_id,
                                     question, answer, reason, source, stage, interval_days,
                                     due_date, review_count, is_archived, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 0, 0, ?, ?)""",
        (subject_id or None, chapter_id or None, material_id or None, knowledge_id or None,
         question, answer, reason, source, INTERVALS[0], today_iso(), stamp, stamp),
    )


def update_card(card_id, subject_id=None, chapter_id=None, material_id=None,
                knowledge_id=None, question="", answer="", reason="", source=""):
    execute(
        """UPDATE review_cards SET subject_id = ?, chapter_id = ?, material_id = ?,
                  knowledge_id = ?, question = ?, answer = ?, reason = ?, source = ?,
                  updated_at = ? WHERE id = ?""",
        (subject_id or None, chapter_id or None, material_id or None, knowledge_id or None,
         question, answer, reason, source, now_str(), card_id),
    )


def delete_card(card_id):
    execute("DELETE FROM review_cards WHERE id = ?", (card_id,))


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


# -------------------------------------------------------------------- 队列

def due_count():
    return query("""SELECT COUNT(*) AS c FROM review_cards
                    WHERE is_archived = 0 AND due_date <= ?""",
                 (today_iso(),), one=True)["c"]


def next_due_card():
    row = query("""SELECT * FROM review_cards
                   WHERE is_archived = 0 AND due_date <= ?
                   ORDER BY due_date, id LIMIT 1""", (today_iso(),), one=True)
    return dict(row) if row else None


def list_cards(subject_slug="", keyword="", scope="active", limit=200):
    """scope: active 未归档 / due 今天该复习 / archived 已归档 / all 全部。"""
    sql = """SELECT rc.*, s.name AS subject_name, s.color AS subject_color,
                    c.name AS chapter_name, m.title AS material_title
             FROM review_cards rc
             LEFT JOIN subjects s ON s.id = rc.subject_id
             LEFT JOIN chapters c ON c.id = rc.chapter_id
             LEFT JOIN materials m ON m.id = rc.material_id
             WHERE 1 = 1"""
    args = []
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
