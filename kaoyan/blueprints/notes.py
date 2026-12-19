# -*- coding: utf-8 -*-
"""笔记模块：Markdown 笔记的列表、查看、编辑与置顶。"""

import re

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..db import execute, query
from ..services.search import match_ids, remove as remove_index, sync_note
from ..services.study_timer import track_event
from ..services.subjects import subject_scope
from ..utils import now_str

bp = Blueprint("notes", __name__)


def _get_note(note_id):
    row = query("SELECT * FROM notes WHERE id = ?", (note_id,), one=True)
    return dict(row) if row else None


@bp.route("/notes")
def index():
    subject_slug = request.args.get("subject", "")
    keyword = request.args.get("q", "").strip()

    subject_ids = []
    if subject_slug:
        _, subject_ids = subject_scope(subject_slug)

    ranked_ids = None
    if keyword:
        ranked_ids = match_ids("note", keyword, subject_ids or None, limit=1000)

    note_rows = []
    if ranked_ids != []:
        sql = """SELECT n.*, s.name AS subject_name, s.color AS subject_color, s.slug AS subject_slug,
                        m.title AS material_title
                 FROM notes n LEFT JOIN subjects s ON s.id = n.subject_id
                 LEFT JOIN materials m ON m.id = n.material_id WHERE 1 = 1"""
        args = []
        if subject_ids:
            sql += " AND n.subject_id IN (%s)" % ",".join(["?"] * len(subject_ids))
            args.extend(subject_ids)
        if ranked_ids is not None:
            sql += " AND n.id IN (%s)" % ",".join(["?"] * len(ranked_ids))
            args.extend(ranked_ids)
        sql += " ORDER BY n.is_pinned DESC, n.updated_at DESC, n.id DESC"

        note_rows = [dict(row) for row in query(sql, args)]
        if ranked_ids is not None:
            order = {note_id: index for index, note_id in enumerate(ranked_ids)}
            note_rows.sort(key=lambda note: order.get(note["id"], len(order)))
    for note in note_rows:
        plain = re.sub(r"[#>*`\-]", "", note.get("content") or "").strip()
        note["excerpt"] = plain[:120]

    return render_template("notes.html", page="notes", notes=note_rows,
                           filters={"q": keyword, "subject": subject_slug})


@bp.route("/notes/new")
def new():
    subject_id = request.args.get("subject_id", type=int)
    material_id = request.args.get("material_id", type=int)
    material = query("SELECT id, title FROM materials WHERE id = ?", (material_id,), one=True) \
        if material_id else None
    note = {"id": None, "title": "", "content": "", "subject_id": subject_id,
            "material_id": material_id}
    return render_template("note_edit.html", page="notes", note=note,
                           material=dict(material) if material else None, is_new=True)


@bp.route("/notes/<int:note_id>")
def detail(note_id):
    row = query("""SELECT n.*, s.name AS subject_name, s.color AS subject_color, s.slug AS subject_slug
                   FROM notes n LEFT JOIN subjects s ON s.id = n.subject_id WHERE n.id = ?""",
                (note_id,), one=True)
    if not row:
        abort(404)
    note = dict(row)
    material = query("SELECT id, title FROM materials WHERE id = ?",
                     (note["material_id"],), one=True) if note["material_id"] else None
    return render_template("note_detail.html", page="notes", note=note,
                           material=dict(material) if material else None)


@bp.route("/notes/<int:note_id>/edit")
def edit(note_id):
    note = _get_note(note_id)
    if not note:
        abort(404)
    return render_template("note_edit.html", page="notes", note=note,
                           material=None, is_new=False)


@bp.route("/notes/save", methods=["POST"])
def save():
    note_id = request.form.get("id", type=int)
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "")
    subject_id = request.form.get("subject_id", type=int)
    material_id = request.form.get("material_id", type=int)
    stamp = now_str()

    if not title:
        title = (content.strip().splitlines()[0][:60] if content.strip() else "未命名笔记")

    if note_id:
        execute("""UPDATE notes SET title = ?, content = ?, subject_id = ?, material_id = ?,
                          updated_at = ? WHERE id = ?""",
                (title, content, subject_id, material_id, stamp, note_id))
        sync_note(note_id)
        track_event("note", note_id, title)
        flash("笔记已保存", "success")
        return redirect(url_for("notes.detail", note_id=note_id))

    new_id = execute("""INSERT INTO notes (subject_id, material_id, title, content, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                     (subject_id, material_id, title, content, stamp, stamp))
    sync_note(new_id)
    track_event("note", new_id, title)
    flash("笔记已创建", "success")
    return redirect(url_for("notes.detail", note_id=new_id))


@bp.route("/notes/<int:note_id>/delete", methods=["POST"])
def delete(note_id):
    execute("DELETE FROM notes WHERE id = ?", (note_id,))
    remove_index("note", note_id)
    flash("笔记已删除", "success")
    return redirect(url_for("notes.index"))


@bp.route("/notes/<int:note_id>/pin", methods=["POST"])
def pin(note_id):
    execute("UPDATE notes SET is_pinned = 1 - is_pinned WHERE id = ?", (note_id,))
    return redirect(request.referrer or url_for("notes.index"))
