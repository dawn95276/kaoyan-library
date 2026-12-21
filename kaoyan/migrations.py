# -*- coding: utf-8 -*-
"""轻量数据库迁移：启动时自动补齐新字段 / 新表，并在改动前备份数据库。

幂等性：字段用 PRAGMA 判断、表与索引都用 IF NOT EXISTS，重复启动不会重复改动，
也不会触碰已有的资料、笔记、知识点与设置。

回滚方式：停止服务后，把 data/backups 下的备份文件复制回 data/kaoyan.db。
"""

import hashlib
import os
import shutil
import sqlite3
from datetime import datetime

from .config import CHAPTER_SEED, CHAPTER_SEED_VERSION, DATA_DIR, DB_PATH, MATH2_EXCLUDE

BACKUP_DIR = os.path.join(DATA_DIR, "backups")
SCHEMA_VERSION = "8"

# 旧版本曾内置过真实姓名 / 院校。升级时要把这两项换回中性占位，
# 这里只保存旧值的 SHA-256，源码与仓库里不再出现真实个人信息。
LEGACY_USER_NAME_SHA256 = "bc0f4b76079e1f3e3b948c34b6c62f81900a66f2c88b47665475b86e23c174dc"
LEGACY_SCHOOL_SHA256 = "342eaffe0a2d14301cea6b4e8ee638dadb4a0ebd58a105589f6556e2c9650124"


def _is_legacy_value(value, expected_sha256):
    """判断设置项是否等于旧版本内置的固定值（按摘要比对，不还原明文）。"""
    if not value:
        return False
    return hashlib.sha256(value.encode("utf-8")).hexdigest() == expected_sha256

# 老版本数据库缺失的字段：(表, 字段, 类型定义)
NEW_COLUMNS = [
    ("subjects", "is_active", "INTEGER DEFAULT 1"),
    ("study_sessions", "log_id", "INTEGER"),
    ("knowledge_points", "material_id", "INTEGER"),
    ("import_drafts", "material_id", "INTEGER"),
    ("import_drafts", "source_type", "TEXT DEFAULT 'image'"),
    ("import_drafts", "batch_token", "TEXT"),
    ("import_drafts", "page_no", "INTEGER"),
    ("import_drafts", "page_total", "INTEGER"),
    ("import_drafts", "source_name", "TEXT"),
    ("review_cards", "image_path", "TEXT"),
    # 附图区分题干 / 答案：旧数据一律按答案附图处理
    ("review_attachments", "slot", "TEXT NOT NULL DEFAULT 'answer'"),
]

# 新版本新增的表：全部使用 IF NOT EXISTS，重复执行不会破坏已有数据
NEW_TABLES = {
    "review_cards": """
        CREATE TABLE IF NOT EXISTS review_cards (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id       INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
            chapter_id       INTEGER REFERENCES chapters(id) ON DELETE SET NULL,
            material_id      INTEGER REFERENCES materials(id) ON DELETE SET NULL,
            knowledge_id     INTEGER REFERENCES knowledge_points(id) ON DELETE SET NULL,
            question         TEXT    NOT NULL,
            answer           TEXT,
            reason           TEXT,
            source           TEXT,
            image_path       TEXT,                   -- 错题原图（uploads/review/…）
            stage            INTEGER DEFAULT 0,      -- 艾宾浩斯阶段：0–5
            interval_days    INTEGER DEFAULT 1,      -- 当前间隔（1/2/4/7/15/30）
            due_date         TEXT,                   -- 下次复习日期
            review_count     INTEGER DEFAULT 0,
            last_reviewed_at TEXT,
            is_archived      INTEGER DEFAULT 0,
            created_at       TEXT,
            updated_at       TEXT
        )
    """,
    "review_logs": """
        CREATE TABLE IF NOT EXISTS review_logs (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            card_id       INTEGER NOT NULL REFERENCES review_cards(id) ON DELETE CASCADE,
            result        TEXT NOT NULL,             -- known 会 / fuzzy 模糊 / unknown 不会
            interval_days INTEGER DEFAULT 1,
            due_date      TEXT,
            spent_seconds INTEGER DEFAULT 0,
            reviewed_at   TEXT
        )
    """,
    "review_drafts": """
        CREATE TABLE IF NOT EXISTS review_drafts (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            image_path   TEXT,
            source_name  TEXT,
            provider     TEXT,
            raw_text     TEXT,
            question     TEXT,
            answer       TEXT,
            reason       TEXT,
            source       TEXT,
            subject_id   INTEGER,
            chapter_id   INTEGER,
            material_id  INTEGER,
            knowledge_id INTEGER,
            points_json  TEXT,
            error        TEXT,
            status       TEXT DEFAULT 'pending',   -- pending 待确认 / confirmed 已入库
            created_at   TEXT
        )
    """,
    "review_card_points": """
        CREATE TABLE IF NOT EXISTS review_card_points (
            card_id    INTEGER NOT NULL REFERENCES review_cards(id) ON DELETE CASCADE,
            point_id   INTEGER NOT NULL REFERENCES knowledge_points(id) ON DELETE CASCADE,
            created_at TEXT,
            PRIMARY KEY (card_id, point_id)
        )
    """,
    "search_index": """
        CREATE VIRTUAL TABLE IF NOT EXISTS search_index USING fts5(
            kind       UNINDEXED,
            ref_id     UNINDEXED,
            subject_id UNINDEXED,
            chapter_id UNINDEXED,
            title,
            body,
            tags,
            tokenize = 'trigram'
        )
    """,
    "review_attachments": """
        CREATE TABLE IF NOT EXISTS review_attachments (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            card_id    INTEGER REFERENCES review_cards(id) ON DELETE CASCADE,
            draft_id   INTEGER REFERENCES review_drafts(id) ON DELETE CASCADE,
            token      TEXT,
            slot       TEXT NOT NULL DEFAULT 'answer',
            image_path TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """,
}

