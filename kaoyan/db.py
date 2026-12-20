# -*- coding: utf-8 -*-
"""数据库层：SQLite 连接、建表与首次初始化。"""

import os
import sqlite3

from flask import g

from .config import (CHAPTER_SEED, CHAPTER_SEED_VERSION, DATA_DIR, DB_PATH,
                     DEFAULT_SETTINGS, SUBJECT_SEED, UPLOAD_DIR)

SCHEMA = """
CREATE TABLE IF NOT EXISTS subjects (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    slug         TEXT    NOT NULL UNIQUE,
    name         TEXT    NOT NULL,
    short_name   TEXT,
    parent_id    INTEGER REFERENCES subjects(id) ON DELETE CASCADE,
    color        TEXT    DEFAULT '#3b5bdb',
    icon         TEXT    DEFAULT 'book',
    exam_info    TEXT,
    description  TEXT,
    sort_order   INTEGER DEFAULT 0,
    is_active    INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS materials (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id     INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    title          TEXT    NOT NULL,
    category       TEXT    DEFAULT '其他',
    description    TEXT,
    content_text   TEXT,
    file_path      TEXT,
    file_name      TEXT,
    file_size      INTEGER DEFAULT 0,
    mime           TEXT,
    status         TEXT    DEFAULT 'todo',     -- todo 未开始 / learning 学习中 / done 已完成
    progress       INTEGER DEFAULT 0,
    is_favorite    INTEGER DEFAULT 0,
    view_count     INTEGER DEFAULT 0,
    created_at     TEXT,
    updated_at     TEXT,
    last_viewed_at TEXT
);

CREATE TABLE IF NOT EXISTS tags (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS material_tags (
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    tag_id      INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (material_id, tag_id)
);

CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id  INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    material_id INTEGER REFERENCES materials(id) ON DELETE SET NULL,
    title       TEXT NOT NULL,
    content     TEXT,
    is_pinned   INTEGER DEFAULT 0,
    created_at  TEXT,
    updated_at  TEXT
);

CREATE TABLE IF NOT EXISTS tasks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    title      TEXT NOT NULL,
    note       TEXT,
    due_date   TEXT,
    priority   INTEGER DEFAULT 1,     -- 1 普通 / 2 重要 / 3 紧急
    is_done    INTEGER DEFAULT 0,
    created_at TEXT,
    done_at    TEXT
);

CREATE TABLE IF NOT EXISTS study_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    minutes    INTEGER NOT NULL DEFAULT 0,
    note       TEXT,
    log_date   TEXT NOT NULL,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS study_sessions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id   INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
    material_id  INTEGER REFERENCES materials(id) ON DELETE SET NULL,
    knowledge_id INTEGER REFERENCES knowledge_points(id) ON DELETE SET NULL,
    note         TEXT,
    started_at   TEXT NOT NULL,
    ended_at     TEXT,
    minutes      INTEGER DEFAULT 0,
    status       TEXT DEFAULT 'running',   -- running 学习中 / pending 待结算 / finished 已结算
    log_id       INTEGER,
    created_at   TEXT
);

CREATE TABLE IF NOT EXISTS study_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES study_sessions(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL,          -- material / knowledge / note / task
    ref_id     INTEGER DEFAULT 0,
    label      TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS chapters (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    parent_id  INTEGER REFERENCES chapters(id) ON DELETE CASCADE,
    name       TEXT NOT NULL,
    keywords   TEXT,
    sort_order INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS knowledge_points (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id  INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    chapter_id  INTEGER REFERENCES chapters(id) ON DELETE SET NULL,
    section_id  INTEGER REFERENCES chapters(id) ON DELETE SET NULL,
    material_id INTEGER REFERENCES materials(id) ON DELETE SET NULL,
    title       TEXT NOT NULL,
    content     TEXT,
    source      TEXT DEFAULT 'manual',   -- ocr 图片识别 / pdf PDF 拆页 / manual 手动
    image_path  TEXT,
    created_at  TEXT,
    updated_at  TEXT
);

CREATE TABLE IF NOT EXISTS import_drafts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id  INTEGER,
    chapter_id  INTEGER,
    section_id  INTEGER,
    material_id INTEGER,
    image_path  TEXT,
    raw_text    TEXT,
    points_json TEXT,
    provider    TEXT,
    source_type TEXT DEFAULT 'image',   -- image 单图 / pdf PDF 拆页
    batch_token TEXT,
    page_no     INTEGER,
    page_total  INTEGER,
    source_name TEXT,
    status      TEXT DEFAULT 'pending', -- pending 待确认 / confirmed 已入库
    error       TEXT,
    created_at  TEXT
);

CREATE INDEX IF NOT EXISTS idx_materials_subject ON materials(subject_id);
CREATE INDEX IF NOT EXISTS idx_materials_created ON materials(created_at);
CREATE INDEX IF NOT EXISTS idx_study_logs_date ON study_logs(log_date);
CREATE INDEX IF NOT EXISTS idx_sessions_status ON study_sessions(status);
CREATE UNIQUE INDEX IF NOT EXISTS idx_events_unique ON study_events(session_id, kind, ref_id);
CREATE INDEX IF NOT EXISTS idx_notes_subject ON notes(subject_id);
CREATE INDEX IF NOT EXISTS idx_chapters_subject ON chapters(subject_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_subject ON knowledge_points(subject_id);
"""


