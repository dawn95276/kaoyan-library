# -*- coding: utf-8 -*-
"""错题复习模块：错题本维护 + 艾宾浩斯复习队列。

- /review            错题本列表（今天该复习 / 全部 / 已归档），支持科目与关键词筛选
- /review/cards/new  新增错题，可关联资料或知识点
- /review/session    顺序复习今天的题目，先看题干再看答案，记录「会 / 模糊 / 不会」
"""

from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)

from ..db import query
from ..services.chapters import leaf_subjects
from ..services.knowledge import chapter_options
from ..services.review import (RESULT_LABELS, RESULT_ORDER, add_card,
                               archive_card, card_logs, delete_card, get_card,
                               list_cards, next_due_card, stage_label, update_card)
from ..services.review import review_card as record_review
from ..services.review import review_stats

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


def _render_form(card, is_new):
    materials, knowledge = _link_options()
    return render_template(
        "review_card_edit.html", page="review", card=card, is_new=is_new,
        subjects=leaf_subjects(), chapter_data=chapter_options(),
        materials=materials, knowledge=knowledge,
        logs=[] if is_new else card_logs(card["id"]),
    )


@bp.route("/review")
def index():
    subject_slug = request.args.get("subject", "")
    keyword = request.args.get("q", "").strip()
    scope = request.args.get("scope", "active")
    if scope not in ("active", "due", "archived", "all"):
        scope = "active"

    cards = list_cards(subject_slug, keyword, scope)
    for card in cards:
        card["stage_label"] = stage_label(card)
        card["answer_excerpt"] = (card["answer"] or "").strip()[:90]

    return render_template(
        "review.html", page="review", cards=cards, stats=review_stats(),
        subjects=leaf_subjects(),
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

    payload = {
        "subject_id": request.form.get("subject_id", type=int),
        "chapter_id": request.form.get("chapter_id", type=int),
        "material_id": request.form.get("material_id", type=int),
        "knowledge_id": request.form.get("knowledge_id", type=int),
        "question": question,
        "answer": request.form.get("answer", "").strip(),
        "reason": request.form.get("reason", "").strip(),
        "source": request.form.get("source", "").strip(),
    }
    if card_id:
        if not get_card(card_id):
            abort(404)
        update_card(card_id, **payload)
        flash("错题已更新，复习进度保持不变", "success")
    else:
        add_card(**payload)
        flash("错题已加入错题本，今天就能复习", "success")
    return redirect(url_for("review.index"))


@bp.route("/review/cards/<int:card_id>/delete", methods=["POST"])
def delete(card_id):
    delete_card(card_id)
    flash("错题已删除", "success")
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


# -------------------------------------------------------------------- 复习队列

@bp.route("/review/session")
def session():
    stats = review_stats()
    card = next_due_card()
    context = {
        "page": "review",
        "card": card,
        "stats": stats,
        "total": stats["today_reviewed"] + stats["due"],
        "done": stats["today_reviewed"],
        "answer_shown": request.args.get("show") == "1",
        "results": [(key, RESULT_LABELS[key]) for key in RESULT_ORDER],
        "material": None,
        "knowledge": None,
    }
    if not card:
        return render_template("review_session.html", **context)

    card["stage_label"] = stage_label(card)
    if card["material_id"]:
        context["material"] = query("SELECT id, title FROM materials WHERE id = ?",
                                    (card["material_id"],), one=True)
    if card["knowledge_id"]:
        context["knowledge"] = query("SELECT id, title FROM knowledge_points WHERE id = ?",
                                     (card["knowledge_id"],), one=True)
    return render_template("review_session.html", **context)


@bp.route("/review/session/answer", methods=["POST"])
def answer():
    card_id = request.form.get("card_id", type=int)
    result = request.form.get("result", "fuzzy")
    seconds = request.form.get("seconds", type=int) or 0
    outcome = record_review(card_id, result, seconds)
    if not outcome:
        flash("这道错题不存在，可能已被删除", "error")
    else:
        flash("已记为「%s」：间隔 %d 天，下次 %s 复习"
              % (outcome["result_label"], outcome["interval_days"], outcome["due_date"]),
              "success")
    return redirect(url_for("review.session"))
