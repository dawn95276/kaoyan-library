# -*- coding: utf-8 -*-
"""错题复习模块：错题本维护 + 艾宾浩斯复习队列 + 图片录题。

- /review                    错题本列表（今天该复习 / 全部 / 已归档），支持科目与关键词筛选
- /review/cards/new          手动新增错题，可关联资料与多个知识点
- /review/cards/ocr          拍照 / 上传图片录题（识别 → 确认页 → 入库）
- /review/session            顺序复习今天的题目，先看题干再看答案，记录「会 / 模糊 / 不会」
"""

import os
import uuid

from flask import (Blueprint, abort, flash, jsonify, redirect, render_template, request,
                   send_file, url_for)

from ..db import query
from ..services.chapters import leaf_subjects
from ..services.knowledge import chapter_options, classify
from ..services.ocr import provider_status
from ..services.review import (RESULT_LABELS, RESULT_ORDER, ATTACH_ANSWER, ATTACH_QUESTION,
                               add_attachment, add_card, archive_card, attachments_map,
                               attachments_of, card_logs, card_points, confirm_draft,
                               create_draft, delete_attachment, delete_card, discard_draft,
                               draft_points, due_count, get_card, get_draft, image_abs,
                               link_attachments, list_cards, next_due_card, purge_attachments,
                               purge_stale_drafts, stage_label, store_image, update_card)
from ..services.review import review_card as record_review
from ..services.review import review_stats
from ..services.review_ocr import knowledge_candidates, recognize_mistake

bp = Blueprint("review", __name__)


def _link_options(limit=300):
    materials = [dict(row) for row in query(
        """SELECT m.id, m.title, s.short_name AS subject_name
           FROM materials m JOIN subjects s ON s.id = m.subject_id
           ORDER BY m.created_at DESC LIMIT ?""", (limit,))]
    knowledge = [dict(row) for row in query(
        """SELECT k.id, k.title, s.short_name AS subject_name
           FROM knowledge_points k JOIN subjects s ON s.id = k.subject_id
           ORDER BY k.id DESC LIMIT ?""", (limit,))]
    return materials, knowledge


def _points_map(card_ids):
    """一次查出多道错题关联的知识点，避免列表页 N+1 查询。"""
    if not card_ids:
        return {}
    rows = query("""SELECT cp.card_id, k.id, k.title
                    FROM review_card_points cp
                    JOIN knowledge_points k ON k.id = cp.point_id
                    WHERE cp.card_id IN (%s)
                    ORDER BY k.id""" % ",".join(["?"] * len(card_ids)), list(card_ids))
    grouped = {}
    for row in rows:
        grouped.setdefault(row["card_id"], []).append({"id": row["id"], "title": row["title"]})
    return grouped


def _render_form(card, is_new):
    materials, knowledge = _link_options()
    linked = [] if is_new else card_points(card["id"])
    answer_images = [] if is_new else attachments_of(card_id=card["id"], slot=ATTACH_ANSWER)
    question_images = [] if is_new else attachments_of(card_id=card["id"], slot=ATTACH_QUESTION)
    return render_template(
        "review_card_edit.html", page="review", card=card, is_new=is_new,
        subjects=leaf_subjects(), chapter_data=chapter_options(),
        materials=materials, knowledge=knowledge, linked_points=linked,
        logs=[] if is_new else card_logs(card["id"]),
        attachments=answer_images, question_attachments=question_images,
        attach_token=uuid.uuid4().hex,
    )


def _int_list(name):
    values = []
    for raw in request.form.getlist(name):
        try:
            value = int(raw)
        except (TypeError, ValueError):
            continue
        if value and value not in values:
            values.append(value)
    return values


def _point_context(point_id):
    if not point_id:
        return None
    row = query("""SELECT k.id, k.title, s.name AS subject_name
                   FROM knowledge_points k LEFT JOIN subjects s ON s.id = k.subject_id
                   WHERE k.id = ?""", (point_id,), one=True)
    return dict(row) if row else None


