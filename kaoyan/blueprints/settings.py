# -*- coding: utf-8 -*-
"""设置模块：备考目标、数据统计、目录打开与 JSON 备份导出。"""

import json
import os
from datetime import datetime

from flask import (Blueprint, flash, redirect, render_template, request,
                   send_file, url_for)

from ..config import DATA_DIR, DB_PATH
from ..db import query
from ..local_config import load_local_config, mask_key, save_local_config
from ..services.ocr import provider_status
from ..services.subjects import load_settings, save_settings
from ..utils import now_str

bp = Blueprint("settings", __name__)

# JSON 备份覆盖的全部业务表；search_index 是派生全文索引，启动时会自动重建，不进备份
EXPORT_TABLES = (
    "subjects", "chapters", "materials", "tags", "material_tags",
    "knowledge_points", "import_drafts", "notes", "tasks",
    "study_logs", "study_sessions", "study_events",
    "review_cards", "review_logs", "settings",
)


def _collect_stats():
    return {
        "materials": query("SELECT COUNT(*) AS c FROM materials", one=True)["c"],
        "notes": query("SELECT COUNT(*) AS c FROM notes", one=True)["c"],
        "tasks": query("SELECT COUNT(*) AS c FROM tasks", one=True)["c"],
        "logs": query("SELECT COUNT(*) AS c FROM study_logs", one=True)["c"],
        "storage": query("SELECT COALESCE(SUM(file_size), 0) AS s FROM materials", one=True)["s"],
    }


@bp.route("/settings", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        save_settings({
            "user_name": request.form.get("user_name", "").strip() or "同学",
            "exam_name": request.form.get("exam_name", "").strip() or "考研初试",
            "school": request.form.get("school", "").strip() or "目标院校",
            "exam_date": request.form.get("exam_date", "").strip(),
            "daily_goal": request.form.get("daily_goal", type=int) or 180,
            "theme": request.form.get("theme", "light"),
            # 复选框不勾选时表单里没有该字段，按关闭处理
            "auto_exit_enabled": "1" if request.form.get("auto_exit_enabled") else "0",
            "auto_exit_seconds": min(3600, max(5, request.form.get("auto_exit_seconds", type=int) or 60)),
        })
        _save_ocr_settings()
        flash("设置已保存", "success")
        return redirect(url_for("settings.index"))

    local = load_local_config()
    return render_template("settings.html", page="settings", stats=_collect_stats(),
                           data_dir=DATA_DIR, db_path=DB_PATH,
                           ocr=provider_status(), local_config=local,
                           masked_key=mask_key(local["vision"].get("api_key", "")))


def _save_ocr_settings():
    """识别后端与视觉模型配置写入本地 config.local.json，不写进源码。"""
    current = load_local_config()
    # 表单里没有该字段时保持原值，避免被其他设置表单覆盖
    provider = request.form.get("ocr_provider") or current["ocr"].get("provider", "local")
    if provider not in ("local", "vision"):
        provider = "local"
    vision = current["vision"]
    api_key = request.form.get("vision_api_key", "").strip()
    updates = {
        "ocr": {"provider": provider},
        "vision": {
            "base_url": request.form.get("vision_base_url", "").strip() or vision.get("base_url", ""),
            "model": request.form.get("vision_model", "").strip() or vision.get("model", ""),
            # 留空表示保留原 key，避免页面上暴露明文
            "api_key": api_key if api_key else vision.get("api_key", ""),
        },
    }
    save_local_config(updates)


@bp.route("/settings/open-data", methods=["POST"])
def open_data():
    try:
        os.startfile(DATA_DIR)
        flash("已在资源管理器中打开数据目录", "success")
    except OSError:
        flash("无法打开目录，请手动访问：%s" % DATA_DIR, "error")
    return redirect(url_for("settings.index"))


@bp.route("/settings/export")
def export():
    payload = {"exported_at": now_str()}
    for table in EXPORT_TABLES:
        payload[table] = [dict(row) for row in query("SELECT * FROM %s" % table)]
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    path = os.path.join(DATA_DIR, "backup_%s.json" % stamp)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    return send_file(path, as_attachment=True,
                     download_name="考研资料库备份_%s.json" % stamp)
