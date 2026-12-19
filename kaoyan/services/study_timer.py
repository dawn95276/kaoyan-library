# -*- coding: utf-8 -*-
"""学习计时器服务：服务端保存会话，自动记录学习期间的行为，结束后生成可编辑记录。

状态流转：
    running --结束--> pending（待结算） --保存/跳过--> finished
- 同一时间只允许一个 running / pending 会话，避免重叠计时重复累计；
- 结算时写一条 study_logs，沿用现有统计（今日、趋势、热力图、科目分布）；
- 会话行为写入 study_events，用于自动汇总「这次学习中我干了什么」。
"""

from datetime import datetime

from ..db import execute, query
from ..utils import now_str
from .subjects import get_subject_by_id, subject_scope

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
KIND_LABEL = {"material": "资料", "knowledge": "知识点", "note": "笔记", "task": "任务",
              "review": "错题复习"}


def _parse(value):
    try:
        return datetime.strptime(value, TIME_FORMAT)
    except (TypeError, ValueError):
        return None


def _label_time(dt):
    return dt.strftime("%H:%M") if dt else ""


def elapsed_seconds(session):
    start = _parse(session.get("started_at"))
    if not start:
        return 0
    return max(0, int((datetime.now() - start).total_seconds()))


def _decorate(session):
    session = dict(session)
    session["elapsed_seconds"] = elapsed_seconds(session)
    return session


def get_running_session():
    row = query(
        """SELECT ss.*, s.name AS subject_name, s.short_name AS subject_short,
                  s.color AS subject_color, s.slug AS subject_slug
           FROM study_sessions ss LEFT JOIN subjects s ON s.id = ss.subject_id
           WHERE ss.status = 'running' ORDER BY ss.id DESC LIMIT 1""", one=True)
    return _decorate(row) if row else None


def get_pending_session():
    row = query(
        """SELECT ss.*, s.name AS subject_name, s.short_name AS subject_short,
                  s.color AS subject_color, s.slug AS subject_slug
           FROM study_sessions ss LEFT JOIN subjects s ON s.id = ss.subject_id
           WHERE ss.status = 'pending' ORDER BY ss.id DESC LIMIT 1""", one=True)
    return _decorate(row) if row else None


def default_subject():
    """上次结算时记住的科目；没有则为未分类。"""
    row = query("SELECT value FROM settings WHERE key = 'timer_subject_id'", one=True)
    try:
        subject_id = int(row["value"]) if row and row["value"] else None
    except (TypeError, ValueError):
        subject_id = None
    return get_subject_by_id(subject_id) if subject_id else None


def remember_subject(subject_id):
    execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('timer_subject_id', ?)",
            (str(subject_id) if subject_id else ""))


def start_session():
    if get_running_session() or get_pending_session():
        return None, "已有学习在进行或待结算，请先结束并保存"
    subject = default_subject()
    stamp = now_str()
    session_id = execute(
        """INSERT INTO study_sessions (subject_id, started_at, minutes, status, created_at)
           VALUES (?, ?, 0, 'running', ?)""",
        (subject["id"] if subject else None, stamp, stamp))
    return session_id, "已开始学习"


def stop_session():
    """结束计时，进入待结算状态；此时还没有写入学习记录。"""
    session = get_running_session()
    if not session:
        return None, "当前没有进行中的学习"
    start = _parse(session["started_at"]) or datetime.now()
    end = datetime.now()
    minutes = max(1, int(round(max(0, (end - start).total_seconds()) / 60.0)))
    ended_at = end.strftime(TIME_FORMAT)
    execute("""UPDATE study_sessions SET ended_at = ?, minutes = ?, status = 'pending'
               WHERE id = ? AND status = 'running'""", (ended_at, minutes, session["id"]))
    session.update({"ended_at": ended_at, "minutes": minutes, "status": "pending"})
    return session, "本次学习 %d 分钟，确认后写入统计" % minutes


def settle_session(subject_id=None, note="", material_id=None, knowledge_id=None,
                   skip=False):
    """保存待结算会话：写学习记录，可改科目 / 备注 / 关联。skip 表示按未分类保存。"""
    session = get_pending_session()
    if not session:
        return None, "没有待结算的学习"
    subject = None if skip else get_subject_by_id(subject_id)
    note = (note or "").strip()[:500]
    start = _parse(session["started_at"]) or datetime.now()
    end = _parse(session["ended_at"]) or datetime.now()
    log_note = note or "计时学习"
    log_note = "%s（%s–%s）" % (log_note, _label_time(start), _label_time(end))

    log_id = execute("""INSERT INTO study_logs (subject_id, minutes, note, log_date, created_at)
                        VALUES (?, ?, ?, ?, ?)""",
                     (subject["id"] if subject else None, session["minutes"], log_note,
                      start.date().isoformat(), session["ended_at"]))
    execute("""UPDATE study_sessions SET subject_id = ?, note = ?, material_id = ?,
                      knowledge_id = ?, status = 'finished', log_id = ? WHERE id = ?""",
            (subject["id"] if subject else None, note, material_id or None,
             knowledge_id or None, log_id, session["id"]))
    if subject:
        remember_subject(subject["id"])
    session.update({"subject_id": subject["id"] if subject else None, "note": note,
                    "status": "finished", "log_id": log_id})
    return session, "已记录 %d 分钟" % session["minutes"]