@bp.route("/review")
def index():
    subject_slug = request.args.get("subject", "")
    keyword = request.args.get("q", "").strip()
    scope = request.args.get("scope", "active")
    point_id = request.args.get("point", type=int)
    if scope not in ("active", "due", "archived", "all"):
        scope = "active"

    cards = list_cards(subject_slug, keyword, scope, point_id=point_id)
    points_map = _points_map([card["id"] for card in cards])
    image_map = attachments_map([card["id"] for card in cards])
    for card in cards:
        card["stage_label"] = stage_label(card)
        card["answer_excerpt"] = (card["answer"] or "").strip()[:90]
        card["points"] = points_map.get(card["id"], [])
        pair = image_map.get(card["id"], {})
        card["question_images"] = pair.get(ATTACH_QUESTION, [])
        card["answer_images"] = pair.get(ATTACH_ANSWER, [])

    return render_template(
        "review.html", page="review", cards=cards, stats=review_stats(),
        subjects=leaf_subjects(), point=_point_context(point_id),
        point_due=due_count(point_id) if point_id else 0,
        filters={"subject": subject_slug, "q": keyword, "scope": scope},
    )


# -------------------------------------------------------------------- 错题维护

@bp.route("/review/cards/new")
def new_card():
    card = {
        "id": None, "question": "", "answer": "", "reason": "", "source": "",
        "subject_id": request.args.get("subject_id", type=int),
        "chapter_id": None,
        "material_id": request.args.get("material_id", type=int),
        "knowledge_id": request.args.get("knowledge_id", type=int),
    }
    if card["material_id"]:
        material = query("SELECT id, title, subject_id FROM materials WHERE id = ?",
                         (card["material_id"],), one=True)
        if material:
            card["subject_id"] = card["subject_id"] or material["subject_id"]
            card["source"] = "资料：%s" % material["title"]
    if card["knowledge_id"]:
        point = query("""SELECT id, title, content, subject_id, chapter_id
                         FROM knowledge_points WHERE id = ?""",
                      (card["knowledge_id"],), one=True)
        if point:
            card["subject_id"] = card["subject_id"] or point["subject_id"]
            card["chapter_id"] = point["chapter_id"]
            card["question"] = point["title"]
            card["answer"] = point["content"] or ""
            card["source"] = "知识点：%s" % point["title"]
    return _render_form(card, True)


@bp.route("/review/cards/<int:card_id>/edit")
def edit_card(card_id):
    card = get_card(card_id)
    if not card:
        abort(404)
    return _render_form(card, False)


@bp.route("/review/cards/save", methods=["POST"])
def save_card():
    card_id = request.form.get("id", type=int)
    question = request.form.get("question", "").strip()
    if not question:
        flash("题干不能为空", "error")
        if card_id:
            return redirect(url_for("review.edit_card", card_id=card_id))
        return redirect(url_for("review.new_card"))

    point_ids = _int_list("knowledge_ids")
    payload = {
        "subject_id": request.form.get("subject_id", type=int),
        "chapter_id": request.form.get("chapter_id", type=int),
        "material_id": request.form.get("material_id", type=int),
        "question": question,
        "answer": request.form.get("answer", "").strip(),
        "reason": request.form.get("reason", "").strip(),
        "source": request.form.get("source", "").strip(),
        "point_ids": point_ids,
    }
    if card_id:
        if not get_card(card_id):
            abort(404)
        update_card(card_id, **payload)
        flash("错题已更新，复习进度保持不变", "success")
    else:
        card_id = add_card(**payload)
        link_attachments(card_id, token=(request.form.get("attach_token") or "").strip() or None)
        flash("错题已加入错题本，今天就能复习", "success")
    return redirect(request.form.get("next") or url_for("review.index"))


@bp.route("/review/attachments/upload", methods=["POST"])
def upload_attachment():
    """粘贴 / 拖入的附图：只存文件，不做识别。"""
    files = [item for item in request.files.getlist("image") if item and item.filename]
    if not files:
        return jsonify({"ok": False, "error": "没有收到图片"}), 400
    card_id = request.form.get("card_id", type=int)
    draft_id = request.form.get("draft_id", type=int)
    token = (request.form.get("token") or "").strip() or None
    slot = (request.form.get("slot") or "answer").strip()
    if not (card_id or draft_id or token):
        return jsonify({"ok": False, "error": "缺少附件归属"}), 400
    saved = []
    for storage in files:
        try:
            saved.append(add_attachment(storage, card_id=card_id, draft_id=draft_id,
                                        token=token, slot=slot))
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
    return jsonify({"ok": True, "items": [
        {"id": item["id"], "name": item["name"], "slot": item["slot"],
         "url": url_for("review.attachment_image", att_id=item["id"])}
        for item in saved]})


@bp.route("/review/attachments/<int:att_id>/delete", methods=["POST"])
def remove_attachment(att_id):
    return jsonify({"ok": delete_attachment(att_id)})


