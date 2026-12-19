# -*- coding: utf-8 -*-
"""章节体系模块：科目 → 章节 → 小节的增删改与排序。"""

from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)

from ..services.chapters import (add_chapter, chapter_tree, delete_chapter,
                                 get_chapter, leaf_subjects, move_chapter,
                                 update_chapter)
from ..services.subjects import get_subject_by_id
from ..utils import now_str

bp = Blueprint("chapters", __name__)


def _current_subject():
    slug = request.values.get("subject", "")
    leaves = leaf_subjects()
    if not leaves:
        abort(404)
    for subject in leaves:
        if subject["slug"] == slug:
            return subject
    return leaves[0]


def _back(subject):
    return redirect(url_for("chapters.index", subject=subject["slug"]))


@bp.route("/chapters")
def index():
    subject = _current_subject()
    chapters = chapter_tree(subject["id"])
    return render_template("chapters.html", page="chapters",
                           subject=subject,
                           subjects=leaf_subjects(),
                           chapters=chapters,
                           section_total=sum(len(item["sections"]) for item in chapters),
                           usage_total=sum(item["usage"] for item in chapters),
                           updated_at=now_str())


@bp.route("/chapters/add", methods=["POST"])
def add():
    subject = _current_subject()
    name = request.form.get("name", "").strip()
    parent_id = request.form.get("parent_id", type=int)
    if not name:
        flash("章节名称不能为空", "error")
        return _back(subject)
    if len(name) > 40:
        flash("章节名称最多 40 个字", "error")
        return _back(subject)
    chapter_id = add_chapter(subject["id"], name,
                             request.form.get("keywords", "").strip(), parent_id)
    if not chapter_id:
        flash("添加失败：请检查所属科目", "error")
    else:
        flash("已添加%s「%s」" % ("小节" if parent_id else "章节", name), "success")
    return _back(subject)


@bp.route("/chapters/<int:chapter_id>/edit", methods=["POST"])
def edit(chapter_id):
    chapter = get_chapter(chapter_id)
    if not chapter:
        abort(404)
    subject = _subject_or_404(chapter["subject_id"])
    name = request.form.get("name", "").strip()
    if not name:
        flash("名称不能为空", "error")
        return _back(subject)
    update_chapter(chapter_id, name[:40], request.form.get("keywords", "").strip())
    flash("章节信息已更新", "success")
    return _back(subject)


@bp.route("/chapters/<int:chapter_id>/delete", methods=["POST"])
def delete(chapter_id):
    chapter = get_chapter(chapter_id)
    if not chapter:
        abort(404)
    subject = _subject_or_404(chapter["subject_id"])
    delete_chapter(chapter_id)
    flash("已删除「%s」，原有关联知识点保留但变为未归类" % chapter["name"], "success")
    return _back(subject)


@bp.route("/chapters/<int:chapter_id>/move", methods=["POST"])
def move(chapter_id):
    chapter = get_chapter(chapter_id)
    if not chapter:
        abort(404)
    subject = _subject_or_404(chapter["subject_id"])
    if not move_chapter(chapter_id, request.form.get("direction", "up")):
        flash("已经到边界，无法继续移动", "error")
    return _back(subject)


def _subject_or_404(subject_id):
    subject = get_subject_by_id(subject_id)
    if not subject:
        abort(404)
    return subject
