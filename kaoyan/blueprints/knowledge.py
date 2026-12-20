# -*- coding: utf-8 -*-
"""知识点模块：图片 / PDF 导入 → OCR → 抽取 → 归类建议 → 人工确认入库。

与资料上传模块解耦：识别图片单独存放，草稿先写 import_drafts，
用户逐条确认后才写入 knowledge_points；知识点可回链来源资料。
"""

import os
import uuid

from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   send_file, url_for)

from ..config import UPLOAD_DIR
from ..db import query
from ..services.knowledge import (chapter_options, confirm_draft, create_draft,
                                  delete_point, draft_bundle, draft_points, get_draft,
                                  knowledge_stats, list_points, refresh_draft,
                                  update_point)
from ..services.ocr import provider_status, recognize_points
from ..services.pdf_import import (parse_page_range, pdf_page_count,
                                   render_pages)
from ..services.review import cards_for_point, today_iso
from ..services.study_timer import track_event
from ..services.subjects import subject_tree
from ..utils import IMAGE_EXT, file_ext, safe_filename

bp = Blueprint("knowledge", __name__)

KNOWLEDGE_DIR = os.path.join(UPLOAD_DIR, "knowledge")
DATA_ROOT = os.path.dirname(UPLOAD_DIR)
MAX_PDF_PAGES = 20


# ------------------------------------------------------------------ 通用工具

def _relative(abs_path):
    return os.path.relpath(abs_path, DATA_ROOT).replace("\\", "/")


def _material_options(pdf_only=False):
    sql = """SELECT m.id, m.title, m.file_name, s.name AS subject_name, s.color AS subject_color
             FROM materials m JOIN subjects s ON s.id = m.subject_id"""
    args = []
    if pdf_only:
        sql += " WHERE m.file_name LIKE '%.pdf'"
    sql += " ORDER BY m.created_at DESC LIMIT 300"
    return [dict(row) for row in query(sql, args)]


def _linked_material(draft):
    if not draft.get("material_id"):
        return None
    row = query("SELECT id, title, file_name FROM materials WHERE id = ?",
                (draft["material_id"],), one=True)
    return dict(row) if row else None


def _batch_context(draft):
    token = draft.get("batch_token")
    if not token:
        return None
    rows = [dict(row) for row in query(
        """SELECT id, page_no, status, image_path, error FROM import_drafts
           WHERE batch_token = ? ORDER BY page_no""", (token,))]
    position = next((i for i, row in enumerate(rows) if row["id"] == draft["id"]), 0)
    return {
        "token": token,
        "items": rows,
        "total": len(rows),
        "done": sum(1 for row in rows if row["status"] == "confirmed"),
        "current": position + 1,
        "prev": rows[position - 1]["id"] if position > 0 else None,
        "next": rows[position + 1]["id"] if position + 1 < len(rows) else None,
    }


# ---------------------------------------------------------------------- 列表

@bp.route("/knowledge")
def index():
    subject_slug = request.args.get("subject", "")
    keyword = request.args.get("q", "").strip()
    return render_template(
        "knowledge.html", page="knowledge",
        points=list_points(subject_slug, keyword),
        subjects=subject_tree(),
        filters={"subject": subject_slug, "q": keyword},
        stats=knowledge_stats(),
        ocr=provider_status(),
    )


# ------------------------------------------------------------------ 单图导入

@bp.route("/knowledge/import")
def import_page():
    material_id = request.args.get("material_id", type=int)
    return render_template("knowledge_import.html", page="knowledge",
                           subjects=subject_tree(), ocr=provider_status(),
                           stats=knowledge_stats(),
                           materials=_material_options(),
                           selected_material_id=material_id)


@bp.route("/knowledge/import/scan", methods=["POST"])
def scan():
    storage = request.files.get("image")
    if not storage or not storage.filename:
        flash("请先选择一张图片", "error")
        return redirect(url_for("knowledge.import_page"))

    original = safe_filename(storage.filename)
    if file_ext(original) not in IMAGE_EXT:
        flash("只支持图片格式（png / jpg / webp / bmp 等）", "error")
        return redirect(url_for("knowledge.import_page"))

    os.makedirs(KNOWLEDGE_DIR, exist_ok=True)
    stored_name = "%s_%s" % (uuid.uuid4().hex[:10], original)
    abs_path = os.path.join(KNOWLEDGE_DIR, stored_name)
    storage.save(abs_path)

    points, raw_text, provider, error, fallback = recognize_points(abs_path)
    subject_id = request.form.get("subject_id", type=int)
    material_id = request.form.get("material_id", type=int)
    draft_id = create_draft(_relative(abs_path), provider.name, raw_text, error,
                            subject_id, material_id=material_id,
                            source_type="image", source_name=original, points=points)

    if error:
        flash("识别没有完成：%s。可以在确认页手动补录文字。" % error, "error")
    elif not (raw_text.strip() or points):
        flash("没有从图片中识别到文字，可以在确认页手动补录。", "error")
    elif fallback:
        flash("视觉模型不可用，已自动改用本地 OCR 识别，请核对结果。", "error")
    return redirect(url_for("knowledge.review", draft_id=draft_id))


