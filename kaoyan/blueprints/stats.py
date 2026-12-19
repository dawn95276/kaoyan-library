# -*- coding: utf-8 -*-
"""统计模块：各板块投入、近 14 天趋势、热力图与资料分布。"""

from flask import Blueprint, render_template

from ..db import query
from ..services.study import daily_series, heatmap_data, study_streak, today_minutes
from ..services.study_timer import recent_sessions
from ..services.subjects import material_counts, minutes_by_subject, note_counts, subject_tree

bp = Blueprint("stats", __name__)


@bp.route("/stats")
def index():
    counts = material_counts()
    notes = note_counts()
    minutes = minutes_by_subject()

    subject_rows = []
    for subject in subject_tree():
        ids = [subject["id"]] + [c["id"] for c in subject["children"]]
        total = sum(counts.get(i, {}).get("total", 0) for i in ids)
        done = sum(counts.get(i, {}).get("done", 0) for i in ids)
        subject_rows.append({
            "name": subject["name"],
            "short_name": subject["short_name"],
            "color": subject["color"],
            "slug": subject["slug"],
            "total": total,
            "done": done,
            "notes": sum(notes.get(i, 0) for i in ids),
            "minutes": sum(minutes.get(i, 0) for i in ids),
            "percent": round(done * 100 / total) if total else 0,
        })

    series = daily_series(14)
    peak = max([d["minutes"] for d in series] + [60])

    category_rows = [dict(row) for row in query(
        "SELECT category, COUNT(*) AS c FROM materials GROUP BY category ORDER BY c DESC")]
    category_total = sum(row["c"] for row in category_rows) or 1

    status_rows = {row["status"]: row["c"] for row in query(
        "SELECT status, COUNT(*) AS c FROM materials GROUP BY status")}

    logs = [dict(row) for row in query(
        """SELECT l.*, s.name AS subject_name, s.color AS subject_color
           FROM study_logs l LEFT JOIN subjects s ON s.id = l.subject_id
           ORDER BY l.log_date DESC, l.id DESC LIMIT 30""")]

    total_minutes = sum(row["minutes"] for row in subject_rows)
    return render_template(
        "stats.html", page="stats",
        subject_rows=subject_rows,
        day_series=series, peak=peak,
        heatmap=heatmap_data(13),
        category_rows=category_rows, category_total=category_total,
        status_rows=status_rows,
        logs=logs,
        timer_sessions=recent_sessions(6),
        total_minutes=total_minutes,
        total_materials=sum(row["total"] for row in subject_rows),
        total_notes=sum(row["notes"] for row in subject_rows),
        total_done=sum(row["done"] for row in subject_rows),
        streak=study_streak(),
        today_minutes=today_minutes(),
    )
