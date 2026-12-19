# -*- coding: utf-8 -*-
"""轻量接口：标签联想与顶部快捷统计（供前端 JS 扩展使用）。"""

from datetime import date

from flask import Blueprint, jsonify, request

from ..db import query
from ..services.study import today_minutes

bp = Blueprint("api", __name__)


@bp.route("/api/tags")
def tags():
    keyword = request.args.get("q", "").strip()
    rows = query("SELECT name FROM tags WHERE name LIKE ? ORDER BY name LIMIT 12",
                 ("%%%s%%" % keyword,))
    return jsonify([row["name"] for row in rows])


@bp.route("/api/quick-stats")
def quick_stats():
    return jsonify({
        "today_minutes": today_minutes(),
        "pending_tasks": query("SELECT COUNT(*) AS c FROM tasks WHERE is_done = 0", one=True)["c"],
        "materials": query("SELECT COUNT(*) AS c FROM materials", one=True)["c"],
        "today": date.today().isoformat(),
    })
