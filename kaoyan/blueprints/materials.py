# -*- coding: utf-8 -*-
"""资料模块：列表筛选、上传、详情预览、编辑、下载与删除。"""

import os

from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   send_file, url_for)

from ..config import CATEGORIES, DATA_DIR
from ..db import execute, query
from ..services.materials import (create_file_material, create_text_material,
                                  delete_material, fetch_materials, get_material,
                                  mark_viewed, related_materials, set_tags,
                                  tags_of)
from ..services.study_timer import track_event
from ..services.subjects import get_subject_by_id, subject_scope
from ..utils import file_ext, now_str

bp = Blueprint("materials", __name__)


def _safe_next(default="/materials"):
    target = request.form.get("next") or request.args.get("next") or default
    return target if target.startswith("/") and not target.startswith("//") else default


def _all_tags(limit=24):
    return [row["name"] for row in query(
        """SELECT t.name, COUNT(*) AS c FROM tags t JOIN material_tags mt ON mt.tag_id = t.id
           GROUP BY t.name ORDER BY c DESC, t.name LIMIT ?""", (limit,))]


@bp.route("/materials")
def index():
    subject_slug = request.args.get("subject", "")
    current_subject = None
    subject_ids = None
    if subject_slug:
        current_subject, subject_ids = subject_scope(subject_slug)

    filters = {
        "q": request.args.get("q", "").strip(),
        "category": request.args.get("category", ""),
        "status": request.args.get("status", ""),
        "tag": request.args.get("tag", ""),
        "sort": request.args.get("sort", "new"),
    }
    items = fetch_materials(subject_ids, filters["q"], filters["category"],
                            filters["status"], filters["tag"], filters["sort"])
    return render_template("materials.html", page="materials", materials=items,
                           current_subject=current_subject, all_tags=_all_tags(),
                           filters=filters)


@bp.route("/upload", methods=["POST"])
def upload():
    subject = get_subject_by_id(request.form.get("subject_id", type=int) or 0)
    if not subject:
        flash("请先选择资料所属的板块", "error")
        return redirect(_safe_next())

    category = request.form.get("category") or "其他"
    if category not in CATEGORIES:
        category = "其他"
    tags_raw = request.form.get("tags", "")
    description = request.form.get("description", "").strip()
    content_text = request.form.get("content_text", "").strip()
    custom_title = request.form.get("title", "").strip()
    next_url = _safe_next(url_for("subjects.index", slug=subject["slug"]))

    files = [f for f in request.files.getlist("files") if f and f.filename]
    created_ids = []

    for storage in files:
        title = custom_title if (custom_title and len(files) == 1) else \
            os.path.splitext(storage.filename)[0]
        material_id = create_file_material(subject, storage, title, category, description)
        if material_id:
            set_tags(material_id, tags_raw)
            created_ids.append(material_id)

    if not files and content_text:
        first_line = next((line.strip() for line in content_text.splitlines() if line.strip()),
                          "未命名内容")
        material_id = create_text_material(subject, custom_title or first_line[:60],
                                           content_text, category, description)
        set_tags(material_id, tags_raw)
        created_ids.append(material_id)

    if not created_ids:
        flash("没有收到文件或内容，请重新选择", "error")
        return redirect(next_url)

    flash("已保存 %d 份资料到「%s」" % (len(created_ids), subject["name"]), "success")
    if len(created_ids) == 1:
        return redirect(url_for("materials.detail", mid=created_ids[0]))
    return redirect(next_url)


@bp.route("/materials/<int:mid>")
def detail(mid):
    material = get_material(mid)
    if not material:
        abort(404)
    mark_viewed(mid)
    material["view_count"] += 1
    material["last_viewed_at"] = now_str()
    track_event("material", mid, material["title"])

    subject = get_subject_by_id(material["subject_id"])
    parent = get_subject_by_id(subject["parent_id"]) if subject["parent_id"] else None
    material_tags = tags_of(mid)

    text_preview, text_is_md, text_truncated = "", False, False
    if material["file_path"] and material["kind"] == "text" and material["file_size"] <= 3 * 1024 * 1024:
        abs_path = os.path.join(DATA_DIR, material["file_path"])
        if os.path.exists(abs_path):
            with open(abs_path, "r", encoding="utf-8", errors="replace") as handle:
                text_preview = handle.read(300000)
            text_truncated = material["file_size"] > len(text_preview.encode("utf-8"))
        text_is_md = file_ext(material["file_name"]) in ("md", "markdown")

    notes_for_material = [dict(row) for row in query(
        """SELECT id, title, updated_at FROM notes WHERE material_id = ?
           ORDER BY updated_at DESC LIMIT 6""", (mid,))]

    knowledge_points = [dict(row) for row in query(
        """SELECT k.id, k.title, k.chapter_id, k.section_id,
                  c.name AS chapter_name, sec.name AS section_name
           FROM knowledge_points k
           LEFT JOIN chapters c ON c.id = k.chapter_id
           LEFT JOIN chapters sec ON sec.id = k.section_id
           WHERE k.material_id = ? ORDER BY k.id DESC LIMIT 10""", (mid,))]

    return render_template(
        "material_detail.html",
        page="materials",
        material=material,
        material_tags=material_tags,
        subject=subject,
        parent=parent,
        related=related_materials(material["subject_id"], mid),
        notes_for_material=notes_for_material,
        knowledge_points=knowledge_points,
        text_preview=text_preview,
        text_is_md=text_is_md,
        text_truncated=text_truncated,
    )


