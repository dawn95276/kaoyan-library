# -*- coding: utf-8 -*-
"""科目板块页：408 四个子板块、科目内筛选与统计。"""

from flask import Blueprint, abort, render_template, request

from ..db import query
from ..services.materials import fetch_materials
from ..services.study import minutes_by_subject
from ..services.subjects import (children_of, get_subject, get_subject_by_id,
                                 material_counts, subject_tree)

bp = Blueprint("subjects", __name__)


@bp.route("/s/<slug>")
def index(slug):
    subject = get_subject(slug)
    if not subject:
        abort(404)

    root = subject
    parent_subject = None
    if subject["parent_id"]:
        parent_subject = get_subject_by_id(subject["parent_id"])
        if parent_subject:
            root = parent_subject

    children = children_of(root["id"])
    subject_ids = [subject["id"]] if subject["parent_id"] else [root["id"]] + [c["id"] for c in children]

    board = None
    board_slug = request.args.get("board", "")
    if board_slug and not subject["parent_id"]:
        board = next((c for c in children if c["slug"] == board_slug), None)
        if board:
            subject_ids = [board["id"]]

    filters = {
        "q": request.args.get("q", "").strip(),
        "category": request.args.get("category", ""),
        "status": request.args.get("status", ""),
        "tag": request.args.get("tag", ""),
        "sort": request.args.get("sort", "new"),
    }
    materials = fetch_materials(
        subject_ids, filters["q"], filters["category"], filters["status"],
        filters["tag"], filters["sort"],
    )

    counts = material_counts()
    minutes = minutes_by_subject()
    scope_ids = [subject["id"]] + [c["id"] for c in children_of(subject["id"])]
    total = sum(counts.get(i, {}).get("total", 0) for i in scope_ids)
    done = sum(counts.get(i, {}).get("done", 0) for i in scope_ids)
    subject_stat = {
        "total": total,
        "done": done,
        "learning": sum(counts.get(i, {}).get("learning", 0) for i in scope_ids),
        "percent": round(done * 100 / total) if total else 0,
        "minutes": sum(minutes.get(i, 0) for i in scope_ids),
    }

    boards = []
    if not subject["parent_id"]:
        for child in children:
            data = counts.get(child["id"], {})
            boards.append({**child, "count": data.get("total", 0), "done": data.get("done", 0)})

    tags = [row["name"] for row in query(
        """SELECT DISTINCT t.name FROM tags t JOIN material_tags mt ON mt.tag_id = t.id
           JOIN materials m ON m.id = mt.material_id
           WHERE m.subject_id IN (%s) ORDER BY t.name""" % ",".join(["?"] * len(scope_ids)),
        scope_ids)]

    return render_template(
        "subject.html",
        page="subject",
        subject=subject,
        root=root,
        parent_subject=parent_subject,
        boards=boards,
        board=board,
        materials=materials,
        subject_stat=subject_stat,
        tags=tags,
        filters=filters,
    )