def discard_session():
    session = get_running_session() or get_pending_session()
    if not session:
        return False, "当前没有学习会话"
    execute("DELETE FROM study_sessions WHERE id = ?", (session["id"],))
    return True, "已放弃本次学习，未写入学习记录"


# ------------------------------------------------------------------ 行为记录

def track_event(kind, ref_id, label=""):
    """学习期间记录一次访问行为；同一会话同一对象只记一次。"""
    session = get_running_session()
    if not session:
        return
    execute(
        """INSERT OR IGNORE INTO study_events (session_id, kind, ref_id, label, created_at)
           VALUES (?, ?, ?, ?, ?)""",
        (session["id"], kind, int(ref_id or 0), (label or "")[:120], now_str()))


def session_events(session_id):
    return [dict(row) for row in query(
        "SELECT * FROM study_events WHERE session_id = ? ORDER BY id", (session_id,))]


def activity_counts(session_id):
    counts = {"material": 0, "knowledge": 0, "note": 0, "task": 0, "review": 0}
    for row in query("""SELECT kind, COUNT(*) AS c FROM study_events
                        WHERE session_id = ? GROUP BY kind""", (session_id,)):
        if row["kind"] in counts:
            counts[row["kind"]] = row["c"]
    return counts


def activity_summary(session_id):
    """自动生成一句摘要，例如：看了 3 份资料、2 条知识点、写了 1 篇笔记。"""
    counts = activity_counts(session_id)
    parts = []
    if counts["material"]:
        parts.append("看了 %d 份资料" % counts["material"])
    if counts["knowledge"]:
        parts.append("看了 %d 条知识点" % counts["knowledge"])
    if counts["note"]:
        parts.append("写了 %d 篇笔记" % counts["note"])
    if counts["task"]:
        parts.append("完成 %d 个任务" % counts["task"])
    if counts["review"]:
        parts.append("复习了 %d 道错题" % counts["review"])
    return "、".join(parts) if parts else ""


# ------------------------------------------------------------------ 记录查询

def list_sessions(subject_slug="", date_from="", date_to="", limit=200):
    sql = """SELECT ss.*, s.name AS subject_name, s.short_name AS subject_short,
                    s.color AS subject_color, s.slug AS subject_slug,
                    m.title AS material_title, k.title AS knowledge_title
             FROM study_sessions ss
             LEFT JOIN subjects s ON s.id = ss.subject_id
             LEFT JOIN materials m ON m.id = ss.material_id
             LEFT JOIN knowledge_points k ON k.id = ss.knowledge_id
             WHERE ss.status = 'finished'"""
    args = []
    if subject_slug:
        _subject, ids = subject_scope(subject_slug)
        if ids:
            sql += " AND ss.subject_id IN (%s)" % ",".join(["?"] * len(ids))
            args.extend(ids)
        else:
            sql += " AND 1 = 0"
    if date_from:
        sql += " AND substr(ss.started_at, 1, 10) >= ?"
        args.append(date_from)
    if date_to:
        sql += " AND substr(ss.started_at, 1, 10) <= ?"
        args.append(date_to)
    sql += " ORDER BY ss.started_at DESC, ss.id DESC LIMIT ?"
    args.append(limit)
    sessions = [dict(row) for row in query(sql, args)]
    return sessions, sum(row["minutes"] for row in sessions)


def recent_sessions(limit=6):
    return [dict(row) for row in query(
        """SELECT ss.*, s.name AS subject_name, s.short_name AS subject_short,
                  s.color AS subject_color,
                  m.title AS material_title, k.title AS knowledge_title
           FROM study_sessions ss
           LEFT JOIN subjects s ON s.id = ss.subject_id
           LEFT JOIN materials m ON m.id = ss.material_id
           LEFT JOIN knowledge_points k ON k.id = ss.knowledge_id
           WHERE ss.status = 'finished'
           ORDER BY ss.started_at DESC, ss.id DESC LIMIT ?""", (limit,))]


def update_session(session_id, subject_id=None, note=""):
    """事后补录 / 修改学习记录，并同步对应的 study_logs。"""
    session = query("SELECT * FROM study_sessions WHERE id = ? AND status = 'finished'",
                    (session_id,), one=True)
    if not session:
        return False, "学习记录不存在"
    subject = get_subject_by_id(subject_id)
    note = (note or "").strip()[:500]
    execute("UPDATE study_sessions SET subject_id = ?, note = ? WHERE id = ?",
            (subject["id"] if subject else None, note, session_id))
    if session["log_id"]:
        log_note = note or "计时学习"
        if session["ended_at"]:
            log_note = "%s（%s–%s）" % (
                log_note,
                _label_time(_parse(session["started_at"])),
                _label_time(_parse(session["ended_at"])))
        execute("UPDATE study_logs SET subject_id = ?, note = ? WHERE id = ?",
                (subject["id"] if subject else None, log_note, session["log_id"]))
    if subject:
        remember_subject(subject["id"])
    return True, "学习记录已更新"