# ------------------------------------------------------------------ PDF 导入

@bp.route("/knowledge/import/pdf")
def pdf_import_page():
    material_id = request.args.get("material_id", type=int)
    return render_template("knowledge_pdf_import.html", page="knowledge",
                           materials=_material_options(pdf_only=True),
                           subjects=subject_tree(),
                           ocr=provider_status(),
                           selected_material_id=material_id,
                           max_pages=MAX_PDF_PAGES)


@bp.route("/knowledge/import/pdf/scan", methods=["POST"])
def pdf_scan():
    material_id = request.form.get("material_id", type=int)
    storage = request.files.get("pdf")
    source_name = ""
    pdf_path = None

    if storage and storage.filename:
        original = safe_filename(storage.filename)
        if file_ext(original) != "pdf":
            flash("请选择 PDF 文件", "error")
            return redirect(url_for("knowledge.pdf_import_page"))
        source_dir = os.path.join(KNOWLEDGE_DIR, "pdf_source")
        os.makedirs(source_dir, exist_ok=True)
        pdf_path = os.path.join(source_dir, "%s_%s" % (uuid.uuid4().hex[:10], original))
        storage.save(pdf_path)
        source_name = original
    elif material_id:
        material = query("SELECT * FROM materials WHERE id = ?", (material_id,), one=True)
        if not material or file_ext(material["file_name"]) != "pdf" or not material["file_path"]:
            flash("这份资料不是可读取的 PDF", "error")
            return redirect(url_for("knowledge.pdf_import_page"))
        pdf_path = os.path.join(DATA_ROOT, material["file_path"])
        if not os.path.exists(pdf_path):
            flash("PDF 文件不存在，可能已被移动或删除", "error")
            return redirect(url_for("knowledge.pdf_import_page"))
        source_name = material["file_name"]
    else:
        flash("请上传 PDF 或选择资料库中的 PDF", "error")
        return redirect(url_for("knowledge.pdf_import_page"))

    try:
        total_pages = pdf_page_count(pdf_path)
        pages = parse_page_range(request.form.get("pages", ""), total_pages, MAX_PDF_PAGES)
    except (ValueError, RuntimeError) as exc:
        flash("页码解析失败：%s" % exc, "error")
        return redirect(url_for("knowledge.pdf_import_page"))

    batch_token = uuid.uuid4().hex[:12]
    out_dir = os.path.join(KNOWLEDGE_DIR, "pdfs", batch_token)
    try:
        images = render_pages(pdf_path, pages, out_dir)
    except (OSError, RuntimeError) as exc:
        flash("PDF 渲染失败：%s" % exc, "error")
        return redirect(url_for("knowledge.pdf_import_page"))

    subject_id = request.form.get("subject_id", type=int)
    for page_no, image_path in images:
        points, raw_text, provider, error, _fallback = recognize_points(image_path)
        create_draft(_relative(image_path), provider.name, raw_text, error, subject_id,
                     material_id=material_id, source_type="pdf", batch_token=batch_token,
                     page_no=page_no, page_total=total_pages, source_name=source_name,
                     points=points)

    flash("已拆出 %d 页并完成识别，请逐页确认" % len(images), "success")
    return redirect(url_for("knowledge.batch", token=batch_token))


@bp.route("/knowledge/import/batch/<token>")
def batch(token):
    rows = [dict(row) for row in query(
        """SELECT * FROM import_drafts WHERE batch_token = ?
           ORDER BY page_no""", (token,))]
    if not rows:
        abort(404)
    for row in rows:
        row["point_count"] = len(draft_points(row))
    done = sum(1 for row in rows if row["status"] == "confirmed")
    return render_template("knowledge_batch.html", page="knowledge",
                           drafts=rows, token=token, done=done,
                           total=len(rows), source_name=rows[0].get("source_name"),
                           material_id=rows[0].get("material_id"))


# -------------------------------------------------------------------- 确认

