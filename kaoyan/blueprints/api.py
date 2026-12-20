# -*- coding: utf-8 -*-
"""轻量接口：标签联想、顶部快捷统计、页面在线心跳（供前端 JS 使用）。"""

from datetime import date

from flask import Blueprint, jsonify, request

from ..db import query
from ..services import presence
from ..services.study import today_minutes

bp = Blueprint("api", __name__)


def _tab_id():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return ""
    return str(payload.get("tab", ""))[:64]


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


@bp.route("/api/presence/ping", methods=["POST"])
def presence_ping():
    """标签页心跳：多标签页各自上报，任一存活服务就不退出。"""
    tab = _tab_id()
    if tab:
        presence.touch(tab)
    state = presence.snapshot()
    return jsonify({"ok": True, "tabs": state["tabs"]})


@bp.route("/api/presence/leave", methods=["POST"])
def presence_leave():
    """页面关闭通知（sendBeacon），服务端据此开始退出倒计时。"""
    tab = _tab_id()
    if tab:
        presence.drop(tab)
    return jsonify({"ok": True})