def get_db():
    """获取当前请求的数据库连接（每个请求复用一条连接）。"""
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def query(sql, args=(), one=False):
    """查询多行；one=True 时返回第一行。"""
    cursor = get_db().execute(sql, args)
    rows = cursor.fetchall()
    cursor.close()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    """执行写操作并提交，返回 lastrowid。"""
    connection = get_db()
    cursor = connection.execute(sql, args)
    connection.commit()
    last_id = cursor.lastrowid
    cursor.close()
    return last_id


def init_db():
    """建表，并在首次运行时写入科目与默认设置。"""
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)

    if connection.execute("SELECT COUNT(*) c FROM subjects").fetchone()["c"] == 0:
        for item in SUBJECT_SEED:
            cursor = connection.execute(
                """INSERT INTO subjects (slug, name, short_name, parent_id, color, icon,
                                         exam_info, description, sort_order)
                   VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?)""",
                (item["slug"], item["name"], item["short_name"], item["color"],
                 item["icon"], item["exam_info"], item["description"], item["sort_order"]),
            )
            parent_id = cursor.lastrowid
            for child in item["children"]:
                connection.execute(
                    """INSERT INTO subjects (slug, name, short_name, parent_id, color, icon,
                                             exam_info, description, sort_order)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (child["slug"], child["name"], child["short_name"], parent_id,
                     child["color"], child["icon"], child["exam_info"], child["description"],
                     child["sort_order"]),
                )

    for key, value in DEFAULT_SETTINGS.items():
        connection.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))

    if connection.execute("SELECT COUNT(*) c FROM chapters").fetchone()["c"] == 0:
        subject_ids = {row["slug"]: row["id"] for row in
                       connection.execute("SELECT id, slug FROM subjects")}
        for slug, chapters in CHAPTER_SEED.items():
            subject_id = subject_ids.get(slug)
            if not subject_id:
                continue
            for order, chapter in enumerate(chapters, 1):
                cursor = connection.execute(
                    """INSERT INTO chapters (subject_id, parent_id, name, keywords, sort_order)
                       VALUES (?, NULL, ?, ?, ?)""",
                    (subject_id, chapter["name"], chapter.get("keywords", ""), order),
                )
                for section_order, section in enumerate(chapter.get("sections", []), 1):
                    connection.execute(
                        """INSERT INTO chapters (subject_id, parent_id, name, keywords, sort_order)
                           VALUES (?, ?, ?, ?, ?)""",
                        (subject_id, cursor.lastrowid, section["name"],
                         section.get("keywords", ""), section_order),
                    )
        connection.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('chapter_seed_version', ?)",
            (CHAPTER_SEED_VERSION,))

    connection.commit()
    connection.close()


def init_app(app):
    """把数据库生命周期挂到 Flask 应用上，并执行必要的结构迁移。"""
    from .migrations import run_migrations
    from .services.search import ensure_index

    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()
        run_migrations()
        # 首次升级后索引为空时，把已有资料 / 知识点 / 笔记补进全文索引
        ensure_index()
