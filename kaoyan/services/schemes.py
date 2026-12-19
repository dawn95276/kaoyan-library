# -*- coding: utf-8 -*-
"""考试方案服务：预设切换、科目与子板块的自定义维护。

原则：切换方案只增不删。已有资料的科目不会被隐藏或删除，
只有完全没有数据的空科目才会被隐藏，之后切回对应方案可自动恢复。
"""

import uuid

from ..config import CHAPTER_SEED, SCHEME_INDEX, SCHEME_PRESETS, SUBJECT_LIBRARY
from ..db import execute, query
from .subjects import get_subject, get_subject_by_id, load_settings

DATA_TABLES = ("materials", "notes", "tasks", "study_logs",
               "knowledge_points", "import_drafts")

COLOR_PALETTE = ["#3457d5", "#0e9f6e", "#c2410c", "#7c3aed",
                 "#0f766e", "#b45309", "#be185d", "#1d4ed8"]


# ------------------------------------------------------------------ 方案信息

def get_preset(key):
    return SCHEME_INDEX.get(key)


def current_key():
    return load_settings().get("scheme") or SCHEME_PRESETS[0]["key"]


def current_preset():
    return get_preset(current_key()) or SCHEME_PRESETS[0]


# ---------------------------------------------------------------- 数据与统计

def subject_ids(subject_id):
    """返回科目自身与全部子板块的 id。"""
    ids = [subject_id]
    for row in query("SELECT id FROM subjects WHERE parent_id = ?", (subject_id,)):
        ids.append(row["id"])
    return ids


def subject_has_data(subject_id):
    """科目或其子板块下是否有资料 / 笔记 / 任务 / 时长 / 知识点。"""
    ids = subject_ids(subject_id)
    holders = ",".join(["?"] * len(ids))
    for table in DATA_TABLES:
        row = query("SELECT 1 FROM %s WHERE subject_id IN (%s) LIMIT 1" % (table, holders),
                    ids, one=True)
        if row:
            return True
    return False


def counts_of(subject_id):
    ids = subject_ids(subject_id)
    holders = ",".join(["?"] * len(ids))

    def count(table):
        return query("SELECT COUNT(*) AS c FROM %s WHERE subject_id IN (%s)" % (table, holders),
                     ids, one=True)["c"]

    return {
        "materials": count("materials"),
        "notes": count("notes"),
        "knowledge": count("knowledge_points"),
        "children": len(ids) - 1,
    }


def overview():
    """科目维护页数据：顶级科目 + 子板块 + 使用量 + 是否可删除。"""
    rows = [dict(row) for row in query(
        "SELECT * FROM subjects ORDER BY is_active DESC, sort_order, id")]
    for row in rows:
        row["children"] = []
        row["counts"] = counts_of(row["id"])
        row["has_data"] = subject_has_data(row["id"])
    roots = [row for row in rows if not row["parent_id"]]
    for root in roots:
        root["children"] = [row for row in rows if row["parent_id"] == root["id"]]
        for child in root["children"]:
            child["has_data"] = subject_has_data(child["id"])
    return roots


# ---------------------------------------------------------------- 章节种子

def _seed_chapters(slug, subject_id):
    chapters = CHAPTER_SEED.get(slug) or []
    for order, chapter in enumerate(chapters, 1):
        chapter_id = execute(
            """INSERT INTO chapters (subject_id, parent_id, name, keywords, sort_order)
               VALUES (?, NULL, ?, ?, ?)""",
            (subject_id, chapter["name"], chapter.get("keywords", ""), order))
        for section_order, section in enumerate(chapter.get("sections", []), 1):
            execute(
                """INSERT INTO chapters (subject_id, parent_id, name, keywords, sort_order)
                   VALUES (?, ?, ?, ?, ?)""",
                (subject_id, chapter_id, section["name"], section.get("keywords", ""),
                 section_order))


def _clone_chapters(source_slug, target_id, exclude_names):
    """从已有科目复制章节结构，用于数学二 / 英语二这类相近科目。"""
    source = get_subject(source_slug)
    if not source:
        return
    exclude = set(exclude_names or [])
    chapters = query(
        "SELECT * FROM chapters WHERE subject_id = ? AND parent_id IS NULL ORDER BY sort_order, id",
        (source["id"],))
    order = 0
    for chapter in chapters:
        if chapter["name"] in exclude:
            continue
        order += 1
        chapter_id = execute(
            """INSERT INTO chapters (subject_id, parent_id, name, keywords, sort_order)
               VALUES (?, NULL, ?, ?, ?)""",
            (target_id, chapter["name"], chapter["keywords"], order))
        sections = query(
            "SELECT * FROM chapters WHERE parent_id = ? ORDER BY sort_order, id",
            (chapter["id"],))
        for section_order, section in enumerate(sections, 1):
            execute(
                """INSERT INTO chapters (subject_id, parent_id, name, keywords, sort_order)
                   VALUES (?, ?, ?, ?, ?)""",
                (target_id, chapter_id, section["name"], section["keywords"], section_order))