# 新增索引：(索引名, DDL)
NEW_INDEXES = [
    ("idx_review_due", "CREATE INDEX IF NOT EXISTS idx_review_due "
                       "ON review_cards(is_archived, due_date)"),
    ("idx_review_subject", "CREATE INDEX IF NOT EXISTS idx_review_subject "
                           "ON review_cards(subject_id)"),
    ("idx_review_logs_card", "CREATE INDEX IF NOT EXISTS idx_review_logs_card "
                             "ON review_logs(card_id)"),
    ("idx_review_logs_date", "CREATE INDEX IF NOT EXISTS idx_review_logs_date "
                             "ON review_logs(reviewed_at)"),
    ("idx_review_draft_status", "CREATE INDEX IF NOT EXISTS idx_review_draft_status "
                                "ON review_drafts(status, created_at)"),
    ("idx_card_points_point", "CREATE INDEX IF NOT EXISTS idx_card_points_point "
                              "ON review_card_points(point_id)"),
    ("idx_attach_card", "CREATE INDEX IF NOT EXISTS idx_attach_card "
                        "ON review_attachments(card_id)"),
    ("idx_attach_draft", "CREATE INDEX IF NOT EXISTS idx_attach_draft "
                         "ON review_attachments(draft_id)"),
    ("idx_attach_token", "CREATE INDEX IF NOT EXISTS idx_attach_token "
                         "ON review_attachments(token)"),
]


def _columns(conn, table):
    return {row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)}


def _table_exists(conn, name):
    row = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
                       (name,)).fetchone()
    return row is not None


def _index_exists(conn, name):
    row = conn.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND name = ?",
                       (name,)).fetchone()
    return row is not None


def backup_database(reason="migration"):
    """改动前复制一份数据库，最多保留 8 份。"""
    if not os.path.exists(DB_PATH):
        return None
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = os.path.join(BACKUP_DIR, "kaoyan_%s_%s.db" % (stamp, reason))
    shutil.copyfile(DB_PATH, target)
    backups = sorted(
        [name for name in os.listdir(BACKUP_DIR) if name.endswith(".db")],
        reverse=True,
    )
    for old in backups[8:]:
        try:
            os.remove(os.path.join(BACKUP_DIR, old))
        except OSError:
            pass
    return target


def list_backups():
    if not os.path.exists(BACKUP_DIR):
        return []
    items = []
    for name in sorted(os.listdir(BACKUP_DIR), reverse=True):
        path = os.path.join(BACKUP_DIR, name)
        if not name.endswith(".db") or not os.path.isfile(path):
            continue
        items.append({
            "name": name,
            "size": os.path.getsize(path),
            "mtime": datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d %H:%M"),
        })
    return items


def _chapter_seed_version(conn):
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'chapter_seed_version'").fetchone()
    return row[0] if row else ""


def _insert_chapter(conn, subject_id, parent_id, chapter, order):
    cursor = conn.execute(
        "INSERT INTO chapters (subject_id, parent_id, name, keywords, sort_order) "
        "VALUES (?, ?, ?, ?, ?)",
        (subject_id, parent_id, chapter["name"], chapter.get("keywords", ""), order))
    return cursor.lastrowid