@bp.route("/review/attachments/<int:att_id>/image")
def attachment_image(att_id):
    row = query("SELECT image_path FROM review_attachments WHERE id = ?", (att_id,), one=True)
    if not row:
        abort(404)
    abs_path = image_abs(row["image_path"])
    if not abs_path or not os.path.exists(abs_path):
        abort(404)
    return send_file(abs_path, conditional=True)


@bp.route("/review/cards/<int:card_id>/delete", methods=["POST"])
def delete(card_id):
    delete_card(card_id)
    flash("错题已删除，原图一并清理", "success")
    return redirect(request.referrer or url_for("review.index"))


@bp.route("/review/cards/<int:card_id>/archive", methods=["POST"])
def archive(card_id):
    card = get_card(card_id)
    if not card:
        abort(404)
    archived = not card["is_archived"]
    archive_card(card_id, archived)
    flash("已移入已归档" if archived else "已放回错题本", "success")
    return redirect(request.referrer or url_for("review.index"))


@bp.route("/review/cards/<int:card_id>/image")
def card_image(card_id):
    card = get_card(card_id)
    if not card or not card["image_path"]:
        abort(404)
    abs_path = image_abs(card["image_path"])
    if not abs_path or not os.path.exists(abs_path):
        abort(404)
    return send_file(abs_path, conditional=True)


# ------------------------------------------------------------ 拍照 / 图片录题

@bp.route("/review/cards/ocr")
def ocr_upload():
    purge_stale_drafts()
    purge_attachments()
    return render_template("review_ocr_upload.html", page="review",
                           subjects=leaf_subjects(), ocr=provider_status(),
                           stats=review_stats())


@bp.route("/review/cards/ocr/scan", methods=["POST"])
def ocr_scan():
    storage = request.files.get("image")
    if not storage or not storage.filename:
        flash("请先选择一张图片", "error")
        return redirect(url_for("review.ocr_upload"))
    try:
        image_path, original = store_image(storage)
    except ValueError as exc:
        flash(str(exc), "error")
        return redirect(url_for("review.ocr_upload"))

    subject_id = request.form.get("subject_id", type=int)
    material_id = request.form.get("material_id", type=int)
    abs_path = image_abs(image_path)
    skip_ocr = request.form.get("skip_ocr") == "1"

    if skip_ocr:
        draft_id = create_draft(image_path, original, "", "",
                                {"source": original}, subject_id, None, material_id)
        flash("已保存原图，请手动填写题干与答案", "success")
        return redirect(url_for("review.ocr_confirm", draft_id=draft_id))

    result = recognize_mistake(abs_path)
    fields = dict(result)
    fields["source"] = original
    suggestion = classify(" ".join([fields.get("question", ""), fields.get("answer", "")]),
                          subject_id)
    draft_id = create_draft(image_path, original, result.get("provider", ""),
                            result.get("raw", ""), fields,
                            subject_id or suggestion.get("subject_id"),
                            suggestion.get("chapter_id"), material_id, result.get("error", ""),
                            points=result.get("points") or [])

    if result.get("error"):
        flash("识别没有完全成功：%s。可以在确认页手动补录。" % result["error"], "error")
    elif not (result.get("question") or "").strip():
        flash("没能从图片里认出题干，请手动补录。", "error")
    elif result.get("fallback"):
        flash("视觉模型不可用，已用本地 OCR 兜底，字段是自动切分的，请核对。", "error")
    return redirect(url_for("review.ocr_confirm", draft_id=draft_id))


@bp.route("/review/cards/ocr/<int:draft_id>")
def ocr_confirm(draft_id):
    draft = get_draft(draft_id)
    if not draft:
        abort(404)
    candidates = knowledge_candidates(draft.get("question") or "", draft.get("answer") or "",
                                      draft.get("subject_id"), stored=draft_points(draft))
    materials, knowledge = _link_options()
    return render_template(
        "review_ocr_confirm.html", page="review", draft=draft, candidates=candidates,
        subjects=leaf_subjects(), chapter_data=chapter_options(),
        materials=materials, knowledge_points=knowledge,
        attachments=attachments_of(draft_id=draft_id, slot=ATTACH_ANSWER),
        question_attachments=attachments_of(draft_id=draft_id, slot=ATTACH_QUESTION),
        ocr=provider_status(), stats=review_stats(),
    )


@bp.route("/review/cards/ocr/<int:draft_id>/image")
def ocr_image(draft_id):
    draft = get_draft(draft_id)
    if not draft or not draft["image_path"]:
        abort(404)
    abs_path = image_abs(draft["image_path"])
    if not abs_path or not os.path.exists(abs_path):
        abort(404)
    return send_file(abs_path, conditional=True)


