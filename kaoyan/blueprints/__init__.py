# -*- coding: utf-8 -*-
"""蓝图注册：每个功能模块一个文件，边界清晰、便于扩展。"""

from .api import bp as api_bp
from .chapters import bp as chapters_bp
from .dashboard import bp as dashboard_bp
from .knowledge import bp as knowledge_bp
from .materials import bp as materials_bp
from .notes import bp as notes_bp
from .review import bp as review_bp
from .schemes import bp as schemes_bp
from .search import bp as search_bp
from .settings import bp as settings_bp
from .stats import bp as stats_bp
from .study import bp as study_bp
from .subjects import bp as subjects_bp
from .tasks import bp as tasks_bp

ALL_BLUEPRINTS = [
    dashboard_bp,
    subjects_bp,
    materials_bp,
    search_bp,
    knowledge_bp,
    chapters_bp,
    schemes_bp,
    notes_bp,
    tasks_bp,
    review_bp,
    study_bp,
    stats_bp,
    settings_bp,
    api_bp,
]


def register_blueprints(app):
    for blueprint in ALL_BLUEPRINTS:
        app.register_blueprint(blueprint)