@bp.route("/knowledge/import/<int:draft_id>/review")
def review(draft_id):
    draft = get_draft(draft_id)
    if not draft:
        abort(404)
    bundle = draft_bundle(draft)
    return render_template(
        "knowledge_review.html", page="knowledge",
        draft=draft, points=bundle["points"], filtered=bundle,
        subjects=subject_tree(),
        chapter_data=chapter_options(),
        ocr=provider_status(),
        material=_linked_material(draft),
        batch=_batch_context(draft),
    )


@bp.route("/knowledge/import/<int:draft_id>/image")
def draft_image(draft_id):
    draft = get_draft(draft_id)
    if not draft or not draft["image_path"]:
        abort(404)
    abs_path = os.path.join(DATA_ROOT, draft["image_path"])
    if not os.path.exists(abs_path):
        abort(404)
    return send_file(abs_path, conditional=True)


@bp.route("/knowledge/import/<int:draft_id>/extract", methods=["POST"])
def re_extract(draft_id):
    if not get_draft(draft_id):
        abort(404)
    refresh_draft(draft_id, request.form.get("raw_text", "").strip())
    flash("已按新文字重新抽取知识点，请再次核对归类", "success")
    return redirect(url_for("knowledge.review", draft_id=draft_id))


@bp.route("/knowledge/import/<int:draft_id>/confirm", methods=["POST"])
def confirm(draft_id):
    draft = get_draft(draft_id)
    if not draft:
        abort(404)

    titles = request.form.getlist("title")
    contents = request.form.getlist("content")
    subjects = request.form.getlist("subject_id")
    chapters = request.form.getlist("chapter_id")
    sections = request.form.getlist("section_id")

    points = []
    for index, title in enumerate(titles):
        points.append({
            "title": title,
            "content": contents[index] if index < len(contents) else "",
            "subject_id": _to_int(subjects[index] if index < len(subjects) else None),
            "chapter_id": _to_int(chapters[index] if index < len(chapters) else None),
            "section_id": _to_int(sections[index] if index < len(sections) else None),
        })

    created = confirm_draft(draft_id, points)
    if not created:
        flash("没有可入库的知识点：请至少保留一条并选择所属科目", "error")
        return redirect(url_for("knowledge.review", draft_id=draft_id))

    flash("已入库 %d 个知识点" % created, "success")
    if draft.get("batch_token"):
        pending = query("""SELECT id FROM import_drafts
                           WHERE batch_token = ? AND status = 'pending'
                           ORDER BY page_no LIMIT 1""", (draft["batch_token"],), one=True)
        if pending:
            return redirect(url_for("knowledge.review", draft_id=pending["id"]))
        return redirect(url_for("knowledge.batch", token=draft["batch_token"]))
    return redirect(url_for("knowledge.index"))


@bp.route("/knowledge/<int:point_id>")
def detail(point_id):
    row = query(
        """SELECT k.*, s.name AS subject_name, s.color AS subject_color,
                  s.slug AS subject_slug, c.name AS chapter_name,
                  sec.name AS section_name, m.title AS material_title
           FROM knowledge_points k
           JOIN subjects s ON s.id = k.subject_id
           LEFT JOIN chapters c ON c.id = k.chapter_id
           LEFT JOIN chapters sec ON sec.id = k.section_id
           LEFT JOIN materials m ON m.id = k.material_id
           WHERE k.id = ?""", (point_id,), one=True)
    if not row:
        abort(404)
    point = dict(row)
    cards = cards_for_point(point_id)
    due = sum(1 for card in cards
              if not card["is_archived"] and (card["due_date"] or "") <= today_iso())
    track_event("knowledge", point_id, point["title"])
    return render_template("knowledge_detail.html", page="knowledge", point=point,
                           cards=cards, due_cards=due, chapter_data=chapter_options(),
                           subjects=subject_tree())


@bp.route("/knowledge/<int:point_id>/edit", methods=["POST"])
def edit(point_id):
    if not query("SELECT id FROM knowledge_points WHERE id = ?", (point_id,), one=True):
        abort(404)
    title = request.form.get("title", "").strip()
    if not update_point(point_id, title, request.form.get("content", "")):
        flash("知识点标题不能为空", "error")
    else:
        flash("知识点已更新，全文索引已同步", "success")
    return redirect(url_for("knowledge.detail", point_id=point_id))


@bp.route("/knowledge/<int:point_id>/delete", methods=["POST"])
def delete(point_id):
    delete_point(point_id)
    flash("知识点已删除", "success")
    return redirect(request.referrer or url_for("knowledge.index"))


def _to_int(value):
    try:
        return int(value) if value else None
    except (TypeError, ValueError):
        return None
