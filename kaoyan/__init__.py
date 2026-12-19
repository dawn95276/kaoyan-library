# -*- coding: utf-8 -*-
"""应用工厂：装配配置、数据库、蓝图、模板过滤器与全局上下文。"""

import os
from datetime import date

from flask import Flask, render_template
from markupsafe import Markup

from . import config
from .blueprints import register_blueprints
from .db import init_app as init_db_app, query
from .services.review import due_count as review_due_count
from .services.study import greeting, today_minutes
from .services.study_timer import get_pending_session, get_running_session
from .services.subjects import load_settings, subject_tree
from .utils import (KIND_LABEL, file_kind, human_minutes, human_size, md_to_html,
                    pretty_datetime)


def create_app():
    app = Flask(
        __name__,
        template_folder=os.path.join(config.BASE_DIR, "templates"),
        static_folder=os.path.join(config.BASE_DIR, "static"),
    )
    app.config["SECRET_KEY"] = config.SECRET_KEY
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_SIZE

    init_db_app(app)
    register_blueprints(app)
    _register_filters(app)
    _register_context(app)
    _register_errors(app)
    return app


def _register_filters(app):
    app.add_template_filter(human_size, "size")
    app.add_template_filter(human_minutes, "minutes")
    app.add_template_filter(pretty_datetime, "dt")
    app.add_template_filter(_kind_of, "kind")
    app.add_template_filter(lambda value: KIND_LABEL.get(value, "文件"), "kind_label")
    app.add_template_filter(lambda value: config.STATUS_LABEL.get(value, value), "status_label")
    app.add_template_filter(lambda value: Markup(md_to_html(value)), "md")


def _kind_of(file_name):
    return file_kind(file_name) if file_name else "note"


def _register_context(app):
    @app.context_processor
    def inject_globals():
        settings = load_settings()
        scheme = config.SCHEME_INDEX.get(settings.get("scheme", "")) or config.SCHEME_PRESETS[0]
        active_session = get_running_session()
        return {
            "settings": settings,
            "nav_subjects": subject_tree(),
            "scheme_short": scheme["short"],
            "scheme_name": scheme["name"],
            "active_session": active_session,
            "pending_session": get_pending_session(),
            "categories": config.CATEGORIES,
            "status_labels": config.STATUS_LABEL,
            "pending_tasks": query("SELECT COUNT(*) AS c FROM tasks WHERE is_done = 0", one=True)["c"],
            "nav_total_materials": query("SELECT COUNT(*) AS c FROM materials", one=True)["c"],
            "review_due": review_due_count(),
            "today_minutes": today_minutes(),
            "today_iso": date.today().isoformat(),
            "greeting_text": greeting(),
        }


def _register_errors(app):
    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404,
                               message="这个页面或资料不存在，可能已经被删除。"), 404

    @app.errorhandler(413)
    def too_large(_error):
        return render_template("error.html", code=413,
                               message="上传内容超过 4GB 上限，请拆分后再上传。"), 413