def _ensure_subject(spec, parent_id, sort_order):
    """按预设创建或更新科目，返回科目 id。"""
    subject = get_subject(spec["slug"])
    if subject:
        execute(
            """UPDATE subjects SET name = ?, short_name = ?, parent_id = ?, color = ?,
                      icon = ?, exam_info = ?, description = ?, sort_order = ?, is_active = 1
               WHERE id = ?""",
            (spec["name"], spec["short_name"], parent_id, spec["color"], spec["icon"],
             spec.get("exam_info", ""), spec.get("description", ""), sort_order,
             subject["id"]))
        return subject["id"]

    subject_id = execute(
        """INSERT INTO subjects (slug, name, short_name, parent_id, color, icon,
                                 exam_info, description, sort_order, is_active)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
        (spec["slug"], spec["name"], spec["short_name"], parent_id, spec["color"],
         spec["icon"], spec.get("exam_info", ""), spec.get("description", ""), sort_order))

    seed_from = spec.get("chapter_seed_from")
    if seed_from:
        _clone_chapters(seed_from["slug"], subject_id, seed_from.get("exclude"))
    else:
        _seed_chapters(spec["slug"], subject_id)
    return subject_id


def apply_scheme(key):
    """切换考试方案，返回 (是否成功, 提示文字)。"""
    preset = get_preset(key)
    if not preset:
        return False, "未知的考试方案"

    if key == "custom":
        execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('scheme', 'custom')")
        return True, "已切换为完全自定义，可在下方自行增删科目与子板块"

    root_slugs = set(preset["subjects"])
    for order, slug in enumerate(preset["subjects"], 1):
        spec = SUBJECT_LIBRARY.get(slug)
        if not spec:
            continue
        subject_id = _ensure_subject(spec, None, order)
        for child_order, child in enumerate(spec.get("children", []), 1):
            _ensure_subject(child, subject_id, child_order)

    archived, kept = 0, []
    for row in query("SELECT id, slug, name FROM subjects "
                     "WHERE parent_id IS NULL AND is_active = 1"):
        if row["slug"] in root_slugs:
            continue
        if subject_has_data(row["id"]):
            kept.append(row["name"])
            continue
        execute("UPDATE subjects SET is_active = 0 WHERE id = ?", (row["id"],))
        archived += 1

    execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('scheme', ?)", (key,))
    message = "已切换到「%s」" % preset["name"]
    if archived:
        message += "，%d 个空科目已隐藏" % archived
    if kept:
        message += "；%s 下已有内容，已保留" % "、".join(kept)
    return True, message


# ---------------------------------------------------------------- 科目维护

def _unique_slug(prefix):
    while True:
        slug = "%s-%s" % (prefix, uuid.uuid4().hex[:6])
        if not query("SELECT 1 FROM subjects WHERE slug = ?", (slug,), one=True):
            return slug


def _next_order(parent_id):
    row = query("SELECT COALESCE(MAX(sort_order), 0) AS m FROM subjects WHERE parent_id IS ?",
                (parent_id,), one=True)
    return (row["m"] or 0) + 1


def _next_color():
    row = query("SELECT COUNT(*) AS c FROM subjects", one=True)
    return COLOR_PALETTE[row["c"] % len(COLOR_PALETTE)]


def add_subject(name, short_name="", parent_id=None):
    name = (name or "").strip()
    if not name or len(name) > 20:
        return None, "科目名称需要 1-20 个字"
    parent = None
    if parent_id:
        parent = get_subject_by_id(parent_id)
        if not parent or parent["parent_id"]:
            return None, "只能在顶级科目下添加子板块"
    short = (short_name or "").strip()[:8] or name[:4]
    slug = _unique_slug(parent["slug"] + "-sub" if parent else "custom")
    subject_id = execute(
        """INSERT INTO subjects (slug, name, short_name, parent_id, color, icon,
                                 exam_info, description, sort_order, is_active)
           VALUES (?, ?, ?, ?, ?, 'book', '', '', ?, 1)""",
        (slug, name, short, parent_id if parent else None,
         parent["color"] if parent else _next_color(),
         _next_order(parent_id if parent else None)))
    return subject_id, "已添加%s「%s」" % ("子板块" if parent else "科目", name)


def update_subject(subject_id, name, short_name=""):
    subject = get_subject_by_id(subject_id)
    if not subject:
        return False, "科目不存在"
    name = (name or "").strip()
    if not name or len(name) > 20:
        return False, "科目名称需要 1-20 个字"
    short = (short_name or "").strip()[:8] or name[:4]
    execute("UPDATE subjects SET name = ?, short_name = ? WHERE id = ?",
            (name, short, subject_id))
    return True, "已更新「%s」" % name


def delete_subject(subject_id):
    subject = get_subject_by_id(subject_id)
    if not subject:
        return False, "科目不存在"
    if query("SELECT 1 FROM subjects WHERE parent_id = ? LIMIT 1", (subject_id,), one=True):
        return False, "请先删除「%s」下的子板块" % subject["name"]
    if subject_has_data(subject_id):
        return False, "「%s」下已有资料 / 笔记 / 知识点，不能删除" % subject["name"]
    execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
    return True, "已删除「%s」" % subject["name"]