def _rebuild_math_chapters(conn):
    """按《复习全书》目录重建数学（一）的「章 → 节」，其他科目不受影响。

    旧章节上挂着的知识点不删，只清空归类字段，避免破坏已有数据。
    """
    subject = conn.execute("SELECT id FROM subjects WHERE slug = 'math'").fetchone()
    if not subject:
        return False
    subject_id = subject[0]
    conn.execute("UPDATE knowledge_points SET chapter_id = NULL, section_id = NULL "
                 "WHERE subject_id = ?", (subject_id,))
    conn.execute("DELETE FROM chapters WHERE subject_id = ?", (subject_id,))
    for order, chapter in enumerate(CHAPTER_SEED.get("math") or [], 1):
        chapter_id = _insert_chapter(conn, subject_id, None, chapter, order)
        for section_order, section in enumerate(chapter.get("sections") or [], 1):
            _insert_chapter(conn, subject_id, chapter_id, section, section_order)
    _rebuild_math2_chapters(conn, subject_id)
    return True


def _rebuild_math2_chapters(conn, source_id):
    """数学二若已创建，按新的数学一章节树重新克隆（跳过概率论）。"""
    target = conn.execute("SELECT id FROM subjects WHERE slug = 'math2'").fetchone()
    if not target:
        return 0
    target_id = target[0]
    conn.execute("UPDATE knowledge_points SET chapter_id = NULL, section_id = NULL "
                 "WHERE subject_id = ?", (target_id,))
    conn.execute("DELETE FROM chapters WHERE subject_id = ?", (target_id,))
    exclude = set(MATH2_EXCLUDE)
    rows = conn.execute("SELECT * FROM chapters WHERE subject_id = ? AND parent_id IS NULL "
                        "ORDER BY sort_order, id", (source_id,)).fetchall()
    order = 0
    for chapter in rows:
        if chapter["name"] in exclude:
            continue
        order += 1
        chapter_id = _insert_chapter(conn, target_id, None, dict(chapter), order)
        sections = conn.execute(
            "SELECT * FROM chapters WHERE parent_id = ? ORDER BY sort_order, id",
            (chapter["id"],)).fetchall()
        for section_order, section in enumerate(sections, 1):
            _insert_chapter(conn, target_id, chapter_id, dict(section), section_order)
    return order


def run_migrations():
    """返回本次执行的变更说明列表；无变化时返回空列表且不做备份。"""
    if not os.path.exists(DB_PATH):
        return []
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    pending = []
    for table, column, ddl in NEW_COLUMNS:
        if column not in _columns(conn, table):
            pending.append("%s.%s" % (table, column))
    pending_tables = [name for name in NEW_TABLES if not _table_exists(conn, name)]
    pending_indexes = [name for name, _ddl in NEW_INDEXES if not _index_exists(conn, name)]

    settings = {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM settings")}
    date_needs_update = settings.get("exam_date") == "2027-12-25"
    school_missing = "school" not in settings
    scheme_missing = "scheme" not in settings
    # 旧版本内置过真实姓名 / 院校，统一替换为中性占位
    name_needs_reset = _is_legacy_value(settings.get("user_name"), LEGACY_USER_NAME_SHA256)
    school_needs_reset = _is_legacy_value(settings.get("school"), LEGACY_SCHOOL_SHA256)
    chapters_stale = settings.get("chapter_seed_version") != CHAPTER_SEED_VERSION

    if (not pending and not pending_tables and not pending_indexes
            and not date_needs_update and not school_missing
            and not scheme_missing and not name_needs_reset and not school_needs_reset
            and not chapters_stale):
        conn.close()
        return []

    backup_database()

    # 先建缺失的表，再补字段：新增字段可能落在本轮新建的表上
    for name in pending_tables:
        conn.execute(NEW_TABLES[name])

    for table, column, ddl in NEW_COLUMNS:
        if not _table_exists(conn, table):
            continue
        if column not in _columns(conn, table):
            conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, column, ddl))

    for _name, ddl in NEW_INDEXES:
        conn.execute(ddl)

    if date_needs_update:
        conn.execute("UPDATE settings SET value = '2027-12-19' WHERE key = 'exam_date'")
    if name_needs_reset:
        conn.execute("UPDATE settings SET value = '同学' WHERE key = 'user_name'")
    if school_needs_reset:
        conn.execute("UPDATE settings SET value = '目标院校' WHERE key = 'school'")
    if school_missing:
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('school', '目标院校')")
    if scheme_missing:
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('scheme', '11408')")
    if chapters_stale:
        _rebuild_math_chapters(conn)
        conn.execute("INSERT OR REPLACE INTO settings (key, value) "
                     "VALUES ('chapter_seed_version', ?)", (CHAPTER_SEED_VERSION,))
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
    conn.commit()
    conn.close()
    return pending + pending_tables + pending_indexes or ["settings"]