@bp.route("/review/cards/ocr/<int:draft_id>/confirm", methods=["POST"])
def ocr_do_confirm(draft_id):
    draft = get_draft(draft_id)
    if not draft:
        abort(404)
    question = request.form.get("question", "").strip()
    if not question:
        flash("题干不能为空，可以先手动补一句再入库", "error")
        return redirect(url_for("review.ocr_confirm", draft_id=draft_id))

    # 勾选了「提取知识点」时，把确认页里的知识点一并入库并建立双向关联
    point_ids = _int_list("knowledge_ids")
    created_ids = []
    if request.form.get("extract_points") == "1":
        titles = request.form.getlist("point_title")
        contents = request.form.getlist("point_content")
        subjects = request.form.getlist("point_subject_id")
        chapters = request.form.getlist("point_chapter_id")
        sections = request.form.getlist("point_section_id")
        from ..services.knowledge import create_points

        items = []
        for index, title in enumerate(titles):
            if not title.strip():
                continue
            items.append({
                "title": title.strip(),
                "content": contents[index] if index < len(contents) else "",
                "subject_id": _to_int(subjects[index] if index < len(subjects) else None),
                "chapter_id": _to_int(chapters[index] if index < len(chapters) else None),
                "section_id": _to_int(sections[index] if index < len(sections) else None),
            })
        created_ids = create_points(items, source="ocr", image_path=draft["image_path"])
        point_ids = list(dict.fromkeys(point_ids + created_ids))

    payload = {
        "subject_id": request.form.get("subject_id", type=int),
        "chapter_id": request.form.get("chapter_id", type=int),
        "material_id": request.form.get("material_id", type=int),
        "question": question,
        "answer": request.form.get("answer", "").strip(),
        "reason": request.form.get("reason", "").strip(),
        "source": request.form.get("source", "").strip(),
    }
    confirm_draft(draft_id, payload, point_ids)
    if created_ids:
        flash("已入库 1 道错题，并新建 %d 个知识点" % len(created_ids), "success")
    else:
        flash("已入库 1 道错题，今天就能复习", "success")
    return redirect(url_for("review.index"))


@bp.route("/review/cards/ocr/<int:draft_id>/discard", methods=["POST"])
def ocr_discard(draft_id):
    discard_draft(draft_id)
    flash("已放弃这次识别，原图已清理", "success")
    return redirect(url_for("review.index"))


def _to_int(value):
    try:
        return int(value) if value else None
    except (TypeError, ValueError):
        return None


# -------------------------------------------------------------------- 复习队列

@bp.route("/review/session")
def session():
    point_id = request.args.get("point", type=int)
    point = _point_context(point_id)
    stats = review_stats()
    card = next_due_card(point_id)
    due_now = due_count(point_id)

    context = {
        "page": "review",
        "card": card,
        "stats": stats,
        "point": point,
        "point_id": point_id,
        "due_now": due_now,
        "total": stats["today_reviewed"] + due_now,
        "done": stats["today_reviewed"],
        "answer_shown": request.args.get("show") == "1",
        "results": [(key, RESULT_LABELS[key]) for key in RESULT_ORDER],
        "material": None,
        "points": [],
    }
    if not card:
        return render_template("review_session.html", **context)

    card["stage_label"] = stage_label(card)
    context["points"] = card_points(card["id"])
    context["attachments"] = attachments_of(card_id=card["id"], slot=ATTACH_ANSWER)
    context["question_attachments"] = attachments_of(card_id=card["id"],
                                                     slot=ATTACH_QUESTION)
    if card["material_id"]:
        context["material"] = query("SELECT id, title FROM materials WHERE id = ?",
                                    (card["material_id"],), one=True)
    return render_template("review_session.html", **context)


@bp.route("/review/session/answer", methods=["POST"])
def answer():
    card_id = request.form.get("card_id", type=int)
    result = request.form.get("result", "fuzzy")
    seconds = request.form.get("seconds", type=int) or 0
    point_id = request.form.get("point", type=int)
    outcome = record_review(card_id, result, seconds)
    if not outcome:
        flash("这道错题不存在，可能已被删除", "error")
    else:
        flash("已记为「%s」：间隔 %d 天，下次 %s 复习"
              % (outcome["result_label"], outcome["interval_days"], outcome["due_date"]),
              "success")
    return redirect(url_for("review.session", point=point_id) if point_id
                    else url_for("review.session"))