@bp.route("/materials/<int:mid>/edit", methods=["POST"])
def edit(mid):
    material = query("SELECT * FROM materials WHERE id = ?", (mid,), one=True)
    if not material:
        abort(404)

    title = request.form.get("title", "").strip() or material["title"]
    subject_id = request.form.get("subject_id", type=int) or material["subject_id"]
    category = request.form.get("category") or material["category"]
    status = request.form.get("status", "todo")
    if status not in ("todo", "learning", "done"):
        status = "todo"
    try:
        progress = max(0, min(100, int(request.form.get("progress") or 0)))
    except ValueError:
        progress = 0
    if status == "done":
        progress = 100

    execute("""UPDATE materials SET title = ?, subject_id = ?, category = ?, description = ?,
                      status = ?, progress = ?, updated_at = ? WHERE id = ?""",
            (title, subject_id, category, request.form.get("description", "").strip(),
             status, progress, now_str(), mid))
    set_tags(mid, request.form.get("tags", ""))
    flash("资料信息已更新", "success")
    return redirect(url_for("materials.detail", mid=mid))


@bp.route("/materials/<int:mid>/status", methods=["POST"])
def status(mid):
    value = request.form.get("status", "todo")
    if value not in ("todo", "learning", "done"):
        value = "todo"
    progress = 100 if value == "done" else (50 if value == "learning" else 0)
    if request.form.get("progress"):
        try:
            progress = max(0, min(100, int(request.form["progress"])))
        except ValueError:
            pass
    execute("UPDATE materials SET status = ?, progress = ?, updated_at = ? WHERE id = ?",
            (value, progress, now_str(), mid))
    return redirect(request.referrer or url_for("materials.detail", mid=mid))


@bp.route("/materials/<int:mid>/favorite", methods=["POST"])
def favorite(mid):
    execute("UPDATE materials SET is_favorite = 1 - is_favorite WHERE id = ?", (mid,))
    return redirect(request.referrer or url_for("materials.detail", mid=mid))


@bp.route("/materials/<int:mid>/delete", methods=["POST"])
def delete(mid):
    material = delete_material(mid)
    if not material:
        abort(404)
    flash("资料「%s」已删除" % material["title"], "success")
    return redirect(url_for("materials.index"))


@bp.route("/files/<int:mid>/raw")
def raw(mid):
    material = query("SELECT * FROM materials WHERE id = ?", (mid,), one=True)
    if not material or not material["file_path"]:
        abort(404)
    abs_path = os.path.join(DATA_DIR, material["file_path"])
    if not os.path.exists(abs_path):
        abort(404)
    track_event("material", mid, material["title"])
    return send_file(abs_path, mimetype=material["mime"], conditional=True,
                     download_name=material["file_name"])


@bp.route("/files/<int:mid>/download")
def download(mid):
    material = query("SELECT * FROM materials WHERE id = ?", (mid,), one=True)
    if not material or not material["file_path"]:
        abort(404)
    abs_path = os.path.join(DATA_DIR, material["file_path"])
    if not os.path.exists(abs_path):
        abort(404)
    track_event("material", mid, material["title"])
    return send_file(abs_path, as_attachment=True,
                     download_name=material["file_name"] or "资料")


@bp.route("/files/<int:mid>/open", methods=["POST"])
def open_local(mid):
    material = query("SELECT * FROM materials WHERE id = ?", (mid,), one=True)
    if not material or not material["file_path"]:
        abort(404)
    abs_path = os.path.join(DATA_DIR, material["file_path"])
    if not os.path.exists(abs_path):
        flash("文件已不存在，可能被移动或删除", "error")
        return redirect(request.referrer or url_for("materials.detail", mid=mid))
    try:
        os.startfile(abs_path)  # Windows：用系统默认程序打开
        track_event("material", mid, material["title"])
        flash("已在本机应用中打开，请查看桌面窗口", "success")
    except OSError:
        flash("系统无法打开该文件，请改用下载", "error")
    return redirect(request.referrer or url_for("materials.detail", mid=mid))
