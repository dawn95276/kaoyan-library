# -*- coding: utf-8 -*-
"""学习记录模块：手动记录时长 + 学习计时器（含行为记录与结算）。"""

from datetime import date

from flask import (Blueprint, flash, redirect, render_template, request,
                   url_for)

from ..db import execute, query
from ..services.chapters import leaf_subjects
from ..services.study_timer import (activity_counts, activity_summary,
                                    discard_session, get_pending_session,
                                    list_sessions, session_events,
                                    settle_session, start_session, stop_session,
                                    update_session)
from ..utils import human_minutes, now_str

bp = Blueprint("study", __name__)


def _back(default="/"):
    target = request.form.get("next") or request.referrer or default
    if not target or not target.startswith("/") or target.startswith("//"):
        return default
    return target


@bp.route("/study/log", methods=["POST"])
def log():
    minutes = request.form.get("minutes", type=int) or 0
    if minutes <= 0:
        flash("请填写大于 0 的学习分钟数", "error")
        return redirect(request.referrer or "/")
    execute("""INSERT INTO study_logs (subject_id, minutes, note, log_date, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (request.form.get("subject_id", type=int), minutes,
             request.form.get("note", "").strip(),
             request.form.get("log_date") or date.today().isoformat(), now_str()))
    flash("已记录 %s 学习时间" % human_minutes(minutes), "success")
    return redirect(request.referrer or "/")


# ------------------------------------------------------------------ 学习计时器

@bp.route("/study/timer/start", methods=["POST"])
def timer_start():
    session_id, message = start_session()
    flash(message, "success" if session_id else "error")
    return redirect(_back())


@bp.route("/study/timer/stop", methods=["POST"])
def timer_stop():
    session, message = stop_session()
    flash(message, "success" if session else "error")
    if session:
        return redirect(url_for("study.timer_settle"))
    return redirect(_back())


@bp.route("/study/timer/settle", methods=["GET", "POST"])
def timer_settle():
    pending = get_pending_session()
    if not pending:
        flash("当前没有待结算的学习", "error")
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        if request.form.get("action") == "discard":
            discard_session()
            flash("已放弃本次学习，未写入记录", "success")
            return redirect(url_for("dashboard.index"))
        skip = request.form.get("skip") == "1"
        session, message = settle_session(
            request.form.get("subject_id", type=int),
            request.form.get("note", ""),
            request.form.get("material_id", type=int),
            request.form.get("knowledge_id", type=int),
            skip=skip)
        flash(message, "success" if session else "error")
        return redirect(url_for("study.sessions"))

    events = session_events(pending["id"])
    return render_template(
        "timer_settle.html", page="stats",
        pending=pending, events=events, counts=activity_counts(pending["id"]),
        summary=activity_summary(pending["id"]),
        subjects=leaf_subjects(),
        materials=[dict(row) for row in query(
            """SELECT id, title FROM materials ORDER BY created_at DESC LIMIT 100""")],
        knowledge=[dict(row) for row in query(
            """SELECT id, title FROM knowledge_points ORDER BY id DESC LIMIT 100""")],
    )


@bp.route("/study/timer/discard", methods=["POST"])
def timer_discard():
    ok, message = discard_session()
    flash(message, "success" if ok else "error")
    return redirect(url_for("dashboard.index"))


@bp.route("/study/sessions")
def sessions():
    subject_slug = request.args.get("subject", "")
    date_from = request.args.get("from", "")
    date_to = request.args.get("to", "")
    items, total = list_sessions(subject_slug, date_from, date_to)
    return render_template(
        "sessions.html", page="stats",
        sessions=items, total_minutes=total,
        subjects=leaf_subjects(),
        filters={"subject": subject_slug, "from": date_from, "to": date_to},
    )


@bp.route("/study/sessions/<int:session_id>/update", methods=["POST"])
def session_update(session_id):
    ok, message = update_session(session_id, request.form.get("subject_id", type=int),
                                 request.form.get("note", ""))
    flash(message, "success" if ok else "error")
    return redirect(url_for("study.sessions"))


@bp.route("/study/log/<int:log_id>/delete", methods=["POST"])
def delete(log_id):
    execute("DELETE FROM study_logs WHERE id = ?", (log_id,))
    return redirect(request.referrer or "/stats")
