# -*- coding: utf-8 -*-
"""统一检索模块：资料 / 知识点 / 笔记一站搜索。

检索走 FTS5 全文索引（见 services/search.py），支持按类型、科目、章节筛选，
结果按相关度排序并高亮关键词；索引可在这里手动全量重建。
"""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from ..db import query
from ..services.search import KIND_LABELS, index_stats, rebuild_index, search
from ..services.subjects import subject_tree

bp = Blueprint("search", __name__)

KIND_TABS = [("", "全部"), ("material", "资料"), ("knowledge", "知识点"), ("note", "笔记")]


def _chapter_options():
    """章节下拉：只列出顶层章节，附带科目名便于分组展示。"""
    rows = query("""SELECT c.id, c.name, c.subject_id, s.name AS subject_name
                    FROM chapters c JOIN subjects s ON s.id = c.subject_id
                    WHERE c.parent_id IS NULL
                    ORDER BY s.sort_order, s.id, c.sort_order, c.id""")
    return [dict(row) for row in rows]


@bp.route("/search")
def index():
    keyword = request.args.get("q", "").strip()
    kind = request.args.get("kind", "")
    if kind not in KIND_LABELS:
        kind = ""
    subject_slug = request.args.get("subject", "")
    chapter_id = request.args.get("chapter", type=int)

    results = search(keyword, kind, subject_slug, chapter_id) if keyword else []
    counts = {}
    for result in results:
        counts[result["kind"]] = counts.get(result["kind"], 0) + 1

    return render_template(
        "search.html", page="search",
        keyword=keyword,
        results=results,
        kind_counts=counts,
        kind_tabs=KIND_TABS,
        filters={"kind": kind, "subject": subject_slug, "chapter": chapter_id},
        subjects=subject_tree(),
        chapters=_chapter_options(),
        stats=index_stats(),
    )


@bp.route("/search/rebuild", methods=["POST"])
def rebuild():
    counts = rebuild_index()
    flash("检索索引已重建：资料 %d 份、知识点 %d 条、笔记 %d 篇"
          % (counts["material"], counts["knowledge"], counts["note"]), "success")
    return redirect(url_for("search.index", q=request.form.get("q", "").strip()))
