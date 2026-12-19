# -*- coding: utf-8 -*-
"""总览页：倒计时、今日进度、科目板块、最近资料与待办。"""

from datetime import date

from flask import Blueprint, render_template

from ..db import query
from ..services.materials import fetch_materials
from ..services.review import review_stats
from ..services.study import countdown_info, study_streak, week_minutes
from ..services.subjects import load_settings, subject_overview

bp = Blueprint("dashboard", __name__)


@bp.route("/")
def index():
    tree = subject_overview()
    settings = load_settings()

    total_materials = query("SELECT COUNT(*) AS c FROM materials", one=True)["c"]
    done_materials = query("SELECT COUNT(*) AS c FROM materials WHERE status = 'done'", one=True)["c"]
    total_notes = query("SELECT COUNT(*) AS c FROM notes", one=True)["c"]

    recent_notes = [dict(row) for row in query(
        """SELECT n.*, s.name AS subject_name, s.color AS subject_color
           FROM notes n LEFT JOIN subjects s ON s.id = n.subject_id
           ORDER BY n.updated_at DESC, n.id DESC LIMIT 4""")]

    open_tasks = [dict(row) for row in query(
        """SELECT t.*, s.name AS subject_name, s.color AS subject_color
           FROM tasks t LEFT JOIN subjects s ON s.id = t.subject_id
           WHERE t.is_done = 0
           ORDER BY t.priority DESC, t.due_date IS NULL, t.due_date, t.id LIMIT 5""")]

    logs_today = [dict(row) for row in query(
        """SELECT l.*, s.name AS subject_name, s.color AS subject_color
           FROM study_logs l LEFT JOIN subjects s ON s.id = l.subject_id
           WHERE l.log_date = ? ORDER BY l.id DESC""", (date.today().isoformat(),))]

    return render_template(
        "dashboard.html",
        page="dashboard",
        tree=tree,
        total_materials=total_materials,
        done_materials=done_materials,
        total_notes=total_notes,
        week_minutes=week_minutes(),
        streak=study_streak(),
        recent_materials=fetch_materials(sort="new", limit=5),
        recent_notes=recent_notes,
        open_tasks=open_tasks,
        logs_today=logs_today,
        countdown=countdown_info(settings),
        review=review_stats(),
    )
