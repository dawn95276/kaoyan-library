# -*- coding: utf-8 -*-
"""待办任务模块：添加、完成切换、筛选与删除。"""

from datetime import date, datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..db import execute, query
from ..services.study_timer import track_event
from ..utils import now_str

bp = Blueprint("tasks", __name__)


@bp.route("/tasks")
def index():
    scope = request.args.get("scope", "open")
    sql = """SELECT t.*, s.name AS subject_name, s.color AS subject_color
             FROM tasks t LEFT JOIN subjects s ON s.id = t.subject_id"""
    if scope == "done":
        sql += " WHERE t.is_done = 1 ORDER BY t.done_at DESC, t.id DESC"
    elif scope == "all":
        sql += " ORDER BY t.is_done ASC, t.priority DESC, t.due_date IS NULL, t.due_date, t.id DESC"
    else:
        sql += " WHERE t.is_done = 0 ORDER BY t.priority DESC, t.due_date IS NULL, t.due_date, t.id DESC"
    task_rows = [dict(row) for row in query(sql)]

    today = date.today().isoformat()
    for task in task_rows:
        task["overdue"] = bool(task["due_date"] and not task["is_done"] and task["due_date"] < today)
        task["due_label"] = ""
        if task["due_date"]:
            if task["due_date"] == today:
                task["due_label"] = "今天"
            else:
                try:
                    due = datetime.strptime(task["due_date"], "%Y-%m-%d").date()
                    task["due_label"] = "%d月%d日" % (due.month, due.day)
                except ValueError:
                    task["due_label"] = task["due_date"]

    counts = query("""SELECT SUM(CASE WHEN is_done = 0 THEN 1 ELSE 0 END) AS open,
                             SUM(CASE WHEN is_done = 1 THEN 1 ELSE 0 END) AS done
                      FROM tasks""", one=True)
    return render_template("tasks.html", page="tasks", tasks=task_rows, scope=scope,
                           open_count=counts["open"] or 0, done_count=counts["done"] or 0)


@bp.route("/tasks/add", methods=["POST"])
def add():
    title = request.form.get("title", "").strip()
    if not title:
        flash("任务内容不能为空", "error")
        return redirect(url_for("tasks.index"))
    execute("""INSERT INTO tasks (subject_id, title, note, due_date, priority, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (request.form.get("subject_id", type=int), title,
             request.form.get("note", "").strip(),
             request.form.get("due_date") or None,
             request.form.get("priority", type=int) or 1, now_str()))
    flash("任务已添加", "success")
    return redirect(url_for("tasks.index"))


@bp.route("/tasks/<int:task_id>/toggle", methods=["POST"])
def toggle(task_id):
    task = query("SELECT * FROM tasks WHERE id = ?", (task_id,), one=True)
    if not task:
        abort(404)
    done = 0 if task["is_done"] else 1
    execute("UPDATE tasks SET is_done = ?, done_at = ? WHERE id = ?",
            (done, now_str() if done else None, task_id))
    if done:
        track_event("task", task_id, task["title"])
    return redirect(request.referrer or url_for("tasks.index"))


@bp.route("/tasks/<int:task_id>/delete", methods=["POST"])
def delete(task_id):
    execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return redirect(request.referrer or url_for("tasks.index"))
